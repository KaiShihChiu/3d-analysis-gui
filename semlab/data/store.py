"""The workspace: a folder with the sqlite registry and the caches (contracts 1.8, architecture.md section 3).

One connection per thread (threading.local), WAL, busy timeout 5000 ms. Every write is one transaction
opened with BEGIN IMMEDIATE, so two writers wait for each other instead of failing on a lock upgrade."""
import datetime
import hashlib
import json
import math
import os
import pickle
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .align import AlignmentSpec
from .cache import atomic_pickle, load_sem_cached, table_cache_key
from .collfacts import COLLECTION_FACTS_VERSION, CollectionFacts, CollectionPlan, build_collection_facts
from .errors import DataError, ProgressThrottle, WorkspaceError, check_cancel
from .features import (FLAT_SHARE, GAP_RULE, GROUP_SHARE, LOCAL_FRAME, MEDIAN_RATIO, SPLIT_RATIO, WEAK_SPLIT_RATIO,
                       _combine_members, _member_labels, add_local_coords, features_in_carearea, is_layout_note,
                       location_groups, position_grid)
from .images import (IMAGE_EXTENSIONS, ImagePattern, _builtin_channel, _ChannelSpelling, both_detector_words,
                     check_image_pattern, guess_wafer_from_path, parse_image_name)
from .schema import (DATASET, WAFER_BY, WAFERID_CSV)
from .rows import cells_in, where_key, where_sets
from ._csvio import read_head
from .schema import (CAREAREA, COL, DIE_KEYS, KEY_COLUMNS, LOTID, ORD, RELATIVEID, ROW, SITE, WAFERRADIUS, WAFERXREL, WAFERYREL, SOURCE, SOURCEID, SRCROW, STRUCTURE, TEM,
                     WAFERID, XINDEX, XLOCAL, YINDEX, YLOCAL, ColumnRoles, NameMap, map_text, natural_key, normalize_carearea,
                     normalize_number_text, normalize_wafer_text, sort_careareas, to_float)
from .tem import LONG_COLUMNS, dataset_cells, format_die_label
from .semcsv import SemTable, _check_roles, rename_features, sniff_csv
from .errors import SemCsvError

SCHEMA_VERSION = "6"  # 6 (W5, D-41..D-46): tem_value.dataset in its key (table rebuilt), sem_collection.wafer_by
#                       (added, 'dataset' on the rows stored before: D-45), alignment_series (new table)
#                       2 (W2f): file kind 'image_unmatched' and kind_source; image channel free, detector
#                       3 (W3, D-25): sem_collection and sem_collection_member (new tables only)
#                       4 (W3, D-32): main_feature; column `feature` of alignment and project_alignment
#                       5 (W3, D-33): column `roles_source` of sem_dataset: 'scan' (proposed from the first
#                       rows; the load decides over the whole file) or 'user' (kept as set); NULL on a row
#                       stored before, told apart at its first load (`_roles_hand_set`)
ALL_SEM = 0           # the built-in collection: every SEM csv of the project (contracts 1.8, D-25)
ALL_SEM_NAME = "All SEM csv"
MAX_LISTED = 5        # dies named in one tem_coverage note
BATCH = 500
CSV_EXT = (".csv",)
IMAGE_EXT = tuple(IMAGE_EXTENSIONS)
USER_KINDS = ("sem_csv", "tem_csv", "other_csv")

FILE_TABLE = """CREATE TABLE IF NOT EXISTS file (
  id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id) ON DELETE CASCADE,
  path TEXT NOT NULL UNIQUE, folder TEXT NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('sem_csv','tem_csv','image','image_unmatched','other_csv')),
  size INTEGER NOT NULL, mtime REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','missing','error')), error TEXT,
  kind_source TEXT NOT NULL DEFAULT 'scan' CHECK (kind_source IN ('scan','user')))"""
IMAGE_TABLE = """CREATE TABLE IF NOT EXISTS image (
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES file(id) ON DELETE CASCADE,
  channel TEXT NOT NULL, site INTEGER NOT NULL, detector TEXT NOT NULL DEFAULT '')"""
# schema 3 (D-27): an alignment belongs to a care area (one landing energy); '?' marks a row stored before
# care areas were kept apart whose csv had several (listed, never resolved)
ALIGNMENT_TABLE = """CREATE TABLE IF NOT EXISTS alignment (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  sem_dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  carearea TEXT NOT NULL DEFAULT '', group_key TEXT NOT NULL, wafer_key TEXT NOT NULL DEFAULT '',
  spec_json TEXT NOT NULL, score_json TEXT, source TEXT NOT NULL CHECK (source IN ('auto','user')),
  updated_at TEXT NOT NULL, feature TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (tem_dataset_id, sem_dataset_id, carearea, group_key, wafer_key))"""
PROJECT_ALIGNMENT_TABLE = """CREATE TABLE IF NOT EXISTS project_alignment (
  carearea TEXT NOT NULL DEFAULT '', group_key TEXT NOT NULL, spec_json TEXT NOT NULL,
  features_json TEXT NOT NULL, score_json TEXT,
  source TEXT NOT NULL CHECK (source IN ('auto','user')), updated_at TEXT NOT NULL,
  feature TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (carearea, group_key))"""
# schema 4 (D-32): the feature an alignment was found with ('' for a pooled search) is the column `feature`
# of both tables above (added by ALTER TABLE to a schema 3 workspace); the main feature per TEM dataset and
# care area
MAIN_FEATURE_TABLE = """CREATE TABLE IF NOT EXISTS main_feature (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  carearea TEXT NOT NULL DEFAULT '', feature TEXT NOT NULL, set_at TEXT NOT NULL,
  PRIMARY KEY (tem_dataset_id, carearea))"""
UNKNOWN_CAREAREA = "?"
# schema 6 (D-42, D-46): a TEM value may name the SEM csv dataset it belongs to ('' for none); the name is in the
# key, so two csv of one lot and wafer keep their own values of a die (an older table is rebuilt, rows kept)
TEM_VALUE_TABLE = """CREATE TABLE IF NOT EXISTS tem_value (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  wafer_id INTEGER NOT NULL REFERENCES wafer(id), xindex INTEGER NOT NULL, yindex INTEGER NOT NULL,
  structure TEXT NOT NULL, value REAL NOT NULL, dataset TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (tem_dataset_id, wafer_id, xindex, yindex, structure, dataset))"""
# schema 6 (D-43): the series choice of the alignment search per TEM dataset and care area (axis 'row' or 'col',
# idx NULL for every series of the axis); no row is Auto
ALIGNMENT_SERIES_TABLE = """CREATE TABLE IF NOT EXISTS alignment_series (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  carearea TEXT NOT NULL DEFAULT '', axis TEXT NOT NULL CHECK (axis IN ('row','col')), idx INTEGER,
  set_at TEXT NOT NULL, PRIMARY KEY (tem_dataset_id, carearea))"""
ALL_SEM_WAFER_BY = "all_sem_wafer_by"   # meta key: ALL_SEM's wafer_by (D-45)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source (
  id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, recursive INTEGER NOT NULL DEFAULT 1,
  added_at TEXT NOT NULL, last_scan_at TEXT);
""" + FILE_TABLE + """;
CREATE INDEX IF NOT EXISTS file_kind ON file(kind);
CREATE TABLE IF NOT EXISTS wafer (
  id INTEGER PRIMARY KEY, lot TEXT NOT NULL, wafer TEXT NOT NULL, UNIQUE (lot, wafer));
CREATE TABLE IF NOT EXISTS sem_dataset (
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES file(id) ON DELETE CASCADE,
  name TEXT NOT NULL, roles_json TEXT, features_json TEXT, careareas_json TEXT,
  n_rows INTEGER, n_wafers INTEGER, n_dies INTEGER, n_sites INTEGER, summarised_at TEXT,
  roles_source TEXT);
CREATE TABLE IF NOT EXISTS sem_dataset_wafer (
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  wafer_id INTEGER NOT NULL REFERENCES wafer(id), n_dies INTEGER, n_rows INTEGER,
  PRIMARY KEY (dataset_id, wafer_id));
CREATE TABLE IF NOT EXISTS tem_dataset (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, origin TEXT NOT NULL CHECK (origin IN ('file','manual')),
  file_id INTEGER REFERENCES file(id) ON DELETE SET NULL, mapping_json TEXT,
  structures_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
""" + TEM_VALUE_TABLE + """;
""" + ALIGNMENT_TABLE + """;
""" + PROJECT_ALIGNMENT_TABLE + """;
""" + IMAGE_TABLE + """;
CREATE TABLE IF NOT EXISTS image_folder (
  folder TEXT PRIMARY KEY, wafer_id INTEGER REFERENCES wafer(id),
  wafer_source TEXT NOT NULL DEFAULT 'none' CHECK (wafer_source IN ('none','path','user')));
CREATE TABLE IF NOT EXISTS sem_collection (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  wafer_by TEXT NOT NULL DEFAULT 'dataset');
CREATE TABLE IF NOT EXISTS sem_collection_member (
  collection_id INTEGER NOT NULL REFERENCES sem_collection(id) ON DELETE CASCADE,
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  position INTEGER NOT NULL, PRIMARY KEY (collection_id, dataset_id));
""" + MAIN_FEATURE_TABLE + """;
""" + ALIGNMENT_SERIES_TABLE + """;
"""


@dataclass
class ScanSummary:
    source_id: int
    n_files: int = 0
    n_new: int = 0
    n_changed: int = 0
    n_missing: int = 0
    by_kind: Dict[str, int] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)   # e.g. a name read as SE that also says 'internal'


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _clean_json(obj):
    """NaN and infinities become None so the json is standard."""
    if isinstance(obj, dict):
        return {str(k): _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _same_number(a: str, b: str) -> bool:
    """D-29: two lot or wafer texts that read as the same whole number ('03' and '3'); equal texts too."""
    if a == b:
        return True
    try:
        fa, fb = float(normalize_number_text(a)), float(normalize_number_text(b))
    except ValueError:
        return False
    return math.isfinite(fa) and fa == fb and fa == int(fa)


def _wafer_text(lot: str, wafer: str) -> str:
    return "'%s'" % wafer if not lot else "'%s/%s'" % (lot, wafer)


def _dies_text(dies) -> str:
    shown = ", ".join(format_die_label(x, y) for x, y in dies[:MAX_LISTED])
    return shown + (" and %d more" % (len(dies) - MAX_LISTED) if len(dies) > MAX_LISTED else "")


def _loads_list(text) -> list:
    if not text:
        return []
    try:
        v = json.loads(text)
    except ValueError:
        return []
    return list(v) if isinstance(v, list) else []


# ------------------------------------------------- a collection read on the dies with TEM (W3-data-few-dies)

# W3-data-member-facts: what a member's facts files hold (_MemberFacts, _WholeFacts). A new field or another
# meaning moves it: the file's name and its content carry it, so an older file is never used and is rebuilt.
FACTS_VERSION = "2"         # 2: each group's rows kept as bits (the whole member's mask is not read again)
FACTS_FOLDER = "facts"      # under the table cache; clear_table_cache empties it too

class _MemberFacts(object):
    """What the feature list of a collection needs from a member, without its rows (kept beside its table
    cache since W3-data-member-facts)."""

    def __init__(self, t: SemTable):
        self.version = FACTS_VERSION
        self.features = list(t.features)
        self.filled = {f for f in t.features if f in t.df.columns and bool(t.df[f].notna().any())}
        self.columns = set(t.df.columns)
        self.roles = t.roles


# W3-data-status-time: a member's keys file (_MemberKeys) has its own version: a new field or another meaning moves it
KEYS_VERSION = "1"


class _MemberKeys(object):
    """What tem_coverage's collection read keeps of a member, without the other rows (kept beside its table cache):
    `table` is the member's SemTable as loaded (features, roles, care areas, files, warnings, ...) whose df holds
    the key columns and SRCROW of the first row of each (LOTID, WAFERID, XINDEX, YINDEX, CAREAREA), in row order
    with the table's index. The wafer rules of a collection read the dies of each wafer, which these rows hold."""

    def __init__(self, table: SemTable):
        self.version = KEYS_VERSION
        self.table = table


def _keys_table(t: SemTable) -> SemTable:
    """`t` with its df cut to _MemberKeys' rows and columns (`t` itself is not changed)."""
    # the rows first, then the columns (238,000 rows hold about 360 such rows: the reindex of every row cost 7 ms)
    sub = [LOTID, WAFERID, XINDEX, YINDEX, CAREAREA]
    cols = KEY_COLUMNS + [SRCROW]
    if all(c in t.df.columns for c in sub):
        df = t.df.loc[~t.df.duplicated(sub).to_numpy()].reindex(columns=cols)
    else:
        df = t.df.reindex(columns=cols).drop_duplicates(sub)
    return replace(t, df=df, warnings=list(t.warnings), sources=list(t.sources))


# W5-data-meta-filter (D-44): a member's metadata counts file (_MemberMeta, `<table key>.meta.pkl` beside the
# keys file) has its own version: a new field or another meaning moves it (FACTS_VERSION and KEYS_VERSION do not)
META_VERSION = "1"
# the values of one metadata column are kept per (care area, lot, wafer) up to this many; a column with more is
# kept as its count of different values only (meta_values says it, a condition on it is not offered)
META_KEEP = 1000


class _MemberMeta(object):
    """What meta_values reads of a member, without its rows (kept beside its table cache): the member's features,
    columns and roles (which columns are metadata), `groups` [(care area, lot, wafer, rows)] of its own cells, and
    `counts` {metadata column: {group index: (values, counts)}} where the values are the cells' texts as
    rows.filter_rows compares them; `values` is None (and `counts` the number of different values) for a group
    holding more than META_KEEP. A group with no row of a column's value is not listed."""

    def __init__(self, t: SemTable):
        self.version = META_VERSION
        self.features = list(t.features)
        self.columns = set(t.df.columns)
        self.roles = t.roles
        cols = [c for c in t.roles.meta if c in self.columns and c not in set(t.features)]
        self.groups, self.counts = _meta_counts(t.df, cols)


def _meta_counts(df: pd.DataFrame, cols: Sequence[str]) -> Tuple[List[Tuple[str, str, str, int]], Dict[str, Dict]]:
    """(groups, counts) of `_MemberMeta` for the table `df` (each distinct value turned into text once)."""
    if not len(df):
        return [], {c: {} for c in cols}
    keys = []
    for c in (CAREAREA, LOTID, WAFERID):
        k, u = pd.factorize(df[c].astype(str) if c in df.columns else pd.Series([""] * len(df)), sort=True)
        keys.append((np.asarray(k, dtype=np.int64), [str(x) for x in u]))
    combo = (keys[0][0] * len(keys[1][1]) + keys[1][0]) * len(keys[2][1]) + keys[2][0]
    gcode, guniq = pd.factorize(combo, sort=True)
    gcode = np.asarray(gcode, dtype=np.int64)
    first = np.unique(gcode, return_index=True)[1]                  # the first row of each group, by code
    n_rows = np.bincount(gcode, minlength=len(guniq))
    groups = [(keys[0][1][keys[0][0][r]], keys[1][1][keys[1][0][r]], keys[2][1][keys[2][0][r]], int(n))
              for r, n in zip(first, n_rows)]
    counts = {}
    for c in cols:
        codes, uniq = pd.factorize(df[c], sort=False)
        codes = np.asarray(codes, dtype=np.int64)
        texts = [normalize_wafer_text(u) for u in uniq] + [""]      # the last: a missing cell
        tcode, tuniq = pd.factorize(pd.Series(texts, dtype=object), sort=False)
        tcode = np.asarray(tcode, dtype=np.int64)
        cell = tcode[np.where(codes >= 0, codes, len(uniq))]
        pair, cnt = np.unique(gcode * len(tuniq) + cell, return_counts=True)
        per = {}
        g_of, v_of = pair // len(tuniq), pair % len(tuniq)
        for gi in np.unique(g_of):
            m = g_of == gi
            if int(m.sum()) > META_KEEP:
                per[int(gi)] = (None, int(m.sum()))
            else:
                per[int(gi)] = ([str(tuniq[v]) for v in v_of[m]], [int(x) for x in cnt[m]])
        counts[c] = per
    return groups, counts


def _filled(t, f: str) -> bool:
    return f in t.filled if isinstance(t, _MemberFacts) else bool(t.df[f].notna().any())


def _columns(t) -> set:
    return t.columns if isinstance(t, _MemberFacts) else set(t.df.columns)


_XY_OFF = 2 ** 20


def _xy_codes(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """One integer per die index pair; -1 where an index is missing."""
    ok = np.isfinite(x) & np.isfinite(y)
    xi = np.where(ok, x, 0.0).astype(np.int64)
    yi = np.where(ok, y, 0.0).astype(np.int64)
    return np.where(ok, (xi + _XY_OFF) * (2 * _XY_OFF) + (yi + _XY_OFF), -1)


def _die_set(x: np.ndarray, y: np.ndarray) -> set:
    """The dies of the rows (x, y) as `set(zip(x, y))` compares them, without a tuple per row: a whole-number
    pair is one integer code (equal to the code of the same pair in any other member), another finite pair
    stays a pair, and a pair with a missing index (which equals no other) is left out."""
    if x.dtype.kind not in "iuf" or y.dtype.kind not in "iuf":
        return set(zip(x.tolist(), y.tolist()))
    xf, yf = x.astype(np.float64), y.astype(np.float64)
    fin = np.isfinite(xf) & np.isfinite(yf)
    whole = fin & (xf == np.floor(xf)) & (yf == np.floor(yf)) & (np.abs(xf) < _XY_OFF) & (np.abs(yf) < _XY_OFF)
    out = set(np.unique(_xy_codes(xf[whole], yf[whole])).tolist())
    rest = fin & ~whole
    if rest.any():
        out |= set(zip(xf[rest].tolist(), yf[rest].tolist()))
    return out


def _die_codes_by_wafer(dies: pd.DataFrame) -> Dict[Tuple[str, str], np.ndarray]:
    """(lot, wafer) as normalize_wafer_text spells them -> the sorted die codes of `dies`."""
    need = [LOTID, WAFERID, XINDEX, YINDEX]
    if not isinstance(dies, pd.DataFrame) or any(c not in dies.columns for c in need):
        raise WorkspaceError("dies is a frame with the columns %s." % ", ".join(need))
    d = dies[need].drop_duplicates()
    codes = _xy_codes(pd.to_numeric(d[XINDEX], errors="coerce").to_numpy(dtype=np.float64),
                      pd.to_numeric(d[YINDEX], errors="coerce").to_numpy(dtype=np.float64))
    keys = pd.DataFrame({"l": map_text(d[LOTID], normalize_wafer_text).to_numpy(),
                         "w": map_text(d[WAFERID], normalize_wafer_text).to_numpy()})
    out = {}
    for (lot, waf), idx in keys.groupby(["l", "w"], sort=False, observed=True).indices.items():
        out[(str(lot), str(waf))] = np.unique(codes[idx])
    return out


def _rows_on_dies(part: pd.DataFrame, want: Dict[Tuple[str, str], np.ndarray]) -> np.ndarray:
    """The rows of `part` on a die of `want` (lot and wafer compared as normalize_wafer_text spells them)."""
    sel = np.zeros(len(part), dtype=bool)
    if not len(part) or not want:
        return sel
    x = pd.to_numeric(part[XINDEX], errors="coerce").to_numpy(dtype=np.float64)
    y = pd.to_numeric(part[YINDEX], errors="coerce").to_numpy(dtype=np.float64)
    for (lot, waf), idx in part.groupby([LOTID, WAFERID], sort=False, observed=True).indices.items():
        codes = want.get((normalize_wafer_text(lot), normalize_wafer_text(waf)))
        if codes is not None:
            sel[idx] = np.isin(_xy_codes(x[idx], y[idx]), codes)
    return sel


def _n_wafers(df: pd.DataFrame) -> int:
    """How many (LOTID, WAFERID) a member's table holds: 0 or 1 without counting (both columns constant: one
    comparison per row), else the distinct pairs."""
    if not len(df):
        return 0
    lot, waf = df[LOTID].to_numpy(), df[WAFERID].to_numpy()
    if (lot == lot[0]).all() and (waf == waf[0]).all():
        return 1
    return int(len(df[[LOTID, WAFERID]].drop_duplicates()))


def _dataset_wafer(name: str, wafer: str, one: bool) -> str:
    """The wafer a member's (lot, wafer) is under wafer_by 'dataset' (D-41, D-45): the dataset name, or
    `<name>:<wafer id>` when the csv holds several (lot, wafer)."""
    return name if one else "%s:%s" % (name, wafer)


def _wafers_by_dataset(part: pd.DataFrame, name: str, one: bool, lean: bool = False) -> pd.DataFrame:
    """A member's rows under wafer_by 'dataset': WAFERID_CSV = the csv's own wafer cell (not in a `lean` read),
    WAFERID = `_dataset_wafer`; LOTID stays. `part` is the caller's own frame (changed and returned)."""
    waf = part[WAFERID].astype(str).to_numpy(dtype=object)
    if not lean:
        part[WAFERID_CSV] = waf
    if one:
        part[WAFERID] = np.full(len(part), name, dtype=object)
    else:
        part[WAFERID] = (name + ":") + waf      # elementwise on the object array (as _dataset_wafer spells it)
    return part


def _csv_base(name: str) -> str:
    n = str(name).strip().lower()
    return n[:-4] if n.endswith(".csv") else n


def _lot_wafer_words(lot: str, waf: str) -> str:
    return "wafer %s" % waf if not lot else "lot %s wafer %s" % (lot, waf)


def _match_tem_wafers(keys: Sequence[Tuple[str, str, str]], side: Dict[str, Any]
                      ) -> Dict[Tuple[str, str, str], Tuple[Optional[Tuple[str, str]], str, bool]]:
    """Each TEM (DATASET, LOTID, WAFERID) -> (the SEM side's (lot, wafer) or None, the note, whether it was matched
    through a csv dataset) (contracts 1.8, D-41, D-42, D-29). `side` is `Workspace._tem_side`'s. A row naming no
    csv on a side by lot and wafer ids (a collection by 'ids', or one csv) is matched exactly as tem_coverage did
    before W5: its exact text, else the one numerically equal wafer (D-29), with the same notes."""
    df = side["df"]
    by_dataset = bool(side["by_dataset"])
    cols = [SOURCE, LOTID, WAFERID] + ([WAFERID_CSV] if by_dataset else [])
    sw = df[cols].drop_duplicates()
    src = sw[SOURCE].astype(str).tolist()
    lots = sw[LOTID].astype(str).tolist()
    wafs = sw[WAFERID].astype(str).tolist()
    cwafs = sw[WAFERID_CSV].astype(str).tolist() if by_dataset else wafs
    sem = sorted(set(zip(lots, wafs)))
    sem_set = set(sem)
    n_sem = len(sem_set)
    members = {}     # name -> [(lot, the csv's wafer, the side's key)]
    for s, a, b, c in zip(src, lots, wafs, cwafs):
        if (a, c, (a, b)) not in members.setdefault(s, []):
            members[s].append((a, c, (a, b)))
    names = sorted(members)
    what = side["side"]

    def no_wafer_note(lot, waf):
        if not lot and not waf:
            return "TEM has no lot or wafer and %s has %d wafer%s" % (what, n_sem, "" if n_sem == 1 else "s")
        note = "no csv has this wafer"
        same = sorted(w for w in sem if w[1] == waf and w != (lot, waf))
        if not lot and len(same) == 1:
            note += " (TEM has no lot; %s/%s has this wafer name)" % same[0]
        return note

    def by_ids(lot, waf):
        if (lot, waf) in sem_set:
            return (lot, waf), "", False
        if lot or waf:
            same = [w for w in sem if _same_number(w[0], lot) and _same_number(w[1], waf)]
            if len(same) == 1:
                return same[0], "TEM wafer %s taken as csv wafer %s" % (_wafer_text(lot, waf), _wafer_text(*same[0])), False
            if len(same) > 1:
                return None, "no csv has this wafer; %s could each be meant, none is taken" % ", ".join(
                    _wafer_text(*w) for w in sorted(same)), False
        return None, no_wafer_note(lot, waf), False

    def by_csv_cells(lot, waf):
        # wafer_by 'dataset', no csv named: the one member whose csv holds (LOTID, WAFERID_CSV)
        for test, how in ((lambda a, c: a == lot and c == waf, ""),
                          (lambda a, c: (lot or waf) and _same_number(a, lot) and _same_number(c, waf), "D-29")):
            found = sorted({(k, s, a, c) for s in names for a, c, k in members[s] if test(a, c)})
            hits = sorted({h[0] for h in found})
            if len(hits) == 1:
                note = "" if not how else "TEM wafer %s taken as wafer %s of the csv %s" % (
                    _wafer_text(lot, waf), _wafer_text(found[0][2], found[0][3]), found[0][1])
                return hits[0], note, True
            if len(hits) > 1:
                # the csv that hold it are named, so the window can offer Assign to csv (main's ruling, W5)
                return None, "%s is in %d csv: %s" % (_lot_wafer_words(lot, waf), len(hits),
                                                      ", ".join(sorted({h[1] for h in found}))), True
        if not lot and not waf and n_sem == 1:
            return sem[0], "", True       # a TEM file with no lot and no wafer: the collection's only wafer
        return None, no_wafer_note(lot, waf), True

    def find_member(ds):
        for test in (lambda n: n == ds, lambda n: n.lower() == ds.lower(), lambda n: _csv_base(n) == _csv_base(ds)):
            hit = [n for n in names if test(n)]
            if len(hit) == 1:
                return hit[0], ""
            if len(hit) > 1:
                return None, "TEM names the csv '%s' and %d csv answer to it (%s): none is taken" % (
                    ds, len(hit), ", ".join(hit))
        if side.get("one_csv"):
            return None, "TEM names the csv '%s', not %s" % (ds, names[0] if names else what)
        return None, "TEM names the csv '%s' and no member has that name" % ds

    def in_member(name, lot, waf):
        ws = members[name]
        if len(ws) == 1:
            return ws[0][2], "", True
        exact = [k for a, c, k in ws if a == lot and c == waf]
        if len(exact) == 1:
            return exact[0], "", True
        same = [(k, a, c) for a, c, k in ws if (lot or waf) and _same_number(a, lot) and _same_number(c, waf)]
        if len(same) == 1:
            return same[0][0], "TEM wafer %s taken as wafer %s of the csv %s" % (
                _wafer_text(lot, waf), _wafer_text(same[0][1], same[0][2]), name), True
        return None, "TEM names the csv '%s', which holds %d wafers, and none is %s" % (
            name, len(ws), _lot_wafer_words(lot, waf)), True

    out = {}
    for ds, lot, waf in keys:
        ds, lot, waf = str(ds), str(lot), str(waf)
        if ds:
            name, note = find_member(ds)
            out[(ds, lot, waf)] = in_member(name, lot, waf) if name is not None else (None, note, True)
        elif by_dataset:
            out[(ds, lot, waf)] = by_csv_cells(lot, waf)
        else:
            out[(ds, lot, waf)] = by_ids(lot, waf)
    return out


def _canon(labels: Sequence[Optional[int]]) -> tuple:
    """A partition of features as a tuple that does not depend on the label numbers."""
    seen, out = {}, []
    for lab in labels:
        out.append(None if lab is None else seen.setdefault(lab, len(seen)))
    return tuple(out)


def _median_count(codes: np.ndarray) -> Optional[float]:
    if len(codes) == 0:
        return None
    return float(np.median(np.unique(codes, return_counts=True)[1]))


def _one_to_one(a: np.ndarray, b: np.ndarray) -> bool:
    """True when the (ROW, COL) labels `a` and `b` of the same points name the same cells (numbers aside)."""
    pairs = np.unique(np.hstack([a, b]), axis=0)
    return len(pairs) == len(np.unique(a, axis=0)) == len(np.unique(b, axis=0))


def _die_site_codes(part: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, int]:
    """(die code, site code, number of site codes) of each row of `part`."""
    die = part.groupby(DIE_KEYS, sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
    if SITE in part.columns:
        site = pd.factorize(pd.to_numeric(part[SITE], errors="coerce").fillna(-1).to_numpy())[0].astype(np.int64)
    else:
        site = np.zeros(len(part), dtype=np.int64)
    return die, site, int(site.max()) + 1 if len(site) else 1


def _feature_mask(part: pd.DataFrame, feats: Sequence[str]) -> np.ndarray:
    return part[list(feats)].notna().to_numpy() if len(feats) else np.zeros((len(part), 0), dtype=bool)


class _WholeFacts(object):
    """What the guard of `load_sem_collection(dies=)` reads from a member's whole rows (W3-data-member-facts),
    kept with the member's table cache so a warm load does not read the whole member again:

    - `labels`: the member's location groups (D-35 `_member_labels`), one label per feature;
    - `filled`: the features with a value on its rows (D-31, the care area's features);
    - `groups`: per group (feature indexes, median rows per die, median rows per die and site, its rows as
      np.packbits, grid), where grid is None for one point per die, else ((n_rows, n_cols), the (ROW, COL) of
      each of the group's rows in row order, int16 or int32);
    - `pitch`, `shift`: add_local_coords' die pitch on the whole member and the minimum it took off XLOCAL and
      YLOCAL (None without a finite value), so the kept rows get the whole member's local coordinates exactly;
    - `n_rows`: the member's rows (after the care area and the wafer rules)."""

    def __init__(self, labels, filled, groups, pitch, shift, n_rows):
        self.version = FACTS_VERSION
        self.labels = labels
        self.filled = filled
        self.groups = groups
        self.pitch = pitch
        self.shift = shift
        self.n_rows = n_rows


def _small_ints(a: np.ndarray) -> np.ndarray:
    if len(a) == 0 or (int(a.min()) >= -32768 and int(a.max()) <= 32767):
        return a.astype(np.int16)
    return a.astype(np.int32)


def _member_facts(part: pd.DataFrame, feats: Sequence[str]) -> _WholeFacts:
    """The whole member's facts (see _WholeFacts): its groups, their medians and their grids."""
    mask = _feature_mask(part, feats)
    lab = _member_labels(mask)
    die, site, n_site = _die_site_codes(part)
    members = {}
    for j, g in enumerate(lab):
        if g is not None:
            members.setdefault(g, []).append(j)
    local, pitch, shift, groups = None, None, (None, None), []
    for idx in members.values():
        m = mask[:, idx].any(axis=1)
        md, ms = _median_count(die[m]), _median_count((die * n_site + site)[m])
        bits = np.packbits(m)
        if md == 1.0:
            groups.append((tuple(idx), md, ms, bits, None))    # one point per die: no grid to read
            continue
        if local is None:
            local, pitch = add_local_coords(part[[WAFERXREL, WAFERYREL] + DIE_KEYS])
            shift = tuple(_local_shift(part[c].to_numpy(dtype=np.float64), part[i].to_numpy(dtype=np.float64), p)
                          for c, i, p in ((WAFERXREL, XINDEX, pitch.pitch_x), (WAFERYREL, YINDEX, pitch.pitch_y)))
        gw, grid_w = position_grid(local.loc[m])
        groups.append((tuple(idx), md, ms, bits, ((grid_w.n_rows, grid_w.n_cols),
                                                  _small_ints(gw[[ROW, COL]].to_numpy(dtype=np.int64)))))
    filled = [f for j, f in enumerate(feats) if bool(mask[:, j].any())]
    return _WholeFacts(lab, filled, groups, pitch, shift, len(part))


def _local_shift(w: np.ndarray, i: np.ndarray, p: float) -> Optional[float]:
    """The minimum add_local_coords takes off one axis (the same operations, so the same number)."""
    v = w - p * i
    return float(np.nanmin(v)) if np.isfinite(v).any() else None


def _kept_local(part: pd.DataFrame, rows: np.ndarray, facts: _WholeFacts) -> pd.DataFrame:
    """add_local_coords' output for the rows `rows` of `part`, as on the whole member (its pitch and shift)."""
    out = part.loc[rows, [WAFERXREL, WAFERYREL] + DIE_KEYS].copy()
    for c, i, p, s, name in ((WAFERXREL, XINDEX, facts.pitch.pitch_x, facts.shift[0], XLOCAL),
                             (WAFERYREL, YINDEX, facts.pitch.pitch_y, facts.shift[1], YLOCAL)):
        v = out[c].to_numpy(dtype=np.float64) - p * out[i].to_numpy(dtype=np.float64)
        out[name] = v - s if s is not None else v
    return out


_POS = "_member_row"   # a `dies=` load: each row's place in its member's table while the rules run


def _src_mask(src: pd.DataFrame, feats: Sequence[str], pos: np.ndarray) -> np.ndarray:
    """_feature_mask of `src` reindexed to `feats`, at the rows `pos` (a feature `src` lacks: no value)."""
    mask = np.zeros((len(pos), len(feats)), dtype=bool)
    for j, f in enumerate(feats):
        if f in src.columns:
            mask[:, j] = pd.notna(src[f].to_numpy()[pos])
    return mask


def _with_values(keys: pd.DataFrame, src: pd.DataFrame, pos: np.ndarray, cols: Sequence[str]) -> pd.DataFrame:
    """The rows `pos` of `src` reindexed to `cols`, with the key columns of `keys` (the same rows, as the wafer
    rules left them): what `src.reindex(columns=cols)` then the same row selection gives."""
    vals = src.iloc[pos].reindex(columns=[c for c in cols if c not in keys.columns]).reset_index(drop=True)
    out = pd.concat([keys.reset_index(drop=True), vals], axis=1)
    return out[list(cols)]


def _where_rows(part: pd.DataFrame, src: Optional[pd.DataFrame], sets: Dict[str, set], name: str,
                did: int) -> np.ndarray:
    """W5-data-meta-filter: the mask of the rows of a member's `part` that meet the condition `sets`
    (`rows.where_sets`), as `rows.filter_rows` reads the stacked rows: a column of `part` (WAFERID as the
    collection spells it, WAFERID_CSV the csv's cell), else of `src` at `part[_POS]` (a `dies=` load copies the
    other columns later), SOURCE and SOURCEID the member's; a column the member lacks is empty ('')."""
    keep = np.ones(len(part), dtype=bool)
    for col, allowed in sets.items():
        if col == SOURCE or col == SOURCEID:
            if normalize_wafer_text(name if col == SOURCE else int(did)) not in allowed:
                keep[:] = False
            continue
        if col in part.columns:
            keep &= cells_in(part[col], allowed)
        elif src is not None and col in src.columns and _POS in part.columns:
            keep &= cells_in(src[col].to_numpy()[part[_POS].to_numpy()], allowed)
        elif "" not in allowed:
            keep[:] = False
    return keep


def _where_text(sets: Dict[str, set]) -> str:
    return " and ".join("%s in (%s)" % (c, ", ".join(sorted(v))) for c, v in sorted(sets.items()))


def _groups_on_rows(part: pd.DataFrame, feats: Sequence[str], sel: np.ndarray, facts: Optional[_WholeFacts] = None,
                    kept_mask: Optional[np.ndarray] = None):
    """(the member's group labels over all its rows (D-35 `_member_labels`), whether the rows `sel` read the
    same groups, the whole member's grids). The same groups: the same features in each group and none lost;
    for each group the same median count of rows per die and per site (its kind and layout, D-31); and the
    same grid cell for cell (contracts 1.3: the tolerances come from the gaps between the points, and fewer
    dies can read other gaps). The grids: {feature indexes: ((n_rows, n_cols), (ROW, COL) per row of `part`,
    -2 off the group)} for the groups with more than one point per die.

    W3-data-member-facts: the whole member is read from `facts` (its cached _WholeFacts; computed here when
    None); only the kept rows are read again. `kept_mask`: the features' cells with a value on the rows `sel`
    (read from `part` when None)."""
    if facts is None:
        facts = _member_facts(part, feats)
    lab = facts.labels
    partial = bool(sel.any()) and not bool(sel.all())
    if partial:
        if kept_mask is None:
            kept_mask = _feature_mask(part.loc[sel], feats)
        same = _canon(_member_labels(kept_mask)) == _canon(lab)
    else:
        same = True
    if same and partial:
        die_k, site_k, n_site_k = _die_site_codes(part.loc[sel])
    grids = {}
    for idx, md, ms, bits, grid in facts.groups:
        m = np.unpackbits(bits, count=len(part)).astype(bool)
        if same and partial:
            mk = m[sel]
            if md != _median_count(die_k[mk]) or ms != _median_count((die_k * n_site_k + site_k)[mk]):
                same = False
        if grid is None:
            continue
        size, rc_m = grid
        rc = np.full((len(part), 2), -2, dtype=np.int64)
        rc[m] = rc_m
        grids[idx] = (size, rc)
        if same and partial and (sel & m).any():
            gk, grid_k = position_grid(_kept_local(part, sel & m, facts))
            if size != (grid_k.n_rows, grid_k.n_cols) or \
                    not _one_to_one(rc[sel & m], gk[[ROW, COL]].to_numpy(dtype=np.int64)):
                same = False
    return lab, same, grids


def _stack_matches_facts(out: pd.DataFrame, feats: Sequence[str], facts: CollectionFacts) -> bool:
    """True when the stack of the kept rows `out` reads what the whole collection reads (W3-data-align-facts):
    the same feature list, the same location groups (features, kind, layout) and, for every group of kind
    'series', the same grid size and the same ROW and COL at every kept point (the builders run add_local_coords
    and position_grid on `out`; the whole stack's numbers come from `facts`). Exact, where the check before it
    compared each member's grid and took the largest member's grid size for the stack's."""
    if list(facts.features) != list(feats):
        return False
    if not len(out):
        return True
    local = add_local_coords(out)[0]
    groups = location_groups(local, feats)

    def sig(gs):
        return sorted((g.key, tuple(g.features), g.kind, g.layout) for g in gs)

    if sig(groups) != sig(facts.groups):
        return False
    whole = None
    for g in groups:
        if g.kind != "series":
            continue      # one position per die: the builders read the die's value, no cell
        pm = local[list(g.features)].notna().any(axis=1).to_numpy()
        if not pm.any():
            continue
        gk, grid_k = position_grid(local.loc[pm])
        grid_w = facts.group_grid(g.key)
        if (grid_k.n_rows, grid_k.n_cols) != (grid_w.n_rows, grid_w.n_cols):
            return False
        if whole is None:
            whole = facts.local(out[[WAFERXREL, WAFERYREL, XINDEX, YINDEX]])
        gw, _ = facts.group_points(whole.loc[pm], g.key)
        if not (np.array_equal(gk[ROW].to_numpy(), gw[ROW].to_numpy())
                and np.array_equal(gk[COL].to_numpy(), gw[COL].to_numpy())):
            return False
        sources = [grid_w] + [facts.grid(f) for f in g.features if f in facts.filled]
        if not _anchors_resolve_alike(sources, grid_w, grid_k):
            return False
    return True


def _anchors_resolve_alike(sources, grid_w, grid_k) -> bool:
    """True when every alignment anchored on a grid of `sources` (the whole collection's grids: each series,
    forward, offsets -1 .. m) resolves on the kept stack's grid `grid_k` to the same row or column and offset as
    on the whole stack's `grid_w` (resolve_spec, contracts 1.5: the builders resolve a stored spec on their own
    grid, whose die-relative coordinates come from the kept dies' pitch; a kept stack whose dies lie on one
    die row cannot measure the pitch across it and would place every anchor elsewhere)."""
    import functools
    from dataclasses import replace as _replace
    from .align import AlignmentError, AlignmentSpec, _anchor_at, _series_coords, resolve_spec
    if not grid_w.has_origin:
        return True          # no anchor can be made: specs are read in the grid's numbers, compared above
    if not grid_k.has_origin:
        return False
    fast = []
    for gr in (grid_w, grid_k):
        c = _replace(gr)
        c.series_cells = functools.lru_cache(maxsize=None)(gr.series_cells)
        fast.append(c)
    gw, gk = fast
    done = set()
    for src in sources:
        if id(src) in done:
            continue
        done.add(id(src))
        for axis, index, cells in src.all_series(2):
            try:
                coords = _series_coords(src, axis, index)
            except AlignmentError:
                continue
            m = len(cells)
            for o in range(-1, m + 1):
                spec = AlignmentSpec("series", axis, index, False, o, anchor=_anchor_at(coords, o))
                try:
                    a = resolve_spec(spec, gw)
                    a = (a.index, a.offset)
                except AlignmentError:
                    a = None
                try:
                    b = resolve_spec(spec, gk)
                    b = (b.index, b.offset)
                except AlignmentError:
                    b = None
                if a != b:
                    return False
    return True


class Workspace(object):
    def __init__(self, root: str) -> None:
        self.root = os.path.abspath(root)
        self.db_path = os.path.join(self.root, "semlab.sqlite")
        self.cache_dir = os.path.join(self.root, "cache")
        self.tables_dir = os.path.join(self.cache_dir, "tables")
        self.thumbs_dir = os.path.join(self.cache_dir, "thumbs")
        try:
            for d in (self.root, self.cache_dir, self.tables_dir, self.thumbs_dir,
                      os.path.join(self.root, "experiments")):
                os.makedirs(d, exist_ok=True)
        except OSError as e:
            raise WorkspaceError("The workspace folder %s cannot be created: %s" % (self.root, e))
        self._local = threading.local()
        try:
            self._conn().executescript(SCHEMA)
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be set up: %s" % (self.db_path, e))
        self._migrate()
        with self._write() as con:
            con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
            con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('created_at', ?)", (_now(),))
            # version 3 only adds tables (made above by CREATE TABLE IF NOT EXISTS): an older number is raised
            row = con.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
            try:
                older = int(row[0]) < int(SCHEMA_VERSION)
            except (TypeError, ValueError):
                older = True
            if older:
                con.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (SCHEMA_VERSION,))

    def _migrate(self) -> None:
        """A workspace made before W2f: rebuild `file` (kind 'image_unmatched', kind_source) and `image`
        (any channel, detector) keeping every row and id (the sqlite table-rebuild procedure)."""
        con = self._conn()

        def sql_of(table):
            row = con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
            return row[0] if row and row[0] else ""

        need_file = "image_unmatched" not in sql_of("file")
        need_image = "detector" not in sql_of("image")
        self._migrate_careareas(con, sql_of)
        self._migrate_feature_column(con)
        self._migrate_w5(con, sql_of)
        if not (need_file or need_image):
            return
        try:
            con.execute("PRAGMA foreign_keys=OFF")
            with self._write() as c:
                if need_file:
                    c.execute(FILE_TABLE.replace("CREATE TABLE IF NOT EXISTS file (", "CREATE TABLE file_w2f ("))
                    c.execute("INSERT INTO file_w2f(id, source_id, path, folder, name, kind, size, mtime, status, "
                              "error) SELECT id, source_id, path, folder, name, kind, size, mtime, status, error "
                              "FROM file")
                    c.execute("DROP TABLE file")
                    c.execute("ALTER TABLE file_w2f RENAME TO file")
                    c.execute("CREATE INDEX IF NOT EXISTS file_kind ON file(kind)")
                if need_image:
                    c.execute(IMAGE_TABLE.replace("CREATE TABLE IF NOT EXISTS image (", "CREATE TABLE image_w2f ("))
                    c.execute("INSERT INTO image_w2f(id, file_id, channel, site) SELECT id, file_id, channel, site "
                              "FROM image")
                    c.execute("DROP TABLE image")
                    c.execute("ALTER TABLE image_w2f RENAME TO image")
                c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        finally:
            con.execute("PRAGMA foreign_keys=ON")

    def _migrate_feature_column(self, con) -> None:
        """Schema 4 (D-32): `alignment` and `project_alignment` gain `feature` (the feature an alignment was
        found with; '' for the rows stored before, as for a pooled search). A column with a constant default
        is added in place: every row and key is kept."""
        try:
            for table in ("alignment", "project_alignment"):
                cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table).fetchall()]
                if cols and "feature" not in cols:
                    with self._write() as c:
                        c.execute("ALTER TABLE %s ADD COLUMN feature TEXT NOT NULL DEFAULT ''" % table)
            # schema 5 (D-33): who set a csv's roles; NULL on the rows stored before
            cols = [r[1] for r in con.execute("PRAGMA table_info(sem_dataset)").fetchall()]
            if cols and "roles_source" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE sem_dataset ADD COLUMN roles_source TEXT")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))

    def _migrate_w5(self, con, sql_of) -> None:
        """Schema 6: `sem_collection` gains `wafer_by` ('dataset' on every stored row: D-45, a collection stored
        before is by dataset); `tem_value` gains `dataset` in its key ('' on every stored row: D-42), rebuilt with
        every row kept (the sqlite table-rebuild procedure)."""
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(sem_collection)").fetchall()]
            if cols and "wafer_by" not in cols:
                with self._write() as c:
                    c.execute("ALTER TABLE sem_collection ADD COLUMN wafer_by TEXT NOT NULL DEFAULT 'dataset'")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        if "dataset" in [r[1] for r in con.execute("PRAGMA table_info(tem_value)").fetchall()]:
            return
        try:
            con.execute("PRAGMA foreign_keys=OFF")
            with self._write() as c:
                c.execute(TEM_VALUE_TABLE.replace("CREATE TABLE IF NOT EXISTS tem_value (",
                                                  "CREATE TABLE tem_value_w5 ("))
                c.execute("INSERT INTO tem_value_w5(tem_dataset_id, wafer_id, xindex, yindex, structure, value, dataset) "
                          "SELECT tem_dataset_id, wafer_id, xindex, yindex, structure, value, '' FROM tem_value")
                c.execute("DROP TABLE tem_value")
                c.execute("ALTER TABLE tem_value_w5 RENAME TO tem_value")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        finally:
            con.execute("PRAGMA foreign_keys=ON")

    def _migrate_careareas(self, con, sql_of) -> None:
        """Schema 3 (D-27): `alignment` and `project_alignment` gain `carearea` in their key. An old row takes
        the care area of its csv when the csv's summary lists exactly one (the project's: when the summarised
        SEM csv together have exactly one); otherwise '?', kept and listed but never resolved."""
        need_pair = "carearea" not in sql_of("alignment")
        need_project = "carearea" not in sql_of("project_alignment")
        if not (need_pair or need_project):
            return

        def only(texts):
            areas = set()
            for t in texts:
                areas.update(str(a) for a in _loads_list(t))
            return areas

        try:
            con.execute("PRAGMA foreign_keys=OFF")
            with self._write() as c:
                if need_pair:
                    c.execute(ALIGNMENT_TABLE.replace("CREATE TABLE IF NOT EXISTS alignment (",
                                                      "CREATE TABLE alignment_w3 ("))
                    by_ds = {}
                    for did, ca_json in c.execute("SELECT id, careareas_json FROM sem_dataset").fetchall():
                        areas = only([ca_json]) if ca_json else set()
                        by_ds[int(did)] = areas.pop() if len(areas) == 1 else UNKNOWN_CAREAREA
                    rows = c.execute("SELECT tem_dataset_id, sem_dataset_id, group_key, wafer_key, spec_json, "
                                     "score_json, source, updated_at FROM alignment").fetchall()
                    c.executemany("INSERT INTO alignment_w3(tem_dataset_id, sem_dataset_id, carearea, group_key, "
                                  "wafer_key, spec_json, score_json, source, updated_at) "
                                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                  [(r[0], r[1], by_ds.get(int(r[1]), UNKNOWN_CAREAREA)) + tuple(r[2:]) for r in rows])
                    c.execute("DROP TABLE alignment")
                    c.execute("ALTER TABLE alignment_w3 RENAME TO alignment")
                if need_project:
                    c.execute(PROJECT_ALIGNMENT_TABLE.replace("CREATE TABLE IF NOT EXISTS project_alignment (",
                                                              "CREATE TABLE project_alignment_w3 ("))
                    texts = [r[0] for r in c.execute("SELECT careareas_json FROM sem_dataset").fetchall()]
                    areas = only([t for t in texts if t]) if texts and all(texts) else set()
                    ca = areas.pop() if len(areas) == 1 else UNKNOWN_CAREAREA
                    c.execute("INSERT INTO project_alignment_w3(carearea, group_key, spec_json, features_json, "
                              "score_json, source, updated_at) SELECT ?, group_key, spec_json, features_json, "
                              "score_json, source, updated_at FROM project_alignment", (ca,))
                    c.execute("DROP TABLE project_alignment")
                    c.execute("ALTER TABLE project_alignment_w3 RENAME TO project_alignment")
        except sqlite3.Error as e:
            raise WorkspaceError("The workspace database %s cannot be brought up to date: %s" % (self.db_path, e))
        finally:
            con.execute("PRAGMA foreign_keys=ON")

    # ------------------------------------------------------------------------------------ connections

    def _conn(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            try:
                con = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None, check_same_thread=True)
                con.execute("PRAGMA busy_timeout=5000")
                con.execute("PRAGMA journal_mode=WAL")
                con.execute("PRAGMA synchronous=NORMAL")
                con.execute("PRAGMA foreign_keys=ON")
            except sqlite3.Error as e:
                raise WorkspaceError("The workspace database %s cannot be opened: %s" % (self.db_path, e))
            self._local.con = con
        return con

    def close(self) -> None:
        con = getattr(self._local, "con", None)
        if con is not None:
            try:
                con.close()
            finally:
                self._local.con = None

    @contextmanager
    def _write(self):
        con = self._conn()
        try:
            con.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as e:
            raise WorkspaceError("The workspace database is busy or locked: %s" % e)
        try:
            yield con
            con.execute("COMMIT")
        except BaseException as e:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if isinstance(e, sqlite3.IntegrityError):
                raise WorkspaceError("The change conflicts with the workspace: %s" % e)
            if isinstance(e, sqlite3.Error):
                raise WorkspaceError("Workspace database error: %s" % e)
            raise

    def _query(self, sql: str, params: Sequence[Any] = ()) -> List[tuple]:
        try:
            return self._conn().execute(sql, tuple(params)).fetchall()
        except sqlite3.Error as e:
            raise WorkspaceError("Workspace database error: %s" % e)

    def _one(self, sql: str, params: Sequence[Any] = ()):
        rows = self._query(sql, params)
        return rows[0] if rows else None

    def _frame(self, sql: str, params: Sequence[Any], columns: List[str]) -> pd.DataFrame:
        rows = self._query(sql, params)
        if not rows:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in columns})
        return pd.DataFrame.from_records(rows, columns=columns)

    def _need(self, table: str, id_: int, what: str):
        row = self._one("SELECT id FROM %s WHERE id = ?" % table, (int(id_),))
        if row is None:
            raise WorkspaceError("There is no %s with id %s." % (what, id_))

    @staticmethod
    def _wafer_id(con, lot: str, wafer: str) -> int:
        lot, wafer = str(lot).strip(), str(wafer).strip()
        con.execute("INSERT OR IGNORE INTO wafer(lot, wafer) VALUES (?, ?)", (lot, wafer))
        return int(con.execute("SELECT id FROM wafer WHERE lot = ? AND wafer = ?", (lot, wafer)).fetchone()[0])

    # ---------------------------------------------------------------------------------------- sources

    def add_source(self, path: str, recursive: bool = True) -> int:
        ap = os.path.abspath(str(path))
        with self._write() as con:
            row = con.execute("SELECT id FROM source WHERE path = ?", (ap,)).fetchone()
            if row is not None:
                return int(row[0])
            cur = con.execute("INSERT INTO source(path, recursive, added_at) VALUES (?, ?, ?)",
                              (ap, 1 if recursive else 0, _now()))
            return int(cur.lastrowid)

    def remove_source(self, source_id: int) -> None:
        self._need("source", source_id, "source")
        with self._write() as con:
            con.execute("DELETE FROM source WHERE id = ?", (int(source_id),))
            con.execute("DELETE FROM image_folder WHERE folder NOT IN "
                        "(SELECT f.folder FROM image i JOIN file f ON f.id = i.file_id)")

    def sources(self) -> pd.DataFrame:
        df = self._frame("SELECT s.id, s.path, s.recursive, s.added_at, s.last_scan_at, "
                         "(SELECT COUNT(*) FROM file f WHERE f.source_id = s.id AND f.status != 'missing') "
                         "FROM source s ORDER BY s.id", (),
                         ["id", "path", "recursive", "added_at", "last_scan_at", "n_files"])
        if len(df):
            df["recursive"] = df["recursive"].astype(bool)
        return df

    def _walk(self, root: str, recursive: bool, cancel) -> List[str]:
        found = []
        if recursive:
            for folder, dirs, files in os.walk(root):
                check_cancel(cancel)
                dirs.sort()
                for f in sorted(files):
                    if f.lower().endswith(CSV_EXT + IMAGE_EXT):
                        found.append(os.path.join(folder, f))
        else:
            for f in sorted(os.listdir(root)):
                p = os.path.join(root, f)
                if f.lower().endswith(CSV_EXT + IMAGE_EXT) and os.path.isfile(p):
                    found.append(p)
        return found

    def _image_channels(self, con=None) -> List[str]:
        """The channel spellings registered in the image table, the first registered (lowest id) first."""
        sql = "SELECT channel FROM image GROUP BY channel ORDER BY MIN(id)"
        rows = con.execute(sql).fetchall() if con is not None else self._query(sql)
        return [str(r[0]) for r in rows]

    def _fold_image_channels(self, con) -> int:
        """D-37: rows of one channel in two spellings (a workspace from before the fold, or files of other
        sources not read again) take the one spelling: the built-in's, else the first registered. Returns the
        number of spellings replaced."""
        spell, n = _ChannelSpelling(), 0
        for ch in self._image_channels(con):
            to = spell(ch)
            if to == ch:
                continue
            builtin = _builtin_channel(to)
            if builtin is not None:
                con.execute("UPDATE image SET channel = ?, detector = CASE WHEN detector = '' THEN ? ELSE detector "
                            "END WHERE channel = ?", (to, builtin[1], ch))
            else:
                con.execute("UPDATE image SET channel = ? WHERE channel = ?", (to, ch))
            n += 1
        return n

    def _classify(self, path: str, names: Optional[NameMap] = None,
                  patterns: Optional[Sequence[ImagePattern]] = None, channels: Sequence[str] = ()
                  ) -> Tuple[str, str, Optional[str], Optional[ColumnRoles], Optional[Any]]:
        """(kind, status, error, roles, image name) from the name and, for a csv, its first lines. An image
        file no pattern matches is kept as 'image_unmatched' (not an error: a pattern added later reads it)."""
        low = path.lower()
        if low.endswith(IMAGE_EXT):
            name = parse_image_name(os.path.basename(path), patterns, os.path.dirname(path), channels)
            if name is None:
                return "image_unmatched", "ok", None, None, None
            return "image", "ok", None, None, name
        sn = sniff_csv(path, n_rows=20, names=names)
        if sn.kind == "other_csv" and sn.reason.startswith("cannot be read"):
            return "other_csv", "error", sn.reason, None, None
        return sn.kind, "ok", None, sn.roles, None

    def scan_source(self, source_id: int, cancel=None, progress=None) -> ScanSummary:
        row = self._one("SELECT path, recursive FROM source WHERE id = ?", (int(source_id),))
        if row is None:
            raise WorkspaceError("There is no source with id %s." % source_id)
        root, recursive = row[0], bool(row[1])
        report = ProgressThrottle(progress)
        summary = ScanSummary(source_id=int(source_id))
        known = {r[0]: (r[1], r[2], r[3], r[4], r[5], r[6]) for r in self._query(
            "SELECT path, id, size, mtime, kind, status, kind_source FROM file WHERE source_id = ?",
            (int(source_id),))}
        names = self.name_map()
        patterns = self.image_patterns()
        channels = self._image_channels()
        owned_elsewhere = {r[0] for r in self._query(
            "SELECT path FROM file WHERE source_id != ?", (int(source_id),))}
        if not os.path.isdir(root):
            with self._write() as con:
                cur = con.execute("UPDATE file SET status = 'missing' WHERE source_id = ? AND status != 'missing'",
                                  (int(source_id),))
                summary.n_missing = int(cur.rowcount or 0)
                con.execute("UPDATE source SET last_scan_at = ? WHERE id = ?", (_now(), int(source_id)))
            summary.errors.append("The folder %s does not exist (or cannot be read)." % root)
            return summary
        report(0.0, "Listing %s" % root, force=True)
        try:
            paths = self._walk(root, recursive, cancel)
        except OSError as e:
            summary.errors.append("The folder %s cannot be listed: %s" % (root, e))
            paths = []
        total = max(1, len(paths))
        seen = set()
        known_wafers = [(r[0], r[1]) for r in self._query("SELECT lot, wafer FROM wafer")]
        for start in range(0, len(paths), BATCH):
            check_cancel(cancel)
            batch = []
            for p in paths[start:start + BATCH]:
                ap = os.path.abspath(p)
                if ap in owned_elsewhere:
                    continue
                seen.add(ap)
                try:
                    st = os.stat(ap)
                except OSError as e:
                    summary.errors.append("%s: %s" % (ap, e))
                    continue
                prev = known.get(ap)
                changed = prev is None or prev[1] != st.st_size or abs(float(prev[2]) - st.st_mtime) > 1e-6 \
                    or prev[4] != "ok"
                if prev is not None and not changed:
                    kind = prev[3]
                    summary.by_kind[kind] = summary.by_kind.get(kind, 0) + 1
                    summary.n_files += 1
                    continue
                kind, status, err, roles, img = self._classify(ap, names, patterns, channels)
                if prev is not None and prev[5] == "user" and prev[3] in USER_KINDS and ap.lower().endswith(CSV_EXT):
                    # the user's word on this file holds; a SEM csv keeps its stored roles
                    kind, status, err = prev[3], "ok", None
                    roles = None
                if err:
                    summary.errors.append("%s: %s" % (ap, err))
                if img is not None and img.detector == "SE" and both_detector_words(ap):
                    summary.warnings.append("%s holds both Internal and Topography: read as SE (%s)."
                                            % (os.path.basename(ap), img.channel))
                batch.append((ap, st.st_size, st.st_mtime, kind, status, err, roles, img, prev))
                summary.by_kind[kind] = summary.by_kind.get(kind, 0) + 1
                summary.n_files += 1
                if prev is None:
                    summary.n_new += 1
                elif prev[3] != kind or prev[1] != st.st_size or abs(float(prev[2]) - st.st_mtime) > 1e-6:
                    summary.n_changed += 1
            if batch:
                with self._write() as con:
                    for item in batch:
                        self._upsert_file(con, int(source_id), item, known_wafers)
            report(min(len(paths), start + BATCH) / float(total), "Scanned %d of %d files"
                   % (min(len(paths), start + BATCH), len(paths)))
        gone = [known[p][0] for p in known if p not in seen and known[p][4] != "missing"]
        with self._write() as con:
            for i in range(0, len(gone), BATCH):
                part = gone[i:i + BATCH]
                con.execute("UPDATE file SET status = 'missing' WHERE id IN (%s)" % ",".join("?" * len(part)), part)
            con.execute("UPDATE source SET last_scan_at = ? WHERE id = ?", (_now(), int(source_id)))
            self._fold_image_channels(con)
        summary.n_missing = len(gone)
        report(1.0, "Scanned %d files" % summary.n_files, force=True)
        return summary

    def _upsert_file(self, con, source_id: int, item, known_wafers) -> None:
        ap, size, mtime, kind, status, err, roles, img, prev = item
        folder, name = os.path.dirname(ap), os.path.basename(ap)
        if prev is None:
            cur = con.execute("INSERT INTO file(source_id, path, folder, name, kind, size, mtime, status, error) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (source_id, ap, folder, name, kind, int(size), float(mtime), status, err))
            file_id = int(cur.lastrowid)
        else:
            file_id = int(prev[0])
            con.execute("UPDATE file SET kind = ?, size = ?, mtime = ?, status = ?, error = ? WHERE id = ?",
                        (kind, int(size), float(mtime), status, err, file_id))
        # SEM dataset
        ds = con.execute("SELECT id, roles_json FROM sem_dataset WHERE file_id = ?", (file_id,)).fetchone()
        if kind == "sem_csv":
            if ds is None:
                base = os.path.splitext(name)[0]
                nm, k = base, 1
                while con.execute("SELECT 1 FROM sem_dataset WHERE name = ?", (nm,)).fetchone() is not None:
                    k += 1
                    nm = "%s (%d)" % (base, k)
                con.execute("INSERT INTO sem_dataset(file_id, name, roles_json, roles_source) VALUES (?, ?, ?, ?)",
                            (file_id, nm, roles.to_json() if roles else None, "scan"))
            else:
                keep = None
                if ds[1] and roles is not None:
                    try:
                        old = ColumnRoles.from_json(ds[1])
                        cols = set(roles.key_columns()) | set(roles.features) | set(roles.meta)
                        if set(old.key_columns()) | set(old.features) | set(old.meta) <= cols:
                            keep = ds[1]
                    except (DataError, ValueError, TypeError):
                        keep = None
                new_roles = (keep or roles.to_json()) if roles is not None else ds[1]
                con.execute("UPDATE sem_dataset SET roles_json = ?, features_json = NULL, careareas_json = NULL, "
                            "n_rows = NULL, n_wafers = NULL, n_dies = NULL, n_sites = NULL, summarised_at = NULL "
                            "WHERE id = ?", (new_roles, int(ds[0])))
                if roles is not None and keep is None:   # the scan's new proposal replaces the stored roles
                    con.execute("UPDATE sem_dataset SET roles_source = 'scan' WHERE id = ?", (int(ds[0]),))
                con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(ds[0]),))
        elif ds is not None:
            con.execute("DELETE FROM sem_dataset WHERE id = ?", (int(ds[0]),))
        # image
        con.execute("DELETE FROM image WHERE file_id = ?", (file_id,))
        if kind == "image" and img is not None:
            con.execute("INSERT INTO image(file_id, channel, site, detector) VALUES (?, ?, ?, ?)",
                        (file_id, img.channel, int(img.site), img.detector or ""))
            self._image_folder(con, folder, img, known_wafers)

    def _image_folder(self, con, folder: str, img, known_wafers) -> None:
        """The folder row of an image: lot and wafer a pattern read win over a guess, never over the user."""
        row = con.execute("SELECT wafer_source FROM image_folder WHERE folder = ?", (folder,)).fetchone()
        if img is not None and img.lot and img.wafer:
            if row is None or row[0] != "user":
                wid = self._wafer_id(con, img.lot, img.wafer)
                con.execute("INSERT OR REPLACE INTO image_folder(folder, wafer_id, wafer_source) VALUES (?, ?, 'path')",
                            (folder, wid))
            return
        if row is None:
            guess = guess_wafer_from_path(folder, known_wafers)
            if guess is not None:
                wid = self._wafer_id(con, guess[0], guess[1])
                con.execute("INSERT INTO image_folder(folder, wafer_id, wafer_source) VALUES (?, ?, 'path')",
                            (folder, wid))
            else:
                con.execute("INSERT INTO image_folder(folder, wafer_id, wafer_source) VALUES (?, NULL, 'none')",
                            (folder,))

    def files(self, kind: Optional[str] = None) -> pd.DataFrame:
        cols = ["id", "source_id", "path", "folder", "name", "kind", "size", "mtime", "status", "error"]
        sql = "SELECT %s FROM file" % ", ".join(cols)
        params = []
        if kind is not None:
            sql += " WHERE kind = ?"
            params.append(kind)
        return self._frame(sql + " ORDER BY path", params, cols)

    # ----------------------------------------------------------------------------------- SEM datasets

    def sem_datasets(self) -> pd.DataFrame:
        cols = ["id", "file_id", "name", "path", "n_rows", "n_wafers", "n_dies", "n_sites", "n_features",
                "careareas", "status"]
        rows = self._query("SELECT d.id, d.file_id, d.name, f.path, d.n_rows, d.n_wafers, d.n_dies, d.n_sites, "
                           "d.features_json, d.roles_json, d.careareas_json, f.status "
                           "FROM sem_dataset d JOIN file f ON f.id = d.file_id ORDER BY d.name")
        out = []
        for r in rows:
            feats = _loads_list(r[8])
            if not feats and r[9]:
                try:
                    feats = ColumnRoles.from_json(r[9]).features
                except (DataError, ValueError, TypeError):
                    feats = []
            out.append((r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], len(feats), _loads_list(r[10]), r[11]))
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    def _sem_row(self, dataset_id: int):
        row = self._one("SELECT f.path, d.roles_json FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                        "WHERE d.id = ?", (int(dataset_id),))
        if row is None:
            raise WorkspaceError("There is no SEM dataset with id %s." % dataset_id)
        roles = None
        if row[1]:
            try:
                roles = ColumnRoles.from_json(row[1])
            except (DataError, ValueError, TypeError):
                roles = None
        return row[0], roles

    def _roles_hand_set(self, dataset_id: int, path: str, roles: Optional[ColumnRoles]) -> bool:
        """D-33: True when the stored roles are the user's ('user'), False when the scan proposed them. A row
        stored before schema 5 has no word: its roles are the user's unless they equal what the scan proposes
        for the file now (the scan reads 20 rows with the project's names); the answer is stored."""
        row = self._one("SELECT roles_source FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        source = row[0] if row else None
        if source in ("user", "scan"):
            return source == "user"
        if roles is None:
            return False
        sn = sniff_csv(path, n_rows=20, names=self.name_map())
        hand = sn.roles is None or sn.roles.to_json() != roles.to_json()
        try:
            with self._write() as con:
                con.execute("UPDATE sem_dataset SET roles_source = ? WHERE id = ?",
                            ("user" if hand else "scan", int(dataset_id)))
        except WorkspaceError:
            pass
        return hand

    def _sem_cache_key(self, dataset_id: int) -> Tuple[str, Optional[ColumnRoles], bool, str, NameMap]:
        """(path, stored roles, whether the user set them, the key of its table cache, the name map)."""
        path, roles = self._sem_row(dataset_id)
        hand = self._roles_hand_set(dataset_id, path, roles)
        names = self.name_map()
        return path, roles, hand, table_cache_key(path, roles if hand else None, names=names), names

    def load_sem(self, dataset_id: int, cancel=None, progress=None) -> SemTable:
        """The csv of a SEM dataset. Roles the user set are kept as they are; roles the scan proposed are
        decided again by the load over the whole file (D-33) and the stored roles follow the load."""
        return self._load_sem_keyed(dataset_id, cancel, progress)[0]

    def _load_sem_keyed(self, dataset_id: int, cancel=None, progress=None) -> Tuple[SemTable, str]:
        """load_sem and the key of the table cache it read (W3-data-member-facts: a member's facts go with it)."""
        path, roles, hand, key, names = self._sem_cache_key(dataset_id)
        table = load_sem_cached(path, self.tables_dir, roles=roles if hand else None, cancel=cancel,
                                progress=progress, names=names)
        row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        table.sources = [(int(dataset_id), str(row[0]) if row else "")]  # each read unpickles its own copy
        if not hand and (roles is None or table.roles.to_json() != roles.to_json()):
            try:
                with self._write() as con:
                    con.execute("UPDATE sem_dataset SET roles_json = ?, features_json = CASE WHEN features_json IS "
                                "NULL THEN NULL ELSE ? END WHERE id = ? AND COALESCE(roles_source, '') != 'user'",
                                (table.roles.to_json(), json.dumps(list(table.features)), int(dataset_id)))
            except WorkspaceError:
                pass  # the table is right either way; the stored roles follow at the next load
        return table, key

    # W3-data-member-facts: two small files beside a member's table cache, under tables/facts, named by the
    # table's key (path, size, mtime, loader version, name map, roles) and, for the facts, by what else they
    # depend on. Either one unreadable or of another version is built again; it only costs time.

    def _facts_path(self, name: str) -> str:
        return os.path.join(self.tables_dir, FACTS_FOLDER, name + ".pkl")

    @staticmethod
    def _read_facts(target: str, kind, version: str = FACTS_VERSION) -> Any:
        try:
            with open(target, "rb") as fh:
                obj = pickle.load(fh)
        except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError, ValueError, TypeError):
            return None
        return obj if isinstance(obj, kind) and getattr(obj, "version", None) == version else None

    def _write_facts(self, target: str, obj) -> None:
        try:
            atomic_pickle(obj, target)
        except OSError:
            pass  # facts that cannot be kept are read again at the next load

    def _member_summary(self, dataset_id: int) -> Tuple[_MemberFacts, Optional[str]]:
        """Pass 1 of a `dies=` load: what the feature list needs of a member, from its summary file when the
        table cache is unchanged, else from the table (and the summary is written)."""
        key = self._sem_cache_key(dataset_id)[3]
        target = self._facts_path(key + ".summary")
        got = self._read_facts(target, _MemberFacts) if os.path.isfile(target) else None
        if got is not None:
            return got, key
        t, key = self._load_sem_keyed(dataset_id)
        got = _MemberFacts(t)
        self._write_facts(self._facts_path(key + ".summary"), got)
        return got, key

    def _member_keys(self, dataset_id: int, cancel=None) -> Tuple[SemTable, str]:
        """`_load_sem_keyed` with one row per (die, care area) of the member (its first) and the key columns and
        SRCROW only (W3-data-status-time): from its keys file when the table cache is unchanged, else from the
        table (and the file is written). What tem_coverage's collection read keeps of a member is the same."""
        key = self._sem_cache_key(dataset_id)[3]
        target = self._facts_path(key + ".keys")
        got = self._read_facts(target, _MemberKeys, KEYS_VERSION) if os.path.isfile(target) else None
        if got is None:
            t, key = self._load_sem_keyed(dataset_id, cancel=cancel)
            got = self._keep_member_keys(key, t, force=True)
            self._keep_member_meta(key, t)
        table = replace(got.table, warnings=list(got.table.warnings))
        row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        table.sources = [(int(dataset_id), str(row[0]) if row else "")]
        return table, key

    def _keep_member_keys(self, key: Optional[str], t: SemTable, force: bool = False) -> Optional["_MemberKeys"]:
        """Write the member's keys file from its whole table `t` (as `_load_sem_keyed` returned it) when it is not
        there yet (`force`: always build it); the other loads of a member call it, so tem_coverage reads it warm."""
        if key is None:
            return None
        target = self._facts_path(key + ".keys")
        if not force and os.path.isfile(target):
            return None
        got = _MemberKeys(_keys_table(t))
        self._write_facts(target, got)
        return got

    def _member_meta(self, dataset_id: int) -> "_MemberMeta":
        """A member's metadata counts (W5-data-meta-filter) from its meta file when the table cache is unchanged,
        else from the table (and the file is written): meta_values reads only these."""
        key = self._sem_cache_key(dataset_id)[3]
        target = self._facts_path(key + ".meta")
        got = self._read_facts(target, _MemberMeta, META_VERSION) if os.path.isfile(target) else None
        if got is None:
            t, key = self._load_sem_keyed(dataset_id)
            got = self._keep_member_meta(key, t, force=True)
            if got is None:
                got = _MemberMeta(t)
        return got

    def _keep_member_meta(self, key: Optional[str], t: SemTable, force: bool = False) -> Optional["_MemberMeta"]:
        """Write the member's meta file from its whole table `t` when it is not there yet (`force`: always); every
        collection load of a member calls it beside `_keep_member_keys`, so meta_values reads it warm."""
        if key is None:
            return None
        target = self._facts_path(key + ".meta")
        if not force and os.path.isfile(target):
            return None
        got = _MemberMeta(t)
        self._write_facts(target, got)
        return got

    def _whole_facts(self, key: Optional[str], part: pd.DataFrame, feats: Sequence[str], carearea: Optional[str],
                     dropped: Sequence[Tuple[str, str]], renamed: str, whole, where: Optional[list] = None
                     ) -> _WholeFacts:
        """The member's _WholeFacts from its facts file, else computed on its whole rows (`whole()`: `part`
        with its feature columns) and kept. The file's name holds the table's key, the care area, the feature
        list, the wafers the wafer rules left out, the name an unnamed wafer took, the rows and the numbers the
        groups and grids depend on; `where` (`rows.where_key`, W5-data-meta-filter): the facts of the rows a
        condition keeps (the name of a load without one is unchanged)."""
        if key is None:
            return _member_facts(whole(), feats)
        text = json.dumps([key, FACTS_VERSION, carearea, list(feats), sorted([list(w) for w in dropped]), renamed,
                           int(len(part)), GROUP_SHARE, SPLIT_RATIO, WEAK_SPLIT_RATIO, MEDIAN_RATIO, FLAT_SHARE]
                          + [["gap rule", GAP_RULE]] + ([["where", where]] if where else []))
        target = self._facts_path(key + "." + hashlib.sha1(text.encode("utf-8")).hexdigest()[:16])
        got = self._read_facts(target, _WholeFacts) if os.path.isfile(target) else None
        if got is not None and got.n_rows == len(part) and len(got.labels) == len(feats):
            return got
        got = _member_facts(whole(), feats)
        self._write_facts(target, got)
        return got

    # W3-data-align-facts: the whole collection's facts for the alignment, one small file per (members, care area,
    # feature rule), beside the members' facts

    def _collection_facts_name(self, collection_id: int, features: str, carearea: Optional[str]) -> str:
        """The facts file's name: a hash of the format version, the members in order (id, dataset name, the key
        of its table cache: path, size, mtime, LOADER_VERSION, name map, roles), the feature rule, the care area
        and the constants the groups and grids depend on. The wafer rules' outcome, the feature list and the care
        area's features are decided from these, so they are named through them."""
        members = []
        for did, name in self._members(collection_id):
            try:
                key = self._sem_cache_key(did)[3]
            except (DataError, OSError, ValueError, KeyError) as e:
                key = "error: %s" % e
            members.append([int(did), str(name), key])
        from .align import ONE_CELL
        text = json.dumps([COLLECTION_FACTS_VERSION, members, features, carearea, GROUP_SHARE, SPLIT_RATIO,
                           WEAK_SPLIT_RATIO, MEDIAN_RATIO, FLAT_SHARE, ONE_CELL, self._wafer_by(collection_id)]
                          + [["gap rule", GAP_RULE]])
        return "collection." + hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]

    def collection_facts(self, collection_id: int, carearea: Optional[str] = None, features: str = "union",
                         cancel=None, progress=None) -> CollectionFacts:
        """What the alignment reads from every die of a collection (contracts 1.5, 1.8; W3-data-align-facts):
        the stack's die pitch and local shift, its location groups, each feature's and each group's position
        grid with its clusters' lower bounds, every die, as `load_sem_collection(collection_id, features,
        carearea=carearea)` followed by add_local_coords, features_in_carearea and location_groups would read
        them. Kept in cache/tables/facts (about 0.1 to 1 MB); a file that does not read, or of another format,
        is built again (one pass over the members, a feature column held as float32 1/NaN). [thread]"""
        if features not in ("common", "union"):
            raise WorkspaceError("features is 'common' or 'union', not %r." % (features,))
        if carearea is not None:
            carearea = normalize_carearea(carearea)
        name = self._collection_facts_name(collection_id, features, carearea)
        target = self._facts_path(name)
        got = None
        if os.path.isfile(target):
            try:
                with open(target, "rb") as fh:
                    got = pickle.load(fh)
            except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError, ValueError, TypeError,
                    IndexError, KeyError):
                got = None
        if isinstance(got, CollectionFacts) and getattr(got, "version", None) == COLLECTION_FACTS_VERSION:
            return got
        lean = self._load_collection(collection_id, features, cancel, progress, carearea, None, False, _lean=True)
        check_cancel(cancel)
        meta = list(lean.df.attrs.pop("meta", []))
        ints = list(lean.df.attrs.pop("int_columns", []))
        plan = lean.df.attrs.pop("plan", {})
        got = build_collection_facts(lean.df, lean.features)
        got.union = list(plan.get("union", lean.features))
        got.roles = plan.get("roles", lean.roles)
        got.n_members = int(plan.get("n_members", len(lean.sources)))
        got.files = dict(plan.get("files", {}))
        got.n_dropped = dict(plan.get("n_dropped", {}))
        got.source_names = dict(plan.get("source_names", lean.source_names))
        got.drop_wafers = dict(plan.get("drop_wafers", {}))
        got.key = name
        got.wafer_by = self._wafer_by(collection_id)
        got.carearea = carearea
        # W6-data-sample: a group whose csv read different grids is said on the collection too
        got.warnings = list(lean.warnings) + [n for g in got.groups for n in g.notes if is_layout_note(n)]
        got.sources = list(lean.sources)
        got.careareas = list(lean.careareas)
        got.meta = meta
        got.int_columns = ints
        del lean
        self._write_facts(target, got)
        return got

    def collection_die_rows(self, collection_id: int, dies: pd.DataFrame, carearea: Optional[str] = None,
                            features: str = "union", facts: Optional[CollectionFacts] = None) -> pd.DataFrame:
        """The rows of a few dies as `load_sem_collection(collection_id, features, carearea=carearea).df` holds
        them (W3-data-align-facts: the Alignment tab draws a die it shows), read from the table cache of the
        members those dies come from only, without the guards of a `dies=` load: the same rows in the same order
        and the same values; LOTID, WAFERID, CAREAREA and SOURCE are categorical of their own categories. A die
        the collection does not hold gives no row. `facts`: the collection's facts when the caller has them."""
        if facts is None:
            facts = self.collection_facts(collection_id, carearea=carearea, features=features)
        need = [LOTID, WAFERID, XINDEX, YINDEX]
        if not isinstance(dies, pd.DataFrame) or any(c not in dies.columns for c in need):
            raise WorkspaceError("dies is a frame with the columns %s." % ", ".join(need))
        cols = KEY_COLUMNS + list(facts.features) + list(facts.meta) + [SRCROW]
        dies = self._dies_as_collection(collection_id, dies)       # TEM in the csv's spelling too
        d = dies[need].drop_duplicates().astype({LOTID: str, WAFERID: str})
        d = d.assign(**{XINDEX: pd.to_numeric(d[XINDEX]), YINDEX: pd.to_numeric(d[YINDEX])})
        hit = facts.dies.merge(d, on=need, how="inner")
        names = dict(self._members(collection_id))
        by_dataset = getattr(facts, "wafer_by", "dataset") == "dataset"
        rename_empty = len(names) > 1 and not by_dataset
        parts = []
        for sid in pd.unique(hit[SOURCEID]):
            mine = hit.loc[hit[SOURCEID] == sid, need]
            t = self._load_sem_keyed(int(sid))[0]
            mset = set(t.features)
            src = t.df
            one = _n_wafers(src) <= 1
            if carearea is not None:
                src = src.loc[(src[CAREAREA].astype(str) == str(carearea)).to_numpy()]
            lot = src[LOTID].astype(str).to_numpy()
            waf = src[WAFERID].astype(str).to_numpy()
            waf_csv = waf
            if by_dataset:
                name = names.get(int(sid), "")
                waf = np.full(len(waf), name, dtype=object) if one else (name + ":") + waf.astype(object)
            elif rename_empty:
                waf = np.where((lot == "") & (waf == ""), names.get(int(sid), ""), waf)
            key = pd.DataFrame({LOTID: lot, WAFERID: waf, XINDEX: pd.to_numeric(src[XINDEX]).to_numpy(),
                                YINDEX: pd.to_numeric(src[YINDEX]).to_numpy()})
            on = key.merge(mine.assign(_hit=True), on=need, how="left")["_hit"].fillna(False).to_numpy(dtype=bool)
            part = src.loc[on]
            not_feat = [f for f in facts.features if f not in mset and f in part.columns]
            if not_feat:
                part = part.drop(columns=not_feat)
            part = part.reindex(columns=cols)
            part[WAFERID] = waf[on]
            if by_dataset:
                part[WAFERID_CSV] = waf_csv[on].astype(object)
            part[SOURCE] = names.get(int(sid), "")
            part[SOURCEID] = np.int64(sid)
            parts.append(part)
        if parts:
            out = pd.concat(parts, ignore_index=True, sort=False)
        else:
            out = pd.DataFrame({c: pd.Series([], dtype=object) for c in cols + [SOURCE, SOURCEID]})
        for c in facts.int_columns:
            if c in out.columns and len(out):
                out[c] = out[c].astype(np.int64)
        for c in facts.features:
            if out[c].dtype != np.float64:
                out[c] = out[c].astype(np.float64)
        for c in (SOURCE, LOTID, WAFERID, CAREAREA):
            out[c] = out[c].astype("category")
        return out

    # W3-data-collection-plan (E-251, E-252; D-39): predicting a collection one csv at a time

    def collection_plan(self, collection_id: int, carearea: Optional[str] = None, features: str = "union",
                        cancel=None, progress=None) -> CollectionPlan:
        """What the collection decides on its whole members (CollectionPlan), from its facts (contracts 1.8: kept
        in cache/tables/facts, named by the members' table keys, so a changed csv, name map or roles gives a new
        plan). Warm: no csv row is read. Cold: one pass over the members builds the facts and leaves each member's
        table cache, so `load_sem_member` reads the cache. `carearea=None`: the collection's only care area
        (DataError naming them when it has several). [thread]"""
        if carearea is None:
            cas = list(self.collection_careareas(collection_id)) or [""]
            if len(cas) > 1:
                raise DataError("The SEM collection has %d care areas (%s): a prediction is of one care area (D-27), "
                                "pass carearea=." % (len(cas), ", ".join(a if a else "(none)" for a in cas)))
            carearea = cas[0]
        facts = self.collection_facts(collection_id, carearea=normalize_carearea(carearea), features=features,
                                      cancel=cancel, progress=progress)
        return CollectionPlan(facts, collection_id)

    def load_sem_member(self, plan: CollectionPlan, dataset_id: int, cancel=None, progress=None,
                        where: Optional[Dict[str, Sequence[str]]] = None) -> Optional[SemTable]:
        """One member's rows as the stacked collection holds them (`load_sem_collection(plan.collection_id,
        features, carearea=plan.carearea).df`, the rows with SOURCEID == dataset_id, index from 0): the stack's
        columns (a feature the member lacks, or holds as text, is NaN), the care area's rows, an empty lot and
        wafer named after the dataset, the wafer rules' rows left out, SOURCE and SOURCEID, the same dtypes. The
        SemTable's features, roles and source_names are the plan's, `careareas` the plan's one, `sources` and
        `files` this member's, `warnings` empty. None when the member gives no row. `where` (W5-data-meta-filter):
        only the rows `rows.filter_rows(df, where)` keeps (the stack's `load_sem_collection(..., where=)` rows of
        this member; the plan, its features among them, stays the whole collection's); None when none is
        left. [thread]"""
        import dataclasses
        sets = where_sets(where)
        if sets:
            lack = [c for c in sets if c not in set(plan.columns) | {SOURCE, SOURCEID}]
            if lack:
                raise DataError("where names %s, which the rows of the SEM collection do not have (its metadata "
                                "columns: %s)." % (", ".join(lack), ", ".join(plan.meta) if plan.meta else "none"))
        names = dict(plan.sources)
        if int(dataset_id) not in names:
            return None
        name = names[int(dataset_id)]
        area = str(plan.carearea if plan.carearea is not None else "")
        t = self.load_sem(int(dataset_id), cancel=cancel, progress=progress)
        mine = set(t.features)
        not_feat = [f for f in plan.union if f not in mine and f in t.df.columns]
        src = t.df.drop(columns=not_feat) if not_feat else t.df
        by_dataset = getattr(plan, "wafer_by", "dataset") == "dataset"
        n_csv_wafers = _n_wafers(src) if by_dataset else 0
        part = src.reindex(columns=KEY_COLUMNS + list(plan.union) + list(plan.meta) + [SRCROW])
        sel = (part[CAREAREA].astype(str) == area).to_numpy()
        if not sel.any():
            return None
        if not sel.all():
            part = part.loc[sel].reset_index(drop=True)
        if by_dataset:
            part = _wafers_by_dataset(part, name, n_csv_wafers <= 1)
        elif plan.n_members > 1:
            empty = ((part[LOTID] == "") & (part[WAFERID] == "")).to_numpy()
            if empty.any():
                part.loc[empty, WAFERID] = name
        drop = plan.drop_wafers.get(int(dataset_id)) or set()
        if drop:
            lab = list(zip(part[LOTID].astype(str), part[WAFERID].astype(str)))
            keep = np.array([w not in drop for w in lab], dtype=bool)
            part = part.loc[keep]
        if not len(part):
            return None
        gone = [c for c in part.columns if c not in plan.columns]
        part = part.drop(columns=gone).reset_index(drop=True)
        part[SOURCE] = name
        part[SOURCEID] = np.int64(dataset_id)
        if sets:
            wkeep = np.ones(len(part), dtype=bool)
            for col, allowed in sets.items():
                wkeep &= cells_in(part[col], allowed)
            if not wkeep.any():
                return None
            if not wkeep.all():
                part = part.loc[wkeep].reset_index(drop=True)
        for c in (SITE, XINDEX, YINDEX, SOURCEID, SRCROW):
            if c in part.columns and part[c].dtype != np.int64 and not part[c].isna().any():
                part[c] = part[c].astype(np.int64)
        for c in plan.features:
            if part[c].dtype != np.float64:
                part[c] = part[c].astype(np.float64)
        for c in (SOURCE, LOTID, WAFERID, CAREAREA):
            part[c] = part[c].astype("category")
        return dataclasses.replace(t, path="", df=part, roles=plan.roles, features=list(plan.features),
                                   careareas=[area], n_dropped_rows=plan.n_dropped.get(int(dataset_id), 0),
                                   warnings=[], source_names=dict(plan.source_names), sources=[(int(dataset_id), name)],
                                   files=[plan.files.get(int(dataset_id), ("", -1, -1))])

    def summarise_sem(self, dataset_id: int, cancel=None, progress=None) -> None:
        table = self.load_sem(dataset_id, cancel=cancel, progress=progress)
        check_cancel(cancel)
        df = table.df
        per_wafer = df.groupby([LOTID, WAFERID], sort=True, observed=True).agg(n_rows=(XINDEX, "size"))
        dies = df[DIE_KEYS].drop_duplicates()
        per_wafer["n_dies"] = dies.groupby([LOTID, WAFERID], observed=True).size()
        sites = df.loc[df[SITE] >= 0, [LOTID, WAFERID, SITE]].drop_duplicates()
        with self._write() as con:
            con.execute("UPDATE sem_dataset SET roles_json = ?, features_json = ?, careareas_json = ?, n_rows = ?, "
                        "n_wafers = ?, n_dies = ?, n_sites = ?, summarised_at = ? WHERE id = ?",
                        (table.roles.to_json(), json.dumps(list(table.features)), json.dumps(list(table.careareas)),
                         int(len(df)), int(len(per_wafer)), int(len(dies)), int(len(sites)), _now(), int(dataset_id)))
            con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(dataset_id),))
            for (lot, waf), r in per_wafer.iterrows():
                wid = self._wafer_id(con, lot, waf)
                con.execute("INSERT INTO sem_dataset_wafer(dataset_id, wafer_id, n_dies, n_rows) VALUES (?, ?, ?, ?)",
                            (int(dataset_id), wid, int(r["n_dies"]), int(r["n_rows"])))
            self._reguess_folders(con)

    def _reguess_folders(self, con) -> None:
        known = [(r[0], r[1]) for r in con.execute("SELECT lot, wafer FROM wafer").fetchall()]
        for (folder,) in con.execute("SELECT folder FROM image_folder WHERE wafer_source = 'none'").fetchall():
            guess = guess_wafer_from_path(folder, known)
            if guess is not None:
                wid = self._wafer_id(con, guess[0], guess[1])
                con.execute("UPDATE image_folder SET wafer_id = ?, wafer_source = 'path' WHERE folder = ?",
                            (wid, folder))

    def set_sem_roles(self, dataset_id: int, roles: ColumnRoles) -> None:
        self._need("sem_dataset", dataset_id, "SEM dataset")
        with self._write() as con:
            con.execute("UPDATE sem_dataset SET roles_json = ?, roles_source = 'user', features_json = NULL, "
                        "careareas_json = NULL, n_rows = NULL, n_wafers = NULL, n_dies = NULL, n_sites = NULL, "
                        "summarised_at = NULL WHERE id = ?", (roles.to_json(), int(dataset_id)))
            con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(dataset_id),))

    def wafers(self, dataset_id: Optional[int] = None) -> pd.DataFrame:
        cols = [LOTID, WAFERID, "n_dies", "n_rows"]
        if dataset_id is not None:
            self._need("sem_dataset", dataset_id, "SEM dataset")
            return self._frame("SELECT w.lot, w.wafer, sw.n_dies, sw.n_rows FROM sem_dataset_wafer sw "
                               "JOIN wafer w ON w.id = sw.wafer_id WHERE sw.dataset_id = ? ORDER BY w.lot, w.wafer",
                               (int(dataset_id),), cols)
        return self._frame("SELECT w.lot, w.wafer, SUM(sw.n_dies), SUM(sw.n_rows) FROM wafer w "
                           "LEFT JOIN sem_dataset_wafer sw ON sw.wafer_id = w.id GROUP BY w.id ORDER BY w.lot, w.wafer",
                           (), cols)

    # ----------------------------------------------------------------------------------- TEM datasets

    def tem_datasets(self) -> pd.DataFrame:
        cols = ["id", "name", "origin", "path", "structures", "n_values", "n_dies", "n_wafers", "updated_at"]
        rows = self._query(
            "SELECT t.id, t.name, t.origin, COALESCE(f.path, ''), t.structures_json, "
            "(SELECT COUNT(*) FROM tem_value v WHERE v.tem_dataset_id = t.id), "
            "(SELECT COUNT(*) FROM (SELECT DISTINCT wafer_id, xindex, yindex, dataset FROM tem_value v "
            "  WHERE v.tem_dataset_id = t.id)), "
            "(SELECT COUNT(*) FROM (SELECT DISTINCT wafer_id, dataset FROM tem_value v WHERE v.tem_dataset_id = t.id)), "
            "t.updated_at "
            "FROM tem_dataset t LEFT JOIN file f ON f.id = t.file_id ORDER BY t.name")
        out = [(r[0], r[1], r[2], r[3], _loads_list(r[4]), r[5], r[6], r[7], r[8]) for r in rows]
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    @staticmethod
    def _prepare_values(values: pd.DataFrame, structures: Sequence[str]) -> Tuple[pd.DataFrame, List[str]]:
        need = [LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, TEM]
        missing = [c for c in need if c not in values.columns]
        if missing:
            raise WorkspaceError("The TEM values lack the column%s %s." % ("s" if len(missing) > 1 else "",
                                                                          ", ".join(missing)))
        v = values[need].copy()
        # D-42: the csv dataset a row names; a frame without the column names none
        v[DATASET] = dataset_cells(values[DATASET]) if DATASET in values.columns else ""
        # to_float: a value or die number handed as text with U+2212 keeps its sign (D-23)
        v[TEM] = to_float(v[TEM])
        v[XINDEX] = to_float(v[XINDEX])
        v[YINDEX] = to_float(v[YINDEX])
        v = v.loc[v[TEM].notna() & v[XINDEX].notna() & v[YINDEX].notna()]
        v[LOTID] = map_text(v[LOTID], normalize_wafer_text)   # D-29: '3.0' is '3'
        v[WAFERID] = map_text(v[WAFERID], normalize_wafer_text)
        v[STRUCTURE] = v[STRUCTURE].astype(str).str.strip()
        v[XINDEX] = v[XINDEX].astype(np.int64)
        v[YINDEX] = v[YINDEX].astype(np.int64)
        v = v.groupby([LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, DATASET], as_index=False, sort=False,
                      observed=True)[TEM].mean()
        structs = [str(s) for s in structures]
        extra = sorted(set(v[STRUCTURE].tolist()) - set(structs), key=natural_key)
        return v, structs + extra

    def _insert_values(self, con, tem_id: int, v: pd.DataFrame) -> None:
        wafer_ids = {}
        for lot, waf in v[[LOTID, WAFERID]].drop_duplicates().itertuples(index=False, name=None):
            wafer_ids[(lot, waf)] = self._wafer_id(con, lot, waf)
        wid = [wafer_ids[k] for k in zip(v[LOTID].tolist(), v[WAFERID].tolist())]
        rows = list(zip([int(tem_id)] * len(v), wid, v[XINDEX].astype(int).tolist(), v[YINDEX].astype(int).tolist(),
                        v[STRUCTURE].tolist(), v[TEM].astype(float).tolist(), v[DATASET].astype(str).tolist()))
        con.executemany("INSERT INTO tem_value(tem_dataset_id, wafer_id, xindex, yindex, structure, value, dataset) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)

    def create_tem_dataset(self, name: str, values: pd.DataFrame, structures: Sequence[str],
                           origin: str = "manual", file_id: Optional[int] = None,
                           mapping=None) -> int:
        name = str(name).strip()
        if not name:
            raise WorkspaceError("A TEM dataset needs a name.")
        if origin not in ("file", "manual"):
            raise WorkspaceError("The origin of a TEM dataset is 'file' or 'manual', not %r." % (origin,))
        if file_id is not None:
            self._need("file", file_id, "file")
        v, structs = self._prepare_values(values, structures)
        now = _now()
        with self._write() as con:
            if con.execute("SELECT 1 FROM tem_dataset WHERE name = ?", (name,)).fetchone() is not None:
                raise WorkspaceError("A TEM dataset named %s exists already." % name)
            cur = con.execute("INSERT INTO tem_dataset(name, origin, file_id, mapping_json, structures_json, "
                              "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                              (name, origin, int(file_id) if file_id is not None else None,
                               mapping.to_json() if mapping is not None else None, json.dumps(structs), now, now))
            tem_id = int(cur.lastrowid)
            self._insert_values(con, tem_id, v)
        return tem_id

    def tem_values(self, tem_dataset_id: int) -> pd.DataFrame:
        row = self._one("SELECT structures_json FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))
        if row is None:
            raise WorkspaceError("There is no TEM dataset with id %s." % tem_dataset_id)
        structs = [str(s) for s in _loads_list(row[0])]
        rows = self._query("SELECT w.lot, w.wafer, v.xindex, v.yindex, v.structure, v.value, v.dataset FROM tem_value v "
                           "JOIN wafer w ON w.id = v.wafer_id WHERE v.tem_dataset_id = ?", (int(tem_dataset_id),))
        extra = sorted({r[4] for r in rows} - set(structs), key=natural_key)
        structs = structs + extra
        order = {s: i for i, s in enumerate(structs)}
        out = pd.DataFrame({
            LOTID: pd.Series([r[0] for r in rows], dtype=object),
            WAFERID: pd.Series([r[1] for r in rows], dtype=object),
            XINDEX: pd.Series([r[2] for r in rows], dtype=np.int64),
            YINDEX: pd.Series([r[3] for r in rows], dtype=np.int64),
            STRUCTURE: pd.Series([r[4] for r in rows], dtype=object),
            ORD: pd.Series([order[r[4]] for r in rows], dtype=np.int64),
            TEM: pd.Series([r[5] for r in rows], dtype=np.float64),
            DATASET: pd.Series([r[6] for r in rows], dtype=object),
        })
        # D-42: DATASET last ('' on every row stored before or read without the column); a csv's rows together
        out = out.sort_values([DATASET] + DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
        out.attrs["structures"] = structs
        out.attrs["warnings"] = []
        return out

    def replace_tem_values(self, tem_dataset_id: int, values: pd.DataFrame,
                           structures: Optional[Sequence[str]] = None) -> None:
        row = self._one("SELECT structures_json FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))
        if row is None:
            raise WorkspaceError("There is no TEM dataset with id %s." % tem_dataset_id)
        base = list(structures) if structures is not None else _loads_list(row[0])
        v, structs = self._prepare_values(values, base)
        with self._write() as con:
            con.execute("DELETE FROM tem_value WHERE tem_dataset_id = ?", (int(tem_dataset_id),))
            self._insert_values(con, int(tem_dataset_id), v)
            con.execute("UPDATE tem_dataset SET structures_json = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(structs), _now(), int(tem_dataset_id)))

    def rename_tem_dataset(self, tem_dataset_id: int, name: str) -> None:
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        name = str(name).strip()
        if not name:
            raise WorkspaceError("A TEM dataset needs a name.")
        with self._write() as con:
            row = con.execute("SELECT id FROM tem_dataset WHERE name = ?", (name,)).fetchone()
            if row is not None and int(row[0]) != int(tem_dataset_id):
                raise WorkspaceError("A TEM dataset named %s exists already." % name)
            con.execute("UPDATE tem_dataset SET name = ?, updated_at = ? WHERE id = ?",
                        (name, _now(), int(tem_dataset_id)))

    def delete_tem_dataset(self, tem_dataset_id: int) -> None:
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        with self._write() as con:
            con.execute("DELETE FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))

    # ------------------------------------------------------------------------------------- alignments

    @staticmethod
    def _wafer_key(wafer: Optional[Tuple[str, str]]) -> str:
        if wafer is None:
            return ""
        return "%s|%s" % (str(wafer[0]).strip(), str(wafer[1]).strip())

    # care areas (D-27): carearea=None means the csv's (collection's, project's) only care area

    def _dataset_careareas(self, dataset_id: int) -> List[str]:
        """The care areas of one SEM dataset, from its summary (summarised now when it is not yet)."""
        row = self._one("SELECT careareas_json FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        if row is None:
            raise WorkspaceError("There is no SEM dataset with id %s." % dataset_id)
        if row[0] is None:
            self.summarise_sem(dataset_id)
            row = self._one("SELECT careareas_json FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        return sort_careareas(normalize_carearea(a) for a in _loads_list(row[0] if row else None))

    @staticmethod
    def _pick_carearea(carearea: Optional[str], areas: Sequence[str], what: str) -> str:
        if carearea is not None:
            ca = normalize_carearea(carearea)  # D-29: 1, "1" and 1.0 are one care area
            if ca == UNKNOWN_CAREAREA:
                raise WorkspaceError("'?' marks alignments stored before care areas were kept apart; it is not "
                                     "a care area.")
            return ca
        areas = sort_careareas(normalize_carearea(a) for a in areas)
        if len(areas) > 1:
            raise DataError("%s has %d care areas (%s): an alignment belongs to one care area, pass carearea="
                            % (what, len(areas), ", ".join(a if a else "(none)" for a in areas)))
        return areas[0] if areas else ""

    def _sem_carearea(self, sem_dataset_id: int, carearea: Optional[str]) -> str:
        if carearea is not None:
            return self._pick_carearea(carearea, [], "")
        row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(sem_dataset_id),))
        return self._pick_carearea(None, self._dataset_careareas(sem_dataset_id),
                                   "The csv %s" % (row[0] if row else sem_dataset_id))

    def _project_carearea(self, carearea: Optional[str]) -> str:
        """None: the project's only care area over its summarised SEM csv (else over its stored alignments)."""
        if carearea is not None:
            return self._pick_carearea(carearea, [], "")
        # every SEM csv counts (one not summarised yet is summarised now, through the cache), so the answer
        # does not change as summaries arrive; a csv that does not load has no care area to offer
        areas = set()
        for (did,) in self._query("SELECT d.id FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                                  "WHERE f.status != 'missing'"):
            try:
                areas.update(self._dataset_careareas(int(did)))
            except DataError:
                continue
        return self._pick_carearea(None, areas, "The project")

    def save_alignment(self, tem_dataset_id: int, sem_dataset_id: int, group_key: str,
                       spec: AlignmentSpec, score: Optional[Dict[str, Any]] = None,
                       source: str = "user", wafer: Optional[Tuple[str, str]] = None,
                       carearea: Optional[str] = None, feature: str = "") -> None:
        """`feature` (D-32): the feature the alignment was found with, '' for a pooled search."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        self._need("sem_dataset", sem_dataset_id, "SEM dataset")
        if source not in ("auto", "user"):
            raise WorkspaceError("The source of an alignment is 'auto' or 'user', not %r." % (source,))
        ca = self._sem_carearea(sem_dataset_id, carearea)
        score_json = json.dumps(_clean_json(score)) if score is not None else None
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO alignment(tem_dataset_id, sem_dataset_id, carearea, group_key, "
                        "wafer_key, spec_json, score_json, source, updated_at, feature) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (int(tem_dataset_id), int(sem_dataset_id), ca, str(group_key), self._wafer_key(wafer),
                         spec.to_json(), score_json, source, _now(), str(feature or "")))

    def delete_alignment(self, tem_dataset_id: int, sem_dataset_id: int, group_key: str,
                         wafer: Optional[Tuple[str, str]] = None, carearea: Optional[str] = None) -> None:
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        self._need("sem_dataset", sem_dataset_id, "SEM dataset")
        ca = self._sem_carearea(sem_dataset_id, carearea)
        with self._write() as con:
            con.execute("DELETE FROM alignment WHERE tem_dataset_id = ? AND sem_dataset_id = ? AND carearea = ? "
                        "AND group_key = ? AND wafer_key = ?",
                        (int(tem_dataset_id), int(sem_dataset_id), ca, str(group_key), self._wafer_key(wafer)))

    def alignments(self, tem_dataset_id: int, sem_dataset_id: int, carearea: Optional[str] = None
                   ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]:
        """(this pair's own alignments by group key, overrides by wafer), of one care area (D-27). The wafers of
        the overrides are spelled as `load_sem_dataset` spells the csv's wafers (W5-data-single-csv: ALL_SEM's rule),
        whichever spelling they were stored under (the csv's own cells, or a collection's by dataset)."""
        defaults, stored = self._stored_alignments(tem_dataset_id, sem_dataset_id, carearea)
        if not stored:
            return defaults, stored
        by_dataset = self._wafer_by(ALL_SEM) == "dataset"
        name = str(self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(sem_dataset_id),))[0])
        cells = self._member_wafers(sem_dataset_id)
        one = len(cells) <= 1
        cset = set(cells)
        overrides = {}
        for w, specs in self._overrides_as_cells(stored, name, cells).items():
            # a key naming no wafer of the csv stays as stored (it reaches no row either way)
            key = (w[0], _dataset_wafer(name, w[1], one)) if by_dataset and w in cset else w
            overrides.setdefault(key, {}).update(specs)
        return defaults, overrides

    @staticmethod
    def _overrides_as_cells(stored: Dict[Tuple[str, str], Dict[str, AlignmentSpec]], name: str,
                            cells: Sequence[Tuple[str, str]]) -> Dict[Tuple[str, str], Dict[str, AlignmentSpec]]:
        """Stored overrides of one csv by the csv's own (lot, wafer) cells: a key stored in a collection's spelling by
        dataset (`name`, or `name:<wafer id>`) goes to the csv's wafer it names; a key of the csv's cells stays and
        wins over the same wafer stored the other way; a key naming no wafer of the csv stays as stored."""
        cset = set(cells)
        one = len(cells) <= 1
        out, exact = {}, {}
        for (lot, w), specs in stored.items():
            lot, w = str(lot), str(w)
            if (lot, w) in cset:
                exact.setdefault((lot, w), {}).update(specs)
                continue
            key = (lot, w)
            if w == name and one and cells:
                key = (lot, cells[0][1]) if (lot, cells[0][1]) in cset else cells[0]
            elif w.startswith(name + ":") and (lot, w[len(name) + 1:]) in cset:
                key = (lot, w[len(name) + 1:])
            out.setdefault(key, {}).update(specs)
        for key, specs in exact.items():
            out.setdefault(key, {}).update(specs)       # the csv's own spelling last: it wins
        return out

    def _stored_alignments(self, tem_dataset_id: int, sem_dataset_id: int, carearea: Optional[str] = None
                           ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]:
        """alignments() as stored: the overrides by the wafer key they were saved under."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        self._need("sem_dataset", sem_dataset_id, "SEM dataset")
        ca = self._sem_carearea(sem_dataset_id, carearea)
        rows = self._query("SELECT group_key, wafer_key, spec_json FROM alignment WHERE tem_dataset_id = ? "
                           "AND sem_dataset_id = ? AND carearea = ? ORDER BY group_key, wafer_key",
                           (int(tem_dataset_id), int(sem_dataset_id), ca))
        defaults, overrides = {}, {}
        for key, wkey, spec in rows:
            try:
                s = AlignmentSpec.from_json(spec)
            except (ValueError, TypeError):
                continue
            if wkey == "":
                defaults[key] = s
            else:
                lot, _, waf = wkey.partition("|")
                overrides.setdefault((lot, waf), {})[key] = s
        return defaults, overrides

    def alignment_rows(self, tem_dataset_id: int, sem_dataset_id: int, carearea: Optional[str] = None) -> pd.DataFrame:
        """The stored alignments of one care area with score and source, plus the rows kept under '?' (stored
        before care areas were kept apart: the UI says "align again"); last column `carearea`."""
        cols = ["group_key", "wafer_key", "spec", "score", "source", "updated_at", "carearea", "feature"]
        ca = self._sem_carearea(sem_dataset_id, carearea)
        rows = self._query("SELECT group_key, wafer_key, spec_json, score_json, source, updated_at, carearea, "
                           "feature FROM alignment WHERE tem_dataset_id = ? AND sem_dataset_id = ? "
                           "AND carearea IN (?, ?) ORDER BY carearea = ?, group_key, wafer_key",
                           (int(tem_dataset_id), int(sem_dataset_id), ca, UNKNOWN_CAREAREA, UNKNOWN_CAREAREA))
        out = [(r[0], r[1], AlignmentSpec.from_json(r[2]), json.loads(r[3]) if r[3] else None, r[4], r[5], r[6],
                r[7] or "") for r in rows]
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    # ----------------------------------------------------------------- collections of SEM csv (D-25)

    def _members(self, collection_id: int) -> List[Tuple[int, str]]:
        """(dataset id, name) of a collection's members, in member order. ALL_SEM: every SEM csv whose file
        is not missing, by name. A one-csv id (`one_csv_collection`, < 0): that dataset alone."""
        if int(collection_id) < 0:
            did = -int(collection_id)
            self._need("sem_dataset", did, "SEM dataset")
            rows = self._query("SELECT id, name FROM sem_dataset WHERE id = ?", (did,))
        elif int(collection_id) == ALL_SEM:
            rows = self._query("SELECT d.id, d.name FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                               "WHERE f.status != 'missing' ORDER BY d.name, d.id")
        else:
            self._need("sem_collection", collection_id, "SEM collection")
            rows = self._query("SELECT d.id, d.name FROM sem_collection_member m JOIN sem_dataset d "
                               "ON d.id = m.dataset_id WHERE m.collection_id = ? ORDER BY m.position, d.id",
                               (int(collection_id),))
        return [(int(r[0]), str(r[1])) for r in rows]

    @staticmethod
    def _check_wafer_by(wafer_by) -> str:
        w = str(wafer_by).strip().lower() if wafer_by is not None else ""
        if w not in WAFER_BY:
            raise WorkspaceError("wafer_by is %s, not %r." % (" or ".join("'%s'" % x for x in WAFER_BY), wafer_by))
        return w

    def _wafer_by(self, collection_id: int) -> str:
        """What a wafer of the collection is (D-41, D-45): 'dataset' (the default, also for ALL_SEM and a
        collection stored before) or 'ids'. One csv picked alone (a one-csv id) follows ALL_SEM's rule."""
        if int(collection_id) <= ALL_SEM:
            got = self._meta(ALL_SEM_WAFER_BY)
        else:
            row = self._one("SELECT wafer_by FROM sem_collection WHERE id = ?", (int(collection_id),))
            got = row[0] if row else None
        return got if got in WAFER_BY else WAFER_BY[0]

    def sem_collections(self) -> pd.DataFrame:
        """id, name, members, n_members, n_wafers, n_dies, n_rows, builtin, wafer_by; ALL_SEM first, then by name.
        The counts come from the members' summaries; None while a member is not summarised. Under wafer_by
        'dataset' each member's (lot, wafer) is a wafer of its own (D-41, D-45)."""
        cols = ["id", "name", "members", "n_members", "n_wafers", "n_dies", "n_rows", "builtin", "wafer_by"]
        n_rows = {int(r[0]): r[1] for r in self._query("SELECT id, n_rows FROM sem_dataset")}
        per_wafer = {}
        for did, lot, waf, nd in self._query("SELECT sw.dataset_id, w.lot, w.wafer, sw.n_dies FROM sem_dataset_wafer sw "
                                             "JOIN wafer w ON w.id = sw.wafer_id"):
            per_wafer.setdefault(int(did), []).append((str(lot), str(waf), int(nd or 0)))
        out = []
        named = [(ALL_SEM, ALL_SEM_NAME, True)] + [
            (int(r[0]), str(r[1]), False) for r in self._query("SELECT id, name FROM sem_collection ORDER BY name")]
        for cid, name, builtin in named:
            members = [m[0] for m in self._members(cid)]
            by = self._wafer_by(cid)
            if members and all(n_rows.get(m) is not None for m in members):
                wafers = set()
                n_d = 0
                for m in members:
                    for lot, waf, nd in per_wafer.get(m, []):
                        if by == "dataset":
                            wafers.add(("#%d" % m, lot, waf))
                        else:
                            # an empty lot and wafer is the member's own wafer (load_sem_collection names it)
                            wafers.add((lot, waf) if (lot or waf) or len(members) == 1 else ("#%d" % m, ""))
                        n_d += nd
                counts = (len(wafers), n_d, int(sum(int(n_rows[m]) for m in members)))
            elif not members:
                counts = (0, 0, 0)
            else:
                counts = (None, None, None)
            out.append((cid, name, members, len(members)) + counts + (builtin, by))
        return pd.DataFrame.from_records(out, columns=cols)

    def _check_members(self, dataset_ids: Sequence[int]) -> List[int]:
        ids = []
        for d in dataset_ids:
            d = int(d)
            if d not in ids:
                self._need("sem_dataset", d, "SEM dataset")
                ids.append(d)
        return ids

    def _collection_name(self, con, name: str, own_id: Optional[int]) -> str:
        name = str(name).strip()
        if not name:
            raise WorkspaceError("A SEM collection needs a name.")
        if name.lower() == ALL_SEM_NAME.lower():
            raise WorkspaceError("%s is the built-in collection's name." % ALL_SEM_NAME)
        row = con.execute("SELECT id FROM sem_collection WHERE name = ?", (name,)).fetchone()
        if row is not None and (own_id is None or int(row[0]) != int(own_id)):
            raise WorkspaceError("A SEM collection named %s exists already." % name)
        return name

    @staticmethod
    def _set_members(con, collection_id: int, ids: Sequence[int]) -> None:
        con.execute("DELETE FROM sem_collection_member WHERE collection_id = ?", (int(collection_id),))
        con.executemany("INSERT INTO sem_collection_member(collection_id, dataset_id, position) VALUES (?, ?, ?)",
                        [(int(collection_id), int(d), i) for i, d in enumerate(ids)])

    def create_sem_collection(self, name: str, dataset_ids: Sequence[int], wafer_by: str = "dataset") -> int:
        """`wafer_by` (D-41, D-45): 'dataset' (each csv is a wafer, named after it) or 'ids' (lot + wafer id)."""
        ids = self._check_members(dataset_ids)
        wafer_by = self._check_wafer_by(wafer_by)
        now = _now()
        with self._write() as con:
            name = self._collection_name(con, name, None)
            cur = con.execute("INSERT INTO sem_collection(name, created_at, updated_at, wafer_by) VALUES (?, ?, ?, ?)",
                              (name, now, now, wafer_by))
            cid = int(cur.lastrowid)
            self._set_members(con, cid, ids)
        return cid

    def set_sem_collection(self, collection_id: int, name: Optional[str] = None,
                           dataset_ids: Optional[Sequence[int]] = None, wafer_by: Optional[str] = None) -> None:
        """ALL_SEM takes `wafer_by` only (kept in the workspace's meta table)."""
        w = self._check_wafer_by(wafer_by) if wafer_by is not None else None
        if int(collection_id) == ALL_SEM:
            if name is not None or dataset_ids is not None:
                raise WorkspaceError("The built-in collection %s cannot be changed but for wafer_by." % ALL_SEM_NAME)
            if w is not None:
                with self._write() as con:
                    con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (ALL_SEM_WAFER_BY, w))
            return
        self._need("sem_collection", collection_id, "SEM collection")
        ids = self._check_members(dataset_ids) if dataset_ids is not None else None
        with self._write() as con:
            if name is not None:
                con.execute("UPDATE sem_collection SET name = ? WHERE id = ?",
                            (self._collection_name(con, name, collection_id), int(collection_id)))
            if ids is not None:
                self._set_members(con, collection_id, ids)
            if w is not None:
                con.execute("UPDATE sem_collection SET wafer_by = ? WHERE id = ?", (w, int(collection_id)))
            con.execute("UPDATE sem_collection SET updated_at = ? WHERE id = ?", (_now(), int(collection_id)))

    def delete_sem_collection(self, collection_id: int) -> None:
        if int(collection_id) == ALL_SEM:
            raise WorkspaceError("The built-in collection %s cannot be deleted." % ALL_SEM_NAME)
        self._need("sem_collection", collection_id, "SEM collection")
        with self._write() as con:
            con.execute("DELETE FROM sem_collection WHERE id = ?", (int(collection_id),))

    def load_sem_collection(self, collection_id: int, features: str = "common",
                            cancel=None, progress=None, carearea: Optional[str] = None,
                            dies: Optional[pd.DataFrame] = None,
                            facts: Optional[CollectionFacts] = None,
                            where: Optional[Dict[str, Sequence[str]]] = None) -> SemTable:
        """The members' rows stacked in member order, as one SemTable (contracts 1.8, D-25).

        `df` gains SOURCE (the member's dataset name) and SOURCEID (its id). A wafer is (LOTID, WAFERID):
        a member with an empty lot and wafer takes its dataset name as WAFERID when the collection has more
        than one member; a wafer held by two members keeps both only when their dies do not overlap,
        else the later member's rows of that wafer are left out. Every such case is in `warnings`.
        `carearea` (D-27): keep the rows of that care area only; a member without it gives no row and is
        named. None keeps every care area (`careareas` is then the union over the members).

        `dies` (W3-data-few-dies): a frame with LOTID, WAFERID, XINDEX, YINDEX (the TEM values will do):
        keep only the rows of these dies, member by member before the stack. Everything above, the feature
        list, the care area's features and the members' location groups are decided on the whole members;
        when a member's groups read otherwise on its kept dies, that member is kept whole, and when the
        groups of the stack would differ, every row is kept (one warning says so). None keeps every row.

        `facts` with `dies` (W3-data-facts-grid): this collection's CollectionFacts for this care area and feature
        rule (`collection_facts`; WorkspaceError when they are of another state of it). The caller builds its
        tables with them (`build_model_table(..., facts=)`, which reads the groups, grids and local coordinates
        from them), so only the rows of the dies are kept, always: no member is kept whole and no load reads
        every row. Without `dies`, `facts` is not used.

        `where` (W5-data-meta-filter, D-44; contracts 1.6 "Rows kept by metadata"): {column: values}, the rows
        `rows.filter_rows` keeps, applied member by member where the care area is (after the wafer rules), so a
        `dies=` load stays a few-row load. A condition keeps rows, not positions: the feature list, the care
        area's features (D-31), the wafer rules and, with `facts`, the groups, grids and die pitch are the whole
        collection's; `where` is not in the facts' key. With `dies` and no `facts` the guard reads each member's
        groups on the rows the condition keeps, and falls back to `load_sem_collection(..., where=where)`. A
        column the stack does not have raises DataError naming it; no row left raises WorkspaceError. A member
        whose rows the condition all removes is still in `sources`."""
        return self._load_collection(collection_id, features, cancel, progress, carearea, dies, False,
                                     _facts=facts if dies is not None else None, _where=where)

    # W5-data-single-csv: one csv picked alone is a collection of one (contracts 1.8, D-41, D-45)

    def one_csv_collection(self, dataset_id: int) -> int:
        """The collection id of one SEM csv picked alone: a collection of that one member under ALL_SEM's wafer rule,
        which every collection method takes (load_sem_collection, collection_facts, collection_plan,
        load_sem_member, collection_die_rows, collection_careareas, collection_alignments, tem_for, tem_coverage).
        It is `-dataset_id` (ALL_SEM is 0, a stored collection > 0); it is not listed by sem_collections and cannot be
        changed or deleted."""
        self._need("sem_dataset", dataset_id, "SEM dataset")
        return -int(dataset_id)

    def load_sem_dataset(self, dataset_id: int, features: str = "common", cancel=None, progress=None,
                         carearea: Optional[str] = None, dies: Optional[pd.DataFrame] = None,
                         facts: Optional[CollectionFacts] = None,
                         where: Optional[Dict[str, Sequence[str]]] = None) -> SemTable:
        """One SEM csv as the window shows it: `load_sem_collection(one_csv_collection(dataset_id), ...)`, a collection
        of one member under ALL_SEM's wafer rule (W5-data-single-csv). Under 'dataset' WAFERID is the dataset's name
        (`<name>:<wafer id>` for a csv of several wafers) and the csv's own cell is in WAFERID_CSV, as the same csv
        inside ALL_SEM or any collection by dataset; under 'ids' the file's cells. `df` has SOURCE and SOURCEID, the
        key columns are categorical; `carearea`, `dies`, `facts` (`collection_facts(one_csv_collection(id))`) and
        `where` as on load_sem_collection. `path` is the csv's. A csv that does not load raises as load_sem does.
        `load_sem` and the table cache keep the file's cells. [thread]"""
        cid = self.one_csv_collection(dataset_id)
        table = self.load_sem_collection(cid, features=features, cancel=cancel, progress=progress, carearea=carearea,
                                         dies=dies, facts=facts, where=where)
        table.path = self._sem_row(dataset_id)[0]
        return table

    # W5-data-meta-filter (D-44; contracts 1.6 "Rows kept by metadata"): the values a condition can take, and each
    # csv's columns and roles, without reading rows

    def meta_values(self, column: str, collection_id: Optional[int] = None, dataset_id: Optional[int] = None,
                    carearea: Optional[str] = None, limit: int = 200) -> pd.DataFrame:
        """The values of a metadata column over a collection's rows (ALL_SEM when neither id is given; one csv
        alone with `dataset_id`, as load_sem_dataset reads it), with their row counts: columns `value` (the text
        `rows.filter_rows` compares) and `n_rows`, most rows first (then by value). `carearea`: that care area's
        rows only; None: every care area. The counts are those of `load_sem_collection(..., carearea=).df[column]`
        (the wafer rules' rows left out), read from each member's meta file (`<table key>.meta.pkl` beside its
        member facts, written by every collection load), never from its rows; a member whose file is missing is
        read once to write it. A column with more than `limit` different values is said, not listed: no row,
        `attrs["more"]` its count of values (at least) and `attrs["note"]` the sentence; else `attrs["more"]` is 0
        and `attrs["note"]` ''. The metadata columns are the stack's: the first member's metadata that every member
        has and no member holds as a feature, and WAFERID_CSV under wafer_by 'dataset'; another column raises
        DataError naming them. [thread]"""
        if collection_id is not None and dataset_id is not None:
            raise WorkspaceError("meta_values reads a collection or a dataset, not both.")
        cid = self.one_csv_collection(dataset_id) if dataset_id is not None else \
            (ALL_SEM if collection_id is None else int(collection_id))
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            raise WorkspaceError("limit is a whole number, not %r." % (limit,))
        if limit < 1:
            raise WorkspaceError("limit is at least 1, not %d." % limit)
        ca = normalize_carearea(carearea) if carearea is not None else None
        members = self._members(cid)
        if not members:
            raise WorkspaceError("The SEM collection has no member.")
        one_csv = int(cid) < 0
        metas, failed = [], []
        for did, name in members:
            try:
                metas.append((did, name, self._member_meta(did)))
            except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                if one_csv:
                    raise
                failed.append("%s: %s" % (name, e))
        if not metas:
            raise WorkspaceError("No member of the SEM collection loads: %s" % "; ".join(failed))
        by_dataset = self._wafer_by(cid) == "dataset"
        feats = set()
        for _, _, m in metas:
            feats.update(m.features)
        first = metas[0][2]
        meta = [c for c in first.roles.meta if all(c in m.columns for _, _, m in metas) and c not in feats
                and c != WAFERID_CSV]
        if by_dataset:
            meta.append(WAFERID_CSV)
        col = str(column)
        if col not in meta:
            raise DataError("%s is not a metadata column of the SEM collection (its metadata columns: %s)."
                            % (col, ", ".join(meta) if meta else "none"))
        rename_empty = len(members) > 1 and not by_dataset
        drops = {}
        if rename_empty:
            # wafer_by 'ids': the rows of a wafer held twice are left out as the load leaves them, decided on the
            # members' keys files (one row per die and care area), in the care area asked
            try:
                self._load_collection(cid, "union", None, None, ca, None, True, _drops=drops)
            except WorkspaceError:
                drops = {}
        total, too_many = {}, 0
        for did, name, m in metas:
            per = m.counts.get(col, {})
            gone = drops.get(int(did), set())
            for gi, (g_ca, lot, waf, n) in enumerate(m.groups):
                if ca is not None and g_ca != ca:
                    continue
                k = ("", name) if rename_empty and (lot, waf) == ("", "") else (lot, waf)
                if k in gone:
                    continue
                if col == WAFERID_CSV:
                    v = normalize_wafer_text(waf)
                    total[v] = total.get(v, 0) + int(n)
                    continue
                if gi not in per:
                    continue
                vals, cnts = per[gi]
                if vals is None:
                    too_many = max(too_many, int(cnts))
                    continue
                for v, c in zip(vals, cnts):
                    total[v] = total.get(v, 0) + int(c)
        n_values = max(len(total), too_many)
        if too_many or n_values > limit:
            out = pd.DataFrame({"value": pd.Series([], dtype=object), "n_rows": pd.Series([], dtype=np.int64)})
            out.attrs["more"] = int(n_values)
            out.attrs["note"] = "%s has more than %d different values: it is not offered as a condition." % (
                col, limit if n_values > limit else META_KEEP)
            return out
        items = sorted(total.items(), key=lambda kv: (-kv[1], kv[0]))
        out = pd.DataFrame({"value": pd.Series([k for k, _ in items], dtype=object),
                            "n_rows": pd.Series([v for _, v in items], dtype=np.int64)})
        out.attrs["more"] = 0
        out.attrs["note"] = ""
        return out

    def sem_roles(self, dataset_ids: Sequence[int]) -> Dict[int, Tuple[List[str], Optional[ColumnRoles]]]:
        """E-337: {dataset id: (its csv's header columns in order, its stored roles)} with no row read: the header
        line of each file (`sniff_csv(...).columns`; [] when the file cannot be read now) and the roles the
        workspace keeps (`set_sem_roles`, or the scan's, which a load replaces by what it decides: after a load
        they are `load_sem(id).roles`); None when none are stored. An id that is no SEM dataset raises
        WorkspaceError. [thread]"""
        out = {}
        for did in dataset_ids:
            path, roles = self._sem_row(int(did))
            try:
                cols = list(read_head(path, 0)[0])
            except (OSError, ValueError, UnicodeError):
                cols = []
            out[int(did)] = ([str(c) for c in cols], roles)
        return out

    def _load_collection(self, collection_id: int, features: str, cancel, progress, carearea: Optional[str],
                         dies: Optional[pd.DataFrame], _keys_only: bool, _lean: bool = False,
                         _facts: Optional[CollectionFacts] = None, _where=None,
                         _drops: Optional[Dict[int, set]] = None) -> SemTable:
        """load_sem_collection; `_keys_only` (tem_coverage, every care area, no `dies`): the same rules, with the
        key columns only (KEY_COLUMNS, SRCROW, SOURCE, SOURCEID), no feature column and one row per (die, care
        area) of each member (its first).
        `_lean` (collection_facts, no `dies`): the same rows, features and warnings, each feature column float32
        1.0 where the member has a value and NaN where not, no meta column (`df.attrs["meta"]` names them).
        `_where`: load_sem_collection's `where`. `_drops` (meta_values, with `_keys_only`, which then takes a care
        area): filled with {member id: the (lot, wafer) the wafer rules left out, as the rows spell them}."""
        sets = where_sets(_where)
        if (_keys_only or _lean) and dies is not None:
            raise WorkspaceError("A collection read for its keys or facts takes no dies.")
        if (_keys_only or _lean) and sets:
            raise WorkspaceError("A collection read for its keys or facts takes no where.")
        if _keys_only and carearea is not None and _drops is None:
            raise WorkspaceError("A collection read for its keys takes no care area and no dies.")
        if features not in ("common", "union"):
            raise WorkspaceError("features is 'common' or 'union', not %r." % (features,))
        if carearea is not None:
            carearea = normalize_carearea(carearea)
        if _facts is not None:
            if not isinstance(_facts, CollectionFacts):
                raise WorkspaceError("facts is a CollectionFacts (collection_facts), not %s." % type(_facts).__name__)
            if _facts.key != self._collection_facts_name(collection_id, features, carearea):
                raise WorkspaceError("The facts given are not this collection's for care area %s and features=%r as "
                                     "its csv files stand now: read them again with collection_facts."
                                     % (carearea or "(none)", features))
        if dies is not None:
            dies = self._dies_as_collection(collection_id, dies)    # TEM in the csv's spelling too
        want = _die_codes_by_wafer(dies) if dies is not None else None
        members = self._members(collection_id)
        one_csv = int(collection_id) < 0
        report = ProgressThrottle(progress)
        check_cancel(cancel)
        if not members:
            raise WorkspaceError("The SEM collection has no member.")
        steps = float(len(members) * 2)
        tables, failed = [], []
        for i, (did, name) in enumerate(members):
            check_cancel(cancel)
            report(i / steps, "Reading %s (%d of %d)" % (name, i + 1, len(members)))
            try:
                # only what the feature list needs is kept (from its summary file when the table cache is
                # unchanged, W3-data-member-facts); the rows are read again one member at a time below (warm:
                # from the cache), so the whole members are never held together (W3-data-few-dies for `dies`;
                # W3-data-member-facts for every load: 20 members of 238k rows held 2.0 GB before the stack)
                t = self._member_summary(did)[0]
            except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                if one_csv:
                    raise      # one csv picked alone fails as load_sem fails
                failed.append("%s is left out: %s" % (name, e))
                continue
            tables.append((did, name, t))
        if not tables:
            raise WorkspaceError("No member of the SEM collection loads: %s" % "; ".join(failed))
        warnings = list(failed)
        # the features
        first = list(tables[0][2].features)
        if features == "common":
            have = [set(t.features) for _, _, t in tables]
            feats = [f for f in first if all(f in h for h in have)]
            seen = set(feats)
            for _, _, t in tables:
                for f in t.features:
                    if f not in seen:
                        seen.add(f)
                        if not any(f in t2.features and _filled(t2, f) for _, _, t2 in tables):
                            continue  # no value where it is a feature (a NOTE empty here, text there): nothing lost
                        lack = [n for _, n, t2 in tables if f not in t2.features]
                        warnings.append("Feature %s is left out: %s lack%s it." % (
                            f, ", ".join(lack), "s" if len(lack) == 1 else ""))
        else:
            feats = list(first)
            for _, _, t in tables[1:]:
                feats += [f for f in t.features if f not in feats]
        fset = set(feats)
        meta = [c for c in tables[0][2].roles.meta if all(c in _columns(t) for _, _, t in tables)
                and c in _columns(tables[0][2]) and c not in fset and c != WAFERID_CSV]
        wafer_by = self._wafer_by(collection_id)
        by_dataset = wafer_by == "dataset"
        if by_dataset:
            meta = meta + [WAFERID_CSV]     # D-41, D-45: the csv's own wafer cell
        if sets:
            # W5-data-meta-filter: a condition names columns of the stack (its metadata above all)
            have = set(KEY_COLUMNS) | set(feats) | set(meta) | {SRCROW, SOURCE, SOURCEID}
            lack = [c for c in sets if c not in have]
            if lack:
                raise DataError("where names %s, which the rows of the SEM collection do not have (its metadata "
                                "columns: %s)." % (", ".join(lack), ", ".join(meta) if meta else "none"))
        rename_empty = len(members) > 1 and not by_dataset
        held = {}       # (lot, wafer) -> (member name, set of (x, y))
        parts, sources, nameless, without, files = [], [], [], [], []
        several = []     # wafer_by 'dataset': (member, its wafers) of a csv holding several
        msgs = {}
        n_dropped = 0
        careareas = set()
        source_names = {}
        ca_filled = set()     # with `dies`: the features with a value in the care area, over the whole members
        labels_whole, labels_kept, kept_whole = [], [], []
        # `_lean` (W3-data-collection-plan): what predicting one csv at a time needs of every member that loads
        plan_files, plan_ndrop, plan_names, plan_drop = {}, {}, {}, {}
        for i, (did, name, t) in enumerate(tables):
            check_cancel(cancel)
            dropped, renamed = [], ""
            report((len(members) + i) / steps, "Reading %s%s (%d of %d)" % (
                "the dies with TEM of " if want is not None else "", name, i + 1, len(tables)))
            try:
                if _keys_only:
                    # W3-data-status-time: one row per (die, care area) from the member's keys file (warm: the
                    # whole table is not read; 20 x 238k rows took 1.6 s here); the rules below keep the same rows
                    t, key = self._member_keys(did, cancel=cancel)
                else:
                    t, key = self._load_sem_keyed(did, cancel=cancel)
                    self._keep_member_keys(key, t)
                    self._keep_member_meta(key, t)      # W5-data-meta-filter: meta_values reads it warm
            except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                if one_csv:
                    raise
                warnings.append("%s is left out: %s" % (name, e))
                continue
            if _lean:
                plan_files[int(did)] = t.files[0] if t.files else ("", -1, -1)
                plan_ndrop[int(did)] = int(t.n_dropped_rows)
                for k, v in t.source_names.items():
                    plan_names.setdefault(k, v)
                plan_drop[int(did)] = dropped     # filled by the wafer rules below
            # one copy, the final column order; a feature the member lacks comes as NaN (features="union"),
            # also when the member has that column as text (meta, E-131)
            mine = set(t.features)
            not_feat = [f for f in feats if f not in mine and f in t.df.columns]
            src = t.df.drop(columns=not_feat) if not_feat else t.df
            cols = KEY_COLUMNS + ([WAFERID_CSV] if _keys_only and by_dataset else [] if _keys_only
                                  else feats + meta) + [SRCROW]
            n_csv_wafers = _n_wafers(src) if by_dataset else 0    # over every care area of the member
            if _lean:
                ind = np.full((len(src), len(feats)), np.nan, dtype=np.float32)
                for j, f in enumerate(feats):
                    if f in src.columns:
                        ind[src[f].notna().to_numpy(), j] = 1.0
                # W3-data-facts-grid: RELATIVEID and WAFERRADIUS are not read by the facts (76 MB of the build's
                # peak at 20 csv of 238,000 rows)
                part = pd.concat([src.reindex(columns=[c for c in KEY_COLUMNS if c not in (RELATIVEID, WAFERRADIUS)]),
                                  pd.DataFrame(ind, columns=list(feats), index=src.index),
                                  src.reindex(columns=[SRCROW])], axis=1)
                del ind
                src = None
            elif want is None:
                part = src.reindex(columns=cols)
                src = None
            else:
                # W3-data-member-facts: the rules below read the key columns only; the features are copied for
                # the rows kept (`_POS` carries each row's place in `src`)
                part = src.reindex(columns=KEY_COLUMNS + [SRCROW])
                part[_POS] = np.arange(len(src), dtype=np.int64)
            t.df = None      # the member's own table is not held while the next one is read
            if carearea is not None:
                sel = (part[CAREAREA].astype(str) == str(carearea)).to_numpy()
                if not sel.any():
                    without.append(name)
                    continue
                if not sel.all():
                    part = part.loc[sel].reset_index(drop=True)
            if by_dataset:
                # D-41, D-45: the member is its wafer, named after it (one per (lot, wafer) of a csv holding several)
                part = _wafers_by_dataset(part, name, n_csv_wafers <= 1, lean=_lean)
                renamed = "wafer_by=dataset:%s:%d" % (name, min(n_csv_wafers, 2))
                if n_csv_wafers > 1:
                    several.append((name, n_csv_wafers))
            elif rename_empty:
                empty = ((part[LOTID] == "") & (part[WAFERID] == "")).to_numpy()
                if empty.any():
                    part.loc[empty, WAFERID] = name
                    nameless.append(name)
                    renamed = name
            keep = np.ones(len(part), dtype=bool)
            xs, ys = part[XINDEX].to_numpy(), part[YINDEX].to_numpy()
            # the rule of a wafer held twice (wafer_by 'ids'); by dataset no two members are one wafer
            for (lot, waf), idx in ({} if by_dataset else
                                    part.groupby([LOTID, WAFERID], sort=True, observed=True).indices).items():
                dies = _die_set(xs[idx], ys[idx])
                if (lot, waf) in held:
                    other, odies = held[(lot, waf)]
                    common = dies & odies
                    label = "%s/%s" % (lot, waf)
                    if common:
                        keep[idx] = False
                        dropped.append((str(lot), str(waf)))
                        warnings.append("Wafer %s is in both %s and %s with %d die(s) in common: the rows of %s for "
                                        "that wafer are left out; set the collection's wafers to one per csv if "
                                        "these are different wafers." % (label, other, name, len(common), name))
                    else:
                        warnings.append("Wafer %s is split over %s and %s (no die in common): both are kept."
                                        % (label, other, name))
                        held[(lot, waf)] = ("%s, %s" % (other, name), odies | dies)
                else:
                    held[(lot, waf)] = (name, dies)
            if not keep.all():
                part = part.loc[keep].copy()
            if _keys_only:
                # W3-data-align-facts: tem_coverage reads which dies each wafer holds in each care area, and from
                # which member: one row per (die, care area) of a member (the 20 x 238k set held 1.15 GB here)
                part = part.drop_duplicates([LOTID, WAFERID, XINDEX, YINDEX, CAREAREA])
            if _drops is not None:
                _drops[int(did)] = {(str(a), str(b)) for a, b in dropped}
            if len(part) == 0:
                continue
            # W5-data-meta-filter: the rows a condition keeps, where the care area is (after the wafer rules, which
            # are decided on the whole member: a condition keeps rows, not wafers)
            wkeep = _where_rows(part, src, sets, name, did) if sets else None
            if want is not None and _facts is not None:
                # W3-data-facts-grid: the groups and grids are the collection's facts' (the caller builds with
                # them), so no member is read whole and no check runs: the rows of the dies, nothing else
                if wkeep is not None and not wkeep.all():
                    part = part.loc[wkeep]
                pos = part.pop(_POS).to_numpy()
                sel = _rows_on_dies(part, want) if len(part) else np.zeros(0, dtype=bool)
                part = _with_values(part.loc[sel], src, pos[sel], cols) if sel.any() else None
                src = None
            elif want is not None:
                pos = part.pop(_POS).to_numpy()
                facts = self._whole_facts(key, part, feats, carearea, dropped, renamed,
                                          lambda: _with_values(part, src, pos, cols))
                if carearea is not None:
                    ca_filled.update(facts.filled)      # D-31 on the whole member, also under a condition
                if wkeep is not None and not wkeep.any():
                    part = None                 # the condition keeps no row: no row, but the member counts as read
                else:
                    if wkeep is not None and not wkeep.all():
                        # the guard reads the member's groups on the rows the condition keeps, as a load with that
                        # condition and no `dies` reads them (its own facts file: the condition is in its name)
                        part, pos = part.loc[wkeep].reset_index(drop=True), pos[wkeep]
                        facts = self._whole_facts(key, part, feats, carearea, dropped, renamed,
                                                  lambda: _with_values(part, src, pos, cols), where=where_key(sets))
                    sel = _rows_on_dies(part, want)
                    lab_w, same, _grids = _groups_on_rows(part, feats, sel, facts, _src_mask(src, feats, pos[sel]))
                    labels_whole.append(lab_w)
                    if not same or sel.any():
                        if not same:
                            kept_whole.append(name)   # its groups read otherwise on the kept dies: every row stays
                            part = _with_values(part, src, pos, cols)
                        else:
                            part = _with_values(part.loc[sel], src, pos[sel], cols)
                        labels_kept.append(lab_w)
                    else:
                        part = None                 # no die with TEM: no row, but the member counts as read
                src = None
            elif wkeep is not None:
                if carearea is not None:
                    ca_filled.update(features_in_carearea(part, feats))   # D-31 on the whole member
                if not wkeep.all():
                    part = part.loc[wkeep] if wkeep.any() else None
            if part is not None:
                part[SOURCE] = name
                part[SOURCEID] = np.int64(did)
                parts.append(part)
            sources.append((did, name))
            files.append(t.files[0] if t.files else ("", -1, -1))
            n_dropped += int(t.n_dropped_rows)
            careareas.update(str(c) for c in t.careareas)
            for k, v in t.source_names.items():
                source_names.setdefault(k, v)
            for w in t.warnings:
                msgs.setdefault(w, []).append(name)
        if without:
            warnings.append("%s ha%s no row in care area %s: no row from %s." % (
                ", ".join(without), "s" if len(without) == 1 else "ve", carearea or "(none)",
                "it" if len(without) == 1 else "them"))
        if nameless:
            warnings.append("%s ha%s no lot or wafer: %s rows take the dataset name as WAFERID." % (
                ", ".join(nameless), "s" if len(nameless) == 1 else "ve", "its" if len(nameless) == 1 else "their"))
        for name, k in several:
            warnings.append("%s holds %d wafers (lot and wafer): each is a wafer of its own, named %s:<wafer id>."
                            % (name, k, name))
        for w, names in msgs.items():
            warnings.append("%s: %s" % (", ".join(names), w))
        if want is not None:
            if not parts and sources:
                raise WorkspaceError("No member of the SEM collection has a row on the dies given%s%s." % (
                    " in care area %s" % (carearea or "(none)") if carearea is not None else "",
                    " that meets %s" % _where_text(sets) if sets else ""))
            if _facts is None and \
                    _combine_members(labels_whole, len(feats)) != _combine_members(labels_kept, len(feats)):
                # a member without a die with TEM tells two features apart that the others hold together (or
                # the reverse): the stack of the kept dies would group them otherwise, so every row is read
                whole = self.load_sem_collection(collection_id, features, cancel, progress, carearea, where=_where)
                whole.warnings.append("The dies with TEM alone would group the features otherwise than the "
                                      "whole csv files: every row is read.")
                return whole
            if kept_whole:
                warnings.append("%s: the location groups read otherwise on the dies with TEM alone, so every "
                                "row of %s is kept." % (", ".join(kept_whole), "it" if len(kept_whole) == 1 else "them"))
        report(0.99, "Stacking %d csv" % len(parts))
        union = list(feats)      # the feature list before D-31 (the columns are read with it)
        if parts:
            out = pd.concat(parts, ignore_index=True, sort=False) if len(parts) > 1 else parts[0].reset_index(drop=True)
        elif sets and sources:
            raise WorkspaceError("No row of the SEM collection%s meets %s." % (
                " in care area %s" % (carearea or "(none)") if carearea is not None else "", _where_text(sets)))
        else:
            raise WorkspaceError("No member of the SEM collection has a row left%s." % (
                " in care area %s" % (carearea or "(none)") if carearea is not None else ""))
        if carearea is not None:
            careareas = {str(carearea)}
            # D-31: a feature with no value in this care area belongs to another landing energy (decided on
            # the whole members when `dies` or a condition keeps only some rows)
            if _facts is not None:
                ca_filled = set(_facts.filled)    # the same features: the facts' stack is every row of the members
            kept = feats if _keys_only else features_in_carearea(out, feats) if want is None and not sets else \
                [f for f in feats if f in ca_filled]     # a keys read (meta_values' care area) holds no feature
            if len(kept) < len(feats):
                empty = [f for f in feats if f not in kept]
                out = out.drop(columns=empty)
                warnings.append("%d feature(s) have no value in care area %s and are not offered: %s."
                                % (len(empty), carearea or "(none)", ", ".join(empty[:10])
                                   + (" ..." if len(empty) > 10 else "")))
                feats = kept
        if want is not None:
            # W3-data-align-facts: the stack of the kept dies must read the whole collection's groups and grids
            # (contracts 1.3: the tolerances come from the gaps between the points, and a member without a die
            # with TEM still moves them); exact against the collection's facts, built once and kept
            facts = _facts if _facts is not None else self.collection_facts(collection_id, carearea=carearea,
                                                                            features=features, cancel=cancel)
            # W3-data-collection-plan (decision on E-260): the kept rows carry the whole collection's local frame
            # (its die pitch and shift), so add_local_coords and the grids' origin read the whole collection's
            # numbers on them, also when the kept dies lie on one die row
            out.attrs[LOCAL_FRAME] = (float(facts.pitch.pitch_x), float(facts.pitch.pitch_y),
                                      None if facts.shift[0] is None else float(facts.shift[0]),
                                      None if facts.shift[1] is None else float(facts.shift[1]))
            if _facts is None and not _stack_matches_facts(out, feats, facts):
                whole = self.load_sem_collection(collection_id, features, cancel, progress, carearea, where=_where)
                whole.warnings.append("The dies with TEM alone would read the position grid otherwise than the "
                                      "whole csv files: every row is read.")
                return whole
        for c in (SITE, XINDEX, YINDEX, SOURCEID, SRCROW):
            if c in out.columns and out[c].dtype != np.int64 and not out[c].isna().any():
                out[c] = out[c].astype(np.int64)
        if _lean:
            out.attrs["meta"] = list(meta)
            out.attrs["int_columns"] = [c for c in (SITE, XINDEX, YINDEX, SOURCEID, SRCROW)
                                        if c in out.columns and out[c].dtype == np.int64]
            out.attrs["plan"] = {"union": union, "roles": tables[0][2].roles, "n_members": len(members),
                                 "files": plan_files, "n_dropped": plan_ndrop, "source_names": plan_names,
                                 "drop_wafers": {d: {(str(a), str(b)) for a, b in w} for d, w in plan_drop.items()}}
        for c in ([] if (_keys_only or _lean) else feats):
            if out[c].dtype != np.float64:
                out[c] = out[c].astype(np.float64)
        # the text keys repeat on every row: categorical keeps one copy of each (262 -> 142 MB at 20
        # members of 30,000 rows); the builders read them through astype(str), the groupbys of this package
        # pass observed=True (pandas 2.0 would add unobserved combinations)
        for c in (SOURCE, LOTID, WAFERID, CAREAREA):
            out[c] = out[c].astype("category")
        report(1.0, "Read %d csv: %d rows" % (len(parts), len(out)), force=True)
        return SemTable(path="", df=out, roles=tables[0][2].roles, features=feats,
                        careareas=sort_careareas(careareas) or [""], n_dropped_rows=n_dropped, warnings=warnings,
                        source_names=source_names, sources=sources, files=files)

    def _member_wafers(self, dataset_id: int) -> List[Tuple[str, str]]:
        """The wafers of one SEM dataset from its summary (summarised now when it is not yet)."""
        row = self._one("SELECT summarised_at FROM sem_dataset WHERE id = ?", (int(dataset_id),))
        if row is not None and row[0] is None:
            try:
                self.summarise_sem(dataset_id)
            except DataError:
                return []
        w = self.wafers(dataset_id)
        return [(str(a), str(b)) for a, b in zip(w[LOTID], w[WAFERID])]

    def collection_careareas(self, collection_id: int) -> List[str]:
        """The care areas of a collection: the union over its members (summaries; summarised when needed)."""
        areas = set()
        for did, _name in self._members(collection_id):
            try:
                areas.update(self._dataset_careareas(did))
            except DataError:
                continue  # a member that does not load has no care area to offer
        return sort_careareas(areas)

    def collection_alignments(self, tem_dataset_id: int, collection_id: int, carearea: Optional[str] = None
                              ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]:
        """What `alignments()` returns, for a whole collection and one care area: no defaults (the project's
        alignment is every csv's default), and each member's own alignments as overrides of its wafers,
        under the wafers' own overrides. A wafer two members share takes the earlier member's."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        members = self._members(collection_id)
        ca = self._pick_carearea(carearea, self.collection_careareas(collection_id) if carearea is None else [],
                                 "The collection")
        by_dataset = self._wafer_by(collection_id) == "dataset"
        rename_empty = len(members) > 1
        overrides = {}
        for did, name in members:
            own, by_wafer = self._stored_alignments(tem_dataset_id, did, carearea=ca)
            if not own and not by_wafer:
                continue
            cells = self._member_wafers(did)
            one = len(cells) <= 1
            # W5-data-single-csv: a key stored in either spelling (the csv's cells, or by dataset) is the csv's wafer
            by_wafer = self._overrides_as_cells(by_wafer, name, cells) if by_wafer else by_wafer

            def key(w, name=name, one=one):
                if by_dataset:   # D-41, D-45: the collection's wafer of the csv's (lot, wafer)
                    return (str(w[0]), _dataset_wafer(name, str(w[1]), one))
                return ("", name) if rename_empty and tuple(w) == ("", "") else tuple(w)

            wafers = cells if own else []
            for w in wafers + [w for w in by_wafer if w not in wafers]:
                spec = dict(own)
                spec.update(by_wafer.get(w, {}))
                target = overrides.setdefault(key(w), {})
                for k, s in spec.items():
                    target.setdefault(k, s)
        return {}, overrides

    def _tem_side(self, collection_id: Optional[int], dataset_id: Optional[int]) -> Dict[str, Any]:
        """The SEM side TEM is matched to (tem_for, tem_coverage): `df` one row per (die, care area) with
        DIE_KEYS, CAREAREA, SOURCE (and WAFERID_CSV for a collection by dataset), from the keys files."""
        if collection_id is not None and dataset_id is not None:
            raise WorkspaceError("TEM is matched to a collection or a dataset, not both.")
        if collection_id is not None and int(collection_id) < 0:
            collection_id, dataset_id = None, -int(collection_id)
        if dataset_id is not None:
            # W5-data-single-csv: one csv is a collection of one under ALL_SEM's rule, spelled as load_sem_dataset
            # spells it; the dies of each care area only, from the member's keys file (W3-data-status-time)
            cid = self.one_csv_collection(dataset_id)
            by_dataset = self._wafer_by(cid) == "dataset"
            t = self._load_collection(cid, "common", None, None, None, None, True)
            name = t.sources[0][1] if t.sources else ""
            df = t.df[DIE_KEYS + [CAREAREA, SOURCE] + ([WAFERID_CSV] if by_dataset else [])]
            return {"df": df, "what": "The csv %s" % (name or dataset_id), "side": "the csv",
                    "by_dataset": by_dataset, "one_csv": True}
        cid = ALL_SEM if collection_id is None else collection_id
        by_dataset = self._wafer_by(cid) == "dataset"
        # the same rows under the same rules, without the feature columns (W3-data-member-facts: the 20 x 238k
        # collection of every care area held 3.8 GB here for its keys)
        t = self._load_collection(cid, "common", None, None, None, None, True)
        df = t.df[DIE_KEYS + [CAREAREA, SOURCE] + ([WAFERID_CSV] if by_dataset else [])]
        return {"df": df, "what": "The collection", "side": "the collection", "by_dataset": by_dataset,
                "one_csv": False}

    def _dies_as_collection(self, collection_id: int, dies: pd.DataFrame) -> pd.DataFrame:
        """`dies` (LOTID, WAFERID, XINDEX, YINDEX, optional DATASET) as the collection spells its wafers, for `dies=`
        and collection_die_rows: under wafer_by 'dataset' a die given in the csv's own spelling (a tem_values frame
        as callers passed it before W5) goes to the member's wafer by the matching of tem_for; a die already in the
        collection's spelling stays; a die that matches nothing is left out. Under 'ids': `dies` as given."""
        need = [LOTID, WAFERID, XINDEX, YINDEX]
        if not isinstance(dies, pd.DataFrame) or any(c not in dies.columns for c in need):
            raise WorkspaceError("dies is a frame with the columns %s." % ", ".join(need))
        if self._wafer_by(collection_id) != "dataset" or not len(dies):
            return dies
        names = [n for _, n in self._members(collection_id)]
        nset = set(names)
        waf = dies[WAFERID].astype(str)
        ds = dies[DATASET].astype(str).str.strip() if DATASET in dies.columns else pd.Series("", index=dies.index)
        # already the collection's spelling (a member's name, or name:id): no keys file is read
        mine = waf.isin(nset) | waf.map(lambda w: any(w.startswith(n + ":") for n in names))
        if bool(mine.all()) and not bool((ds != "").any()):
            return dies
        side = self._tem_side(collection_id, None)
        sem = set(zip(side["df"][LOTID].astype(str), side["df"][WAFERID].astype(str)))
        lot = dies[LOTID].astype(str)
        keys = pd.DataFrame({DATASET: ds.to_numpy(), LOTID: lot.to_numpy(), WAFERID: waf.to_numpy()})
        todo = [k for k in keys.drop_duplicates().itertuples(index=False, name=None)
                if k[0] != "" or (k[1], k[2]) not in sem]
        match = _match_tem_wafers(todo, side) if todo else {}
        lot_new = lot.to_numpy(dtype=object).copy()
        waf_new = waf.to_numpy(dtype=object).copy()
        ok = np.ones(len(dies), dtype=bool)
        for k, idx in keys.groupby([DATASET, LOTID, WAFERID], sort=False, observed=True).indices.items():
            hit = match.get(tuple(k))
            if hit is None:
                continue                   # already the collection's spelling
            if hit[0] is None:
                ok[idx] = False
            else:
                lot_new[idx] = hit[0][0]
                waf_new[idx] = hit[0][1]
        out = pd.DataFrame({LOTID: lot_new, WAFERID: waf_new, XINDEX: dies[XINDEX].to_numpy(),
                            YINDEX: dies[YINDEX].to_numpy()})
        return out.loc[ok].reset_index(drop=True)

    def tem_for(self, tem_dataset_id: int, collection_id: Optional[int] = None,
                dataset_id: Optional[int] = None) -> pd.DataFrame:
        """The TEM dataset's long form (LONG_COLUMNS) with LOTID and WAFERID as the SEM side spells them
        (contracts 1.8, D-41, D-42, D-46): a collection (ALL_SEM by default) or one csv (`dataset_id`). A row
        naming a csv (DATASET) goes to that member's wafer (told apart by the row's lot and wafer when it holds
        several); a row naming none goes by lot and wafer (under wafer_by 'dataset' to the one member whose csv
        holds them). A row that matches nothing is left out and listed in `attrs["unmatched"]`: (dataset, lot,
        wafer, x, y, why) per die, as tem_coverage's notes say. Nothing is matched by guess. [thread]"""
        tem = self.tem_values(tem_dataset_id)
        side = self._tem_side(collection_id, dataset_id)
        keys = tem[[DATASET, LOTID, WAFERID]].drop_duplicates()
        match = _match_tem_wafers(list(keys.itertuples(index=False, name=None)), side)
        n = len(tem)
        lot_new = tem[LOTID].to_numpy(dtype=object).copy()
        waf_new = tem[WAFERID].to_numpy(dtype=object).copy()
        ok = np.zeros(n, dtype=bool)
        why = np.full(n, "", dtype=object)
        for k, idx in tem.groupby([DATASET, LOTID, WAFERID], sort=False, observed=True).indices.items():
            key, text, _ = match[tuple(k)]
            if key is None:
                why[idx] = text
            else:
                ok[idx] = True
                lot_new[idx] = key[0]
                waf_new[idx] = key[1]
        out = tem[LONG_COLUMNS].copy()
        # the dtype of tem_values' columns (pandas 3: str, not object)
        out[LOTID] = pd.Series(lot_new, index=out.index, dtype=tem[LOTID].dtype)
        out[WAFERID] = pd.Series(waf_new, index=out.index, dtype=tem[WAFERID].dtype)
        # two TEM wafers given for one csv wafer: a die and structure given twice keeps the first (never a mean of
        # two files' values) and the others are listed
        if ok.any():
            first = out.loc[ok].duplicated(DIE_KEYS + [STRUCTURE], keep="first").to_numpy()
            twice = np.zeros(n, dtype=bool)
            twice[np.flatnonzero(ok)[first]] = True
            why[twice] = "the die is given twice for csv wafer " + np.array(
                [_wafer_text(a, b) for a, b in zip(lot_new[twice], waf_new[twice])], dtype=object)
            ok &= ~twice
        unmatched = []
        if (~ok).any():
            off = pd.DataFrame({DATASET: tem[DATASET].to_numpy()[~ok], LOTID: tem[LOTID].to_numpy()[~ok],
                                WAFERID: tem[WAFERID].to_numpy()[~ok], XINDEX: tem[XINDEX].to_numpy()[~ok],
                                YINDEX: tem[YINDEX].to_numpy()[~ok], "why": why[~ok]}).drop_duplicates()
            unmatched = [(str(a), str(b), str(c), int(x), int(y), str(w)) for a, b, c, x, y, w in
                         off.itertuples(index=False, name=None)]
        res = out.loc[ok].sort_values(DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
        res.attrs["structures"] = list(tem.attrs.get("structures", []))
        res.attrs["warnings"] = []
        res.attrs["unmatched"] = unmatched
        return res

    def assign_tem(self, tem_dataset_id: int, sem_dataset_id: Optional[int], rows: Optional[pd.DataFrame] = None
                   ) -> int:
        """Set DATASET of a stored TEM dataset's rows to the SEM csv dataset's name (D-46): every row, or the rows
        of the dies in `rows` (LOTID, WAFERID, XINDEX, YINDEX) or of the names in `rows[DATASET]`.
        `sem_dataset_id=None` clears it. A value of the same die and structure already under that name is
        replaced. Returns the rows changed."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        if sem_dataset_id is None:
            name = ""
        else:
            row = self._one("SELECT name FROM sem_dataset WHERE id = ?", (int(sem_dataset_id),))
            if row is None:
                raise WorkspaceError("There is no SEM dataset with id %s." % sem_dataset_id)
            name = str(row[0])
        where, params = "tem_dataset_id = ? AND dataset != ?", [int(tem_dataset_id), name]
        sel = None
        if rows is not None:
            if not isinstance(rows, pd.DataFrame):
                raise WorkspaceError("rows is a frame with LOTID, WAFERID, XINDEX, YINDEX, or with DATASET.")
            if all(c in rows.columns for c in DIE_KEYS):
                d = rows[DIE_KEYS].drop_duplicates()
                sel = [("die", (normalize_wafer_text(a), normalize_wafer_text(b), int(x), int(y)))
                       for a, b, x, y in d.itertuples(index=False, name=None)]
            elif DATASET in rows.columns:
                sel = [("dataset", str(s)) for s in sorted(set(dataset_cells(rows[DATASET])))]
            else:
                raise WorkspaceError("rows is a frame with LOTID, WAFERID, XINDEX, YINDEX, or with DATASET.")
        n = 0
        with self._write() as con:
            if sel is None:
                cur = con.execute("UPDATE OR REPLACE tem_value SET dataset = ? WHERE " + where, [name] + params)
                n += max(int(cur.rowcount), 0)
            else:
                for kind, v in sel:
                    if kind == "dataset":
                        cur = con.execute("UPDATE OR REPLACE tem_value SET dataset = ? WHERE " + where +
                                          " AND dataset = ?", [name] + params + [v])
                    else:
                        w = con.execute("SELECT id FROM wafer WHERE lot = ? AND wafer = ?", (v[0], v[1])).fetchone()
                        if w is None:
                            continue
                        cur = con.execute("UPDATE OR REPLACE tem_value SET dataset = ? WHERE " + where +
                                          " AND wafer_id = ? AND xindex = ? AND yindex = ?",
                                          [name] + params + [int(w[0]), v[2], v[3]])
                    n += max(int(cur.rowcount), 0)
            if n:
                con.execute("UPDATE tem_dataset SET updated_at = ? WHERE id = ?", (_now(), int(tem_dataset_id)))
        return n

    def tem_coverage(self, tem_dataset_id: int, collection_id: Optional[int] = None,
                     dataset_id: Optional[int] = None, carearea: Optional[str] = None) -> pd.DataFrame:
        """The die-level alignment (contracts 1.8, D-25): one row per wafer of the TEM dataset and of the SEM
        side (a collection, ALL_SEM by default, or one dataset), with why a TEM die is not matched. A die is
        matched when the csv has rows of it in `carearea` (D-27; None: the only care area, else DataError).
        A TEM wafer with no csv wafer of its exact text takes the numerically equal one when exactly one is
        (D-29), with a note. `attrs["warnings"]` names members without the care area."""
        cols = [LOTID, WAFERID, "SOURCE", "n_tem_dies", "n_matched", "unmatched", "n_sem_dies", "note"]
        if collection_id is not None and dataset_id is not None:
            raise WorkspaceError("tem_coverage takes a collection or a dataset, not both.")
        tem = self.tem_values(tem_dataset_id)
        warnings = []
        sd_ = self._tem_side(collection_id, dataset_id)
        df, what, side = sd_["df"], sd_["what"], sd_["side"]
        areas = sort_careareas(df[CAREAREA].unique().tolist())
        ca = self._pick_carearea(carearea, areas, what)
        if dataset_id is None:
            lacking = sorted(set(df[SOURCE].unique()) - set(df.loc[df[CAREAREA] == ca, SOURCE].unique()))
            if lacking:
                warnings.append("%s ha%s no row in care area %s." % (", ".join(lacking),
                                                                    "s" if len(lacking) == 1 else "ve", ca or "(blank)"))
        all_dies, sem_dies, sem_src = {}, {}, {}
        alld = df[DIE_KEYS + [SOURCE]].drop_duplicates()
        for (lot, waf), g in alld.groupby([LOTID, WAFERID], sort=True, observed=True):
            all_dies[(lot, waf)] = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
            sem_src[(lot, waf)] = ", ".join(sorted(set(g[SOURCE].astype(str))))
            sem_dies[(lot, waf)] = set()
        ind = df.loc[df[CAREAREA] == ca, DIE_KEYS].drop_duplicates()
        for (lot, waf), g in ind.groupby([LOTID, WAFERID], sort=True, observed=True):
            sem_dies[(lot, waf)] = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
        rows = []
        tdies = tem[DIE_KEYS + [DATASET]].drop_duplicates()
        used = set()
        groups = [(k, g) for k, g in tdies.groupby([DATASET, LOTID, WAFERID], sort=True, observed=True)]
        match = _match_tem_wafers([k for k, _ in groups], sd_)
        for (ds, lot, waf), g in groups:
            td = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
            key, prefix, as_sem = match[(ds, lot, waf)]
            if key is None:
                rows.append((lot, waf, "", len(td), 0, sorted(td), 0, prefix))
                continue
            used.add(key)
            sd = sem_dies[key]
            unmatched = sorted(td - sd)
            notes = [prefix] if prefix else []
            if as_sem:      # matched through a csv dataset (D-41, D-42): the row is the csv's wafer
                lot, waf = key
            absent = [d for d in unmatched if d not in all_dies[key]]
            other = [d for d in unmatched if d in all_dies[key]]
            if absent:
                notes.append("wafer found, die%s %s %s not in it" % ("s" if len(absent) > 1 else "", _dies_text(absent),
                                                                    "are" if len(absent) > 1 else "is"))
            if other:
                notes.append("die%s %s %s not measured in %s" % ("s" if len(other) > 1 else "", _dies_text(other),
                                                                "were" if len(other) > 1 else "was", ca or "(blank)"))
            rows.append((lot, waf, sem_src[key], len(td), len(td) - len(unmatched), unmatched, len(sd),
                         "; ".join(notes)))
        for w in sorted(w for w in sem_dies if w not in used):
            rows.append((w[0], w[1], sem_src[w], 0, 0, [], len(sem_dies[w]), "no TEM die on this wafer"))
        if not rows:
            out = pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        else:
            out = pd.DataFrame.from_records(rows, columns=cols)
            for c in ("n_tem_dies", "n_matched", "n_sem_dies"):
                out[c] = out[c].astype(np.int64)
        out.attrs["warnings"] = warnings
        out.attrs["carearea"] = ca
        return out

    def append_tem_values(self, tem_dataset_id: int, values: pd.DataFrame) -> pd.DataFrame:
        """Add another file's long-form rows to a TEM dataset (one TEM csv per wafer). Structure names must
        be the dataset's (a file may hold fewer); a die already present is replaced. Returns the dataset's
        values (`tem_values`) with `attrs["warnings"]` naming the replaced dies."""
        row = self._one("SELECT structures_json FROM tem_dataset WHERE id = ?", (int(tem_dataset_id),))
        if row is None:
            raise WorkspaceError("There is no TEM dataset with id %s." % tem_dataset_id)
        structs = [str(s) for s in _loads_list(row[0])]
        v, all_structs = self._prepare_values(values, structs)
        new = [s for s in all_structs if s not in structs]
        if new:
            raise WorkspaceError("The values have structure%s %s, which the TEM dataset (%s) does not have." % (
                "s" if len(new) > 1 else "", ", ".join(new), ", ".join(structs)))
        warnings = []
        with self._write() as con:
            # D-42: a die of one csv dataset is not a die of another (the same lot, wafer and die of two csv)
            dies = v[DIE_KEYS + [DATASET]].drop_duplicates()
            replaced = []
            for lot, waf, x, y, ds in dies.itertuples(index=False, name=None):
                w = con.execute("SELECT id FROM wafer WHERE lot = ? AND wafer = ?", (lot, waf)).fetchone()
                if w is None:
                    continue
                cur = con.execute("DELETE FROM tem_value WHERE tem_dataset_id = ? AND wafer_id = ? AND xindex = ? "
                                  "AND yindex = ? AND dataset = ?", (int(tem_dataset_id), int(w[0]), int(x), int(y),
                                                                     str(ds)))
                if cur.rowcount and cur.rowcount > 0:
                    replaced.append("%s%s/%s %s" % ("%s: " % ds if ds else "", lot, waf, format_die_label(x, y)))
            self._insert_values(con, int(tem_dataset_id), v)
            con.execute("UPDATE tem_dataset SET updated_at = ? WHERE id = ?", (_now(), int(tem_dataset_id)))
        if replaced:
            warnings.append("%d die%s already in the dataset replaced: %s" % (
                len(replaced), "s were" if len(replaced) > 1 else " was",
                ", ".join(replaced[:20]) + (" ..." if len(replaced) > 20 else "")))
        out = self.tem_values(tem_dataset_id)
        out.attrs["warnings"] = warnings
        return out

    def guess_tem_wafer(self, path: str) -> Tuple[Optional[Tuple[str, str]], str]:
        """(lot, wafer) for a TEM file without lot or wafer columns, from its folders and the words of its
        file name against the wafers of the project's SEM csv, as the image folders do; with the reason."""
        known = [(str(a), str(b)) for a, b in self._query(
            "SELECT DISTINCT w.lot, w.wafer FROM sem_dataset_wafer sw JOIN wafer w ON w.id = sw.wafer_id "
            "ORDER BY w.lot, w.wafer") if a or b]
        if not known:
            return None, "the project knows no wafer yet (summarise the SEM csv first)"
        folder, base = os.path.split(os.path.abspath(str(path)))
        stem = os.path.splitext(base)[0]
        words = [p for p in re.split(r"[\s_.\-]+", stem) if p]
        guess = guess_wafer_from_path("/".join([folder.replace("\\", "/"), stem] + words), known)
        if guess is None:
            return None, "no single known wafer is named in the file's folders or name"
        return guess, "%s/%s is named in the file's path" % guess

    # ------------------------------------------------------------------------ the project's alignments

    def save_project_alignment(self, group_key: str, spec: AlignmentSpec, features: Sequence[str],
                               score: Optional[Dict[str, Any]] = None, source: str = "user",
                               carearea: Optional[str] = None, feature: str = "") -> None:
        """Store (or replace) the alignment of one location group for the whole project, in one care area.
        `feature` (D-32): the feature it was found with, '' for a pooled search."""
        if source not in ("auto", "user"):
            raise WorkspaceError("The source of an alignment is 'auto' or 'user', not %r." % (source,))
        if not str(group_key):
            raise WorkspaceError("A project alignment needs a group key.")
        ca = self._project_carearea(carearea)
        score_json = json.dumps(_clean_json(score)) if score is not None else None
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO project_alignment(carearea, group_key, spec_json, features_json, "
                        "score_json, source, updated_at, feature) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (ca, str(group_key), spec.to_json(), json.dumps([str(f) for f in features]), score_json,
                         source, _now(), str(feature or "")))

    def delete_project_alignment(self, group_key: str, carearea: Optional[str] = None) -> None:
        """Remove the project's alignment of one group in one care area (no error when there is none)."""
        ca = self._project_carearea(carearea)
        with self._write() as con:
            con.execute("DELETE FROM project_alignment WHERE carearea = ? AND group_key = ?", (ca, str(group_key)))

    def project_alignments(self, carearea: Optional[str] = None) -> Dict[str, Tuple[AlignmentSpec, List[str]]]:
        """group key -> (spec, the group's feature names when it was stored), of one care area (D-27)."""
        ca = self._project_carearea(carearea)
        out = {}
        for key, spec, feats in self._query("SELECT group_key, spec_json, features_json FROM project_alignment "
                                            "WHERE carearea = ? ORDER BY group_key", (ca,)):
            try:
                out[key] = (AlignmentSpec.from_json(spec), [str(f) for f in _loads_list(feats)])
            except (ValueError, TypeError):
                continue
        return out

    def project_alignment_rows(self, carearea: Optional[str] = None) -> pd.DataFrame:
        """The project alignments of one care area with features, score and source, plus the rows kept under
        '?' (stored before care areas were kept apart); last column `carearea`."""
        cols = ["group_key", "spec", "features", "score", "source", "updated_at", "carearea", "feature"]
        ca = self._project_carearea(carearea)
        rows = self._query("SELECT group_key, spec_json, features_json, score_json, source, updated_at, carearea, "
                           "feature FROM project_alignment WHERE carearea IN (?, ?) ORDER BY carearea = ?, group_key",
                           (ca, UNKNOWN_CAREAREA, UNKNOWN_CAREAREA))
        out = [(r[0], AlignmentSpec.from_json(r[1]), _loads_list(r[2]), json.loads(r[3]) if r[3] else None,
                r[4], r[5], r[6], r[7] or "") for r in rows]
        if not out:
            return pd.DataFrame({c: pd.Series([], dtype=object) for c in cols})
        return pd.DataFrame.from_records(out, columns=cols)

    # ------------------------------------------------------------------- the main feature (D-32)

    def set_main_feature(self, tem_dataset_id: int, feature: Optional[str], carearea: Optional[str] = None) -> None:
        """The feature that measures what this TEM dataset measures, in one care area (the project's name,
        after the name map); None or '' clears it. `carearea=None` as on the alignment methods: the
        project's only care area, else DataError."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        ca = self._project_carearea(carearea)
        with self._write() as con:
            if feature is None or not str(feature).strip():
                con.execute("DELETE FROM main_feature WHERE tem_dataset_id = ? AND carearea = ?",
                            (int(tem_dataset_id), ca))
            else:
                con.execute("INSERT OR REPLACE INTO main_feature(tem_dataset_id, carearea, feature, set_at) "
                            "VALUES (?, ?, ?, ?)", (int(tem_dataset_id), ca, str(feature).strip(), _now()))

    def main_feature(self, tem_dataset_id: int, carearea: Optional[str] = None) -> Optional[str]:
        """The stored main feature of a TEM dataset in one care area, None when none is set."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        ca = self._project_carearea(carearea)
        row = self._one("SELECT feature FROM main_feature WHERE tem_dataset_id = ? AND carearea = ?",
                        (int(tem_dataset_id), ca))
        return str(row[0]) if row else None

    # ------------------------------------------------------- the series choice of the alignment search (D-43)

    def set_alignment_series(self, tem_dataset_id: int, carearea: Optional[str],
                             only: Optional[Tuple[str, Optional[int]]]) -> None:
        """What every automatic search of this TEM dataset in this care area keeps to (search_alignment's `only`):
        ('row', None) rows only, ('col', None) columns only, ('row', r) / ('col', c) one series; None is Auto.
        `carearea=None` as on the main feature: the project's only care area, else DataError."""
        from .align import check_only
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        only = check_only(only)
        ca = self._project_carearea(carearea)
        with self._write() as con:
            if only is None:
                con.execute("DELETE FROM alignment_series WHERE tem_dataset_id = ? AND carearea = ?",
                            (int(tem_dataset_id), ca))
            else:
                con.execute("INSERT OR REPLACE INTO alignment_series(tem_dataset_id, carearea, axis, idx, set_at) "
                            "VALUES (?, ?, ?, ?, ?)", (int(tem_dataset_id), ca, only[0], only[1], _now()))

    def alignment_series(self, tem_dataset_id: int, carearea: Optional[str] = None
                         ) -> Optional[Tuple[str, Optional[int]]]:
        """The stored series choice (set_alignment_series), None for Auto."""
        self._need("tem_dataset", tem_dataset_id, "TEM dataset")
        ca = self._project_carearea(carearea)
        row = self._one("SELECT axis, idx FROM alignment_series WHERE tem_dataset_id = ? AND carearea = ?",
                        (int(tem_dataset_id), ca))
        if row is None:
            return None
        return str(row[0]), (None if row[1] is None else int(row[1]))

    def main_features(self) -> pd.DataFrame:
        """Every stored main feature: tem_dataset_id, tem_name, carearea, feature, set_at (by name, care area)."""
        cols = ["tem_dataset_id", "tem_name", "carearea", "feature", "set_at"]
        rows = self._query("SELECT m.tem_dataset_id, t.name, m.carearea, m.feature, m.set_at FROM main_feature m "
                           "JOIN tem_dataset t ON t.id = m.tem_dataset_id ORDER BY t.name, m.carearea")
        if not rows:
            return pd.DataFrame({c: pd.Series([], dtype=np.int64 if c == "tem_dataset_id" else object) for c in cols})
        out = pd.DataFrame.from_records([tuple(r) for r in rows], columns=cols)
        out["tem_dataset_id"] = out["tem_dataset_id"].astype(np.int64)
        if len(out):
            order = sort_careareas(out["carearea"].unique().tolist())
            rank = {a: i for i, a in enumerate(order)}
            out = out.assign(_r=out["carearea"].map(rank)).sort_values(["tem_name", "_r"], kind="mergesort")
            out = out.drop(columns="_r").reset_index(drop=True)
        return out

    # ------------------------------------------------------------------- the project's names (D-15)

    def _meta(self, key: str) -> Optional[str]:
        row = self._one("SELECT value FROM meta WHERE key = ?", (key,))
        return row[0] if row else None

    def name_map(self) -> NameMap:
        """The project's name map (an empty map when none was saved)."""
        text = self._meta("name_map")
        try:
            return NameMap.from_json(text) if text else NameMap()
        except DataError:
            return NameMap()

    def save_name_map(self, names: NameMap) -> None:
        """Store the map, register csv files it turns into SEM csv files, and mark for reload (summary
        cleared) the SEM datasets whose feature names it changes. Reads csv headers only."""
        if names is None:
            names = NameMap()
        try:
            names.check()
        except DataError as e:
            raise WorkspaceError(str(e))
        old = self.name_map()
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('name_map', ?)", (names.to_json(),))
        rows = self._query("SELECT f.id, f.path, f.size, f.mtime, f.kind, f.status, f.kind_source, d.id, d.roles_json "
                           "FROM file f LEFT JOIN sem_dataset d ON d.file_id = f.id "
                           "WHERE f.kind IN ('sem_csv', 'tem_csv', 'other_csv') AND f.status = 'ok'")
        known_wafers = [(r[0], r[1]) for r in self._query("SELECT lot, wafer FROM wafer")]
        upserts, reload_ids = [], []
        for fid, path, size, mtime, kind, status, ksrc, ds_id, roles_json in rows:
            if ksrc == "scan" and kind != "sem_csv":
                sn = sniff_csv(path, n_rows=20, names=names)
                if sn.kind == "sem_csv":  # found through the key aliases
                    upserts.append((path, size, mtime, "sem_csv", "ok", None, sn.roles, None,
                                    (fid, size, mtime, kind, status)))
                continue
            if ds_id is None or not roles_json:
                continue
            try:
                feats = ColumnRoles.from_json(roles_json).features
            except (DataError, ValueError, TypeError):
                continue
            try:
                same = rename_features(feats, old) == rename_features(feats, names)
            except DataError:
                same = False
            if not same:
                reload_ids.append(int(ds_id))
        with self._write() as con:
            for item in upserts:
                src = con.execute("SELECT source_id FROM file WHERE id = ?", (item[-1][0],)).fetchone()[0]
                self._upsert_file(con, int(src), item, known_wafers)
            for ds_id in reload_ids:
                con.execute("UPDATE sem_dataset SET features_json = NULL, careareas_json = NULL, n_rows = NULL, "
                            "n_wafers = NULL, n_dies = NULL, n_sites = NULL, summarised_at = NULL WHERE id = ?",
                            (ds_id,))
                con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (ds_id,))

    def image_patterns(self) -> List[ImagePattern]:
        """The project's image patterns, without the defaults."""
        text = self._meta("image_patterns")
        out = []
        for d in _loads_list(text):
            if isinstance(d, dict):
                out.append(ImagePattern.from_dict(d))
        return out

    def save_image_patterns(self, patterns: Sequence[ImagePattern]) -> ScanSummary:
        """Store the patterns and read again the names of every registered image file and of the files kept
        as 'image_unmatched'. No folder is walked; the summary counts files whose reading changed."""
        patterns = list(patterns or [])
        bad = []
        for i, p in enumerate(patterns):
            why = check_image_pattern(p)
            if why:
                bad.append("pattern %d (%s): %s" % (i + 1, getattr(p, "template", p), why))
        if bad:
            raise WorkspaceError("Image pattern%s cannot be used: %s" % ("s" if len(bad) > 1 else "", "; ".join(bad)))
        summary = ScanSummary(source_id=0)
        rows = self._query("SELECT f.id, f.folder, f.name, f.kind, f.status, i.channel, i.site, i.detector "
                           "FROM file f LEFT JOIN image i ON i.file_id = f.id "
                           "WHERE f.kind IN ('image', 'image_unmatched')")
        upd_kind, upd_img, ins_img, del_img, touched = [], [], [], [], []
        channels = self._image_channels()   # D-37: a spelling already registered stays the channel's spelling
        for fid, folder, name, kind, status, ch, site, det in rows:
            img = parse_image_name(name, patterns, folder, channels)
            new_kind = "image" if img is not None else "image_unmatched"
            if status != "missing":
                summary.n_files += 1
                summary.by_kind[new_kind] = summary.by_kind.get(new_kind, 0) + 1
            if img is not None and img.detector == "SE" and both_detector_words(name):
                summary.warnings.append("%s holds both Internal and Topography: read as SE (%s)." % (name, img.channel))
            changed = new_kind != kind or status == "error"
            if new_kind != kind or status == "error":
                upd_kind.append((new_kind, int(fid)))
            if img is None:
                if ch is not None:
                    del_img.append((int(fid),))
                    changed = True
            elif ch is None:
                ins_img.append((int(fid), img.channel, int(img.site), img.detector or ""))
                touched.append((folder, img))
                changed = True
            elif (ch, int(site), det or "") != (img.channel, int(img.site), img.detector or ""):
                upd_img.append((img.channel, int(img.site), img.detector or "", int(fid)))
                touched.append((folder, img))
                changed = True
            elif img.lot and img.wafer:
                touched.append((folder, img))
            if changed:
                summary.n_changed += 1
        known_wafers = [(r[0], r[1]) for r in self._query("SELECT lot, wafer FROM wafer")]
        with self._write() as con:
            con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('image_patterns', ?)",
                        (json.dumps([p.to_dict() for p in patterns]),))
            con.executemany("UPDATE file SET kind = ?, status = 'ok', error = NULL WHERE id = ?", upd_kind)
            con.executemany("DELETE FROM image WHERE file_id = ?", del_img)
            con.executemany("UPDATE image SET channel = ?, site = ?, detector = ? WHERE file_id = ?", upd_img)
            con.executemany("INSERT INTO image(file_id, channel, site, detector) VALUES (?, ?, ?, ?)", ins_img)
            done = set()
            for folder, img in touched:
                key = (folder, img.lot, img.wafer)
                if key in done:
                    continue
                done.add(key)
                self._image_folder(con, folder, img, known_wafers)
            self._fold_image_channels(con)
        return summary

    def set_file_kind(self, file_id: int, kind: str, roles: Optional[ColumnRoles] = None) -> None:
        """The user's word on a csv the scan classed otherwise: 'sem_csv' (with roles, or roles found through
        the name map), 'tem_csv' or 'other_csv'. Later scans keep it."""
        row = self._one("SELECT path, name, kind FROM file WHERE id = ?", (int(file_id),))
        if row is None:
            raise WorkspaceError("There is no file with id %s." % file_id)
        path, name, old_kind = row
        if kind not in USER_KINDS:
            raise WorkspaceError("A file's kind is one of %s, not %r." % (", ".join(USER_KINDS), kind))
        if not str(path).lower().endswith(CSV_EXT):
            raise WorkspaceError("%s is not a csv file." % name)
        source = "user" if roles is not None else "scan"   # D-33: roles given here are the user's
        if kind == "sem_csv":
            sn = sniff_csv(path, n_rows=20, names=self.name_map())
            if roles is None:
                roles = sn.roles
                if roles is None:
                    raise WorkspaceError("%s: say which columns are X, Y, XINDEX and YINDEX (%s)." % (name, sn.reason))
            try:
                _check_roles(roles, sn.columns)
            except SemCsvError as e:
                raise WorkspaceError("%s: %s" % (name, e))
        with self._write() as con:
            con.execute("UPDATE file SET kind = ?, kind_source = 'user', status = CASE WHEN status = 'missing' "
                        "THEN status ELSE 'ok' END, error = NULL WHERE id = ?", (kind, int(file_id)))
            ds = con.execute("SELECT id FROM sem_dataset WHERE file_id = ?", (int(file_id),)).fetchone()
            if kind == "sem_csv":
                if ds is None:
                    base = os.path.splitext(name)[0]
                    nm, k = base, 1
                    while con.execute("SELECT 1 FROM sem_dataset WHERE name = ?", (nm,)).fetchone() is not None:
                        k += 1
                        nm = "%s (%d)" % (base, k)
                    con.execute("INSERT INTO sem_dataset(file_id, name, roles_json, roles_source) VALUES (?, ?, ?, ?)",
                                (int(file_id), nm, roles.to_json(), source))
                else:
                    con.execute("UPDATE sem_dataset SET roles_json = ?, roles_source = ?, features_json = NULL, "
                                "careareas_json = NULL, n_rows = NULL, n_wafers = NULL, n_dies = NULL, n_sites = NULL, "
                                "summarised_at = NULL WHERE id = ?", (roles.to_json(), source, int(ds[0])))
                    con.execute("DELETE FROM sem_dataset_wafer WHERE dataset_id = ?", (int(ds[0]),))
            elif ds is not None:
                con.execute("DELETE FROM sem_dataset WHERE id = ?", (int(ds[0]),))

    # ----------------------------------------------------------------------------------------- images

    def images(self, lot: Optional[str] = None, wafer: Optional[str] = None,
               channel: Optional[str] = None) -> pd.DataFrame:
        cols = ["id", "path", "folder", "name", "channel", "site", LOTID, WAFERID, "detector"]
        sql = ("SELECT i.id, f.path, f.folder, f.name, i.channel, i.site, COALESCE(w.lot, ''), COALESCE(w.wafer, ''), "
               "i.detector FROM image i JOIN file f ON f.id = i.file_id "
               "LEFT JOIN image_folder fo ON fo.folder = f.folder LEFT JOIN wafer w ON w.id = fo.wafer_id "
               "WHERE f.status != 'missing'")
        params = []
        if lot is not None:
            sql += " AND COALESCE(w.lot, '') = ?"
            params.append(str(lot))
        if wafer is not None:
            sql += " AND COALESCE(w.wafer, '') = ?"
            params.append(str(wafer))
        if channel is not None:
            sql += " AND i.channel = ? COLLATE NOCASE"   # D-37: one channel whatever its case
            params.append(str(channel))
        df = self._frame(sql + " ORDER BY f.folder, i.site, i.channel", params, cols)
        if len(df):
            df["site"] = df["site"].astype(np.int64)
        return df

    def image_folders(self) -> pd.DataFrame:
        cols = ["folder", "n_images", LOTID, WAFERID, "wafer_source"]
        return self._frame("SELECT fo.folder, (SELECT COUNT(*) FROM image i JOIN file f ON f.id = i.file_id "
                           "WHERE f.folder = fo.folder AND f.status != 'missing'), COALESCE(w.lot, ''), "
                           "COALESCE(w.wafer, ''), fo.wafer_source FROM image_folder fo "
                           "LEFT JOIN wafer w ON w.id = fo.wafer_id ORDER BY fo.folder", (), cols)

    def set_folder_wafer(self, folder: str, lot: str, wafer: str) -> None:
        with self._write() as con:
            row = con.execute("SELECT 1 FROM image_folder WHERE folder = ?", (folder,)).fetchone()
            if row is None:
                raise WorkspaceError("There is no image folder %s in the workspace." % folder)
            wid = self._wafer_id(con, lot, wafer)
            con.execute("UPDATE image_folder SET wafer_id = ?, wafer_source = 'user' WHERE folder = ?", (wid, folder))
