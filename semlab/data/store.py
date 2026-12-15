"""The workspace: a folder with the sqlite registry and the caches (contracts 1.8, architecture.md section 3).

One connection per thread (threading.local), WAL, busy timeout 5000 ms. Every write is one transaction
opened with BEGIN IMMEDIATE, so two writers wait for each other instead of failing on a lock upgrade."""
import datetime
import json
import math
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .align import AlignmentSpec
from .cache import load_sem_cached
from .errors import DataError, ProgressThrottle, WorkspaceError, check_cancel
from .features import (_combine_members, _member_labels, add_local_coords, features_in_carearea, location_groups,
                       position_grid)
from .images import (IMAGE_EXTENSIONS, ImagePattern, _builtin_channel, _ChannelSpelling, both_detector_words,
                     check_image_pattern, guess_wafer_from_path, parse_image_name)
from .schema import (CAREAREA, COL, DIE_KEYS, KEY_COLUMNS, LOTID, ORD, ROW, SITE, WAFERXREL, WAFERYREL, SOURCE, SOURCEID, SRCROW, STRUCTURE, TEM,
                     WAFERID, XINDEX, YINDEX, ColumnRoles, NameMap, map_text, natural_key, normalize_carearea,
                     normalize_number_text, normalize_wafer_text, sort_careareas, to_float)
from .tem import format_die_label
from .semcsv import SemTable, _check_roles, rename_features, sniff_csv
from .errors import SemCsvError

SCHEMA_VERSION = "5"  # 2 (W2f): file kind 'image_unmatched' and kind_source; image channel free, detector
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
CREATE TABLE IF NOT EXISTS tem_value (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  wafer_id INTEGER NOT NULL REFERENCES wafer(id), xindex INTEGER NOT NULL, yindex INTEGER NOT NULL,
  structure TEXT NOT NULL, value REAL NOT NULL,
  PRIMARY KEY (tem_dataset_id, wafer_id, xindex, yindex, structure));
""" + ALIGNMENT_TABLE + """;
""" + PROJECT_ALIGNMENT_TABLE + """;
""" + IMAGE_TABLE + """;
CREATE TABLE IF NOT EXISTS image_folder (
  folder TEXT PRIMARY KEY, wafer_id INTEGER REFERENCES wafer(id),
  wafer_source TEXT NOT NULL DEFAULT 'none' CHECK (wafer_source IN ('none','path','user')));
CREATE TABLE IF NOT EXISTS sem_collection (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sem_collection_member (
  collection_id INTEGER NOT NULL REFERENCES sem_collection(id) ON DELETE CASCADE,
  dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  position INTEGER NOT NULL, PRIMARY KEY (collection_id, dataset_id));
""" + MAIN_FEATURE_TABLE + """;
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

class _MemberFacts(object):
    """What the feature list of a collection needs from a member, without its rows."""

    def __init__(self, t: SemTable):
        self.features = list(t.features)
        self.filled = {f for f in t.features if f in t.df.columns and bool(t.df[f].notna().any())}
        self.columns = set(t.df.columns)
        self.roles = t.roles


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


def _groups_on_rows(part: pd.DataFrame, feats: Sequence[str], sel: np.ndarray):
    """(the member's group labels over all its rows (D-35 `_member_labels`), whether the rows `sel` read the
    same groups, the whole member's grids). The same groups: the same features in each group and none lost;
    for each group the same median count of rows per die and per site (its kind and layout, D-31); and the
    same grid cell for cell (contracts 1.3: the tolerances come from the gaps between the points, and fewer
    dies can read other gaps). The grids: {feature indexes: ((n_rows, n_cols), (ROW, COL) per row of `part`,
    -2 off the group)} for the groups with more than one point per die."""
    mask = part[list(feats)].notna().to_numpy() if len(feats) else np.zeros((len(part), 0), dtype=bool)
    lab = _member_labels(mask)
    partial = bool(sel.any()) and not bool(sel.all())
    same = not partial or _canon(_member_labels(mask[sel])) == _canon(lab)
    die = part.groupby(DIE_KEYS, sort=False, observed=True).ngroup().to_numpy(dtype=np.int64)
    if SITE in part.columns:
        site = pd.factorize(pd.to_numeric(part[SITE], errors="coerce").fillna(-1).to_numpy())[0].astype(np.int64)
    else:
        site = np.zeros(len(part), dtype=np.int64)
    n_site = int(site.max()) + 1 if len(site) else 1
    members = {}
    for j, g in enumerate(lab):
        if g is not None:
            members.setdefault(g, []).append(j)
    local, grids = None, {}
    for idx in members.values():
        m = mask[:, idx].any(axis=1)
        if same and partial:
            for codes in (die, die * n_site + site):
                if _median_count(codes[m]) != _median_count(codes[m & sel]):
                    same = False
        if _median_count(die[m]) == 1.0:
            continue   # one point per die: no grid to read
        if local is None:
            local = add_local_coords(part[[WAFERXREL, WAFERYREL] + DIE_KEYS])[0]
        pts = local.loc[m]
        gw, grid_w = position_grid(pts)
        rc = np.full((len(part), 2), -2, dtype=np.int64)
        rc[m] = gw[[ROW, COL]].to_numpy(dtype=np.int64)
        grids[tuple(idx)] = ((grid_w.n_rows, grid_w.n_cols), rc)
        if same and partial and (sel & m).any():
            gk, grid_k = position_grid(pts.loc[sel[m]])
            if (grid_w.n_rows, grid_w.n_cols) != (grid_k.n_rows, grid_k.n_cols) or \
                    not _one_to_one(rc[sel & m], gk[[ROW, COL]].to_numpy(dtype=np.int64)):
                same = False
    return lab, same, grids


def _stack_grids_hold(out: pd.DataFrame, feats: Sequence[str], member_grids) -> bool:
    """True when the stack of the kept rows reads, for every group with a grid, the grid of each member read
    on its whole rows: the same size and the same cells (what the builders' position_grid will read).
    member_grids: (first row in `out`, its rows, [(feature names, (n_rows, n_cols), (ROW, COL) per row)])."""
    if not len(out):
        return True
    local = add_local_coords(out)[0]
    for g in location_groups(local, feats):
        pm = local[list(g.features)].notna().any(axis=1).to_numpy()
        if not pm.any():
            continue
        gs, grid_s = position_grid(local.loc[pm])
        rc = np.full((len(out), 2), -2, dtype=np.int64)
        rc[pm] = gs[[ROW, COL]].to_numpy(dtype=np.int64)
        gset = set(g.features)
        largest = (0, 0)
        for start, n, grids in member_grids:
            mine = [x for x in grids if set(x[0]) & gset]
            if not mine:
                continue
            if len(mine) > 1 or not set(mine[0][0]) <= gset:
                return False
            _names, size, mrc = mine[0]
            largest = (max(largest[0], size[0]), max(largest[1], size[1]))
            srows = rc[start:start + n]
            on_m, on_s = mrc[:, 0] != -2, srows[:, 0] != -2
            if not np.array_equal(on_m, on_s) or not _one_to_one(mrc[on_m], srows[on_s]):
                return False
        # the numbers: as many rows and columns as the largest member grid (a member with fewer rows, such as
        # LOT03_fewer_rows, keeps the stack's extent)
        if largest != (0, 0) and largest != (grid_s.n_rows, grid_s.n_cols):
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

    def load_sem(self, dataset_id: int, cancel=None, progress=None) -> SemTable:
        """The csv of a SEM dataset. Roles the user set are kept as they are; roles the scan proposed are
        decided again by the load over the whole file (D-33) and the stored roles follow the load."""
        path, roles = self._sem_row(dataset_id)
        hand = self._roles_hand_set(dataset_id, path, roles)
        table = load_sem_cached(path, self.tables_dir, roles=roles if hand else None, cancel=cancel,
                                progress=progress, names=self.name_map())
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
        return table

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
            "(SELECT COUNT(*) FROM (SELECT DISTINCT wafer_id, xindex, yindex FROM tem_value v "
            "  WHERE v.tem_dataset_id = t.id)), "
            "(SELECT COUNT(DISTINCT wafer_id) FROM tem_value v WHERE v.tem_dataset_id = t.id), t.updated_at "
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
        v = v.groupby([LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE], as_index=False, sort=False,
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
                        v[STRUCTURE].tolist(), v[TEM].astype(float).tolist()))
        con.executemany("INSERT INTO tem_value(tem_dataset_id, wafer_id, xindex, yindex, structure, value) "
                        "VALUES (?, ?, ?, ?, ?, ?)", rows)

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
        rows = self._query("SELECT w.lot, w.wafer, v.xindex, v.yindex, v.structure, v.value FROM tem_value v "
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
        })
        out = out.sort_values(DIE_KEYS + [ORD], kind="mergesort").reset_index(drop=True)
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
        """(this pair's own alignments by group key, overrides by wafer), of one care area (D-27)."""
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
        is not missing, by name."""
        if int(collection_id) == ALL_SEM:
            rows = self._query("SELECT d.id, d.name FROM sem_dataset d JOIN file f ON f.id = d.file_id "
                               "WHERE f.status != 'missing' ORDER BY d.name, d.id")
        else:
            self._need("sem_collection", collection_id, "SEM collection")
            rows = self._query("SELECT d.id, d.name FROM sem_collection_member m JOIN sem_dataset d "
                               "ON d.id = m.dataset_id WHERE m.collection_id = ? ORDER BY m.position, d.id",
                               (int(collection_id),))
        return [(int(r[0]), str(r[1])) for r in rows]

    def sem_collections(self) -> pd.DataFrame:
        """id, name, members, n_members, n_wafers, n_dies, n_rows, builtin; ALL_SEM first, then by name.
        The counts come from the members' summaries; None while a member is not summarised."""
        cols = ["id", "name", "members", "n_members", "n_wafers", "n_dies", "n_rows", "builtin"]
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
            if members and all(n_rows.get(m) is not None for m in members):
                wafers = set()
                n_d = 0
                for m in members:
                    for lot, waf, nd in per_wafer.get(m, []):
                        # an empty lot and wafer is the member's own wafer (load_sem_collection names it)
                        wafers.add((lot, waf) if (lot or waf) or len(members) == 1 else ("#%d" % m, ""))
                        n_d += nd
                counts = (len(wafers), n_d, int(sum(int(n_rows[m]) for m in members)))
            elif not members:
                counts = (0, 0, 0)
            else:
                counts = (None, None, None)
            out.append((cid, name, members, len(members)) + counts + (builtin,))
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

    def create_sem_collection(self, name: str, dataset_ids: Sequence[int]) -> int:
        ids = self._check_members(dataset_ids)
        now = _now()
        with self._write() as con:
            name = self._collection_name(con, name, None)
            cur = con.execute("INSERT INTO sem_collection(name, created_at, updated_at) VALUES (?, ?, ?)",
                              (name, now, now))
            cid = int(cur.lastrowid)
            self._set_members(con, cid, ids)
        return cid

    def set_sem_collection(self, collection_id: int, name: Optional[str] = None,
                           dataset_ids: Optional[Sequence[int]] = None) -> None:
        if int(collection_id) == ALL_SEM:
            raise WorkspaceError("The built-in collection %s cannot be changed." % ALL_SEM_NAME)
        self._need("sem_collection", collection_id, "SEM collection")
        ids = self._check_members(dataset_ids) if dataset_ids is not None else None
        with self._write() as con:
            if name is not None:
                con.execute("UPDATE sem_collection SET name = ? WHERE id = ?",
                            (self._collection_name(con, name, collection_id), int(collection_id)))
            if ids is not None:
                self._set_members(con, collection_id, ids)
            con.execute("UPDATE sem_collection SET updated_at = ? WHERE id = ?", (_now(), int(collection_id)))

    def delete_sem_collection(self, collection_id: int) -> None:
        if int(collection_id) == ALL_SEM:
            raise WorkspaceError("The built-in collection %s cannot be deleted." % ALL_SEM_NAME)
        self._need("sem_collection", collection_id, "SEM collection")
        with self._write() as con:
            con.execute("DELETE FROM sem_collection WHERE id = ?", (int(collection_id),))

    def load_sem_collection(self, collection_id: int, features: str = "common",
                            cancel=None, progress=None, carearea: Optional[str] = None,
                            dies: Optional[pd.DataFrame] = None) -> SemTable:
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
        groups of the stack would differ, every row is kept (one warning says so). None keeps every row."""
        if features not in ("common", "union"):
            raise WorkspaceError("features is 'common' or 'union', not %r." % (features,))
        if carearea is not None:
            carearea = normalize_carearea(carearea)
        want = _die_codes_by_wafer(dies) if dies is not None else None
        members = self._members(collection_id)
        report = ProgressThrottle(progress)
        check_cancel(cancel)
        if not members:
            raise WorkspaceError("The SEM collection has no member.")
        steps = float(len(members) * (2 if want is not None else 1))
        tables, failed = [], []
        for i, (did, name) in enumerate(members):
            check_cancel(cancel)
            report(i / steps, "Reading %s (%d of %d)" % (name, i + 1, len(members)))
            try:
                t = self.load_sem(did, cancel=cancel)
            except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                failed.append("%s is left out: %s" % (name, e))
                continue
            # with `dies`, only what the feature list needs is kept; the rows are read again one member at a
            # time below (warm: from the cache), so the whole members are never held together
            tables.append((did, name, t if want is None else _MemberFacts(t)))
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
                and c in _columns(tables[0][2]) and c not in fset]
        rename_empty = len(members) > 1
        held = {}       # (lot, wafer) -> (member name, set of (x, y))
        parts, sources, nameless, without, files = [], [], [], [], []
        msgs = {}
        n_dropped = 0
        careareas = set()
        source_names = {}
        ca_filled = set()     # with `dies`: the features with a value in the care area, over the whole members
        labels_whole, labels_kept, kept_whole, member_grids = [], [], [], []
        n_stacked = 0
        for i, (did, name, t) in enumerate(tables):
            check_cancel(cancel)
            if want is not None:
                report((len(members) + i) / steps, "Reading the dies with TEM of %s (%d of %d)"
                       % (name, i + 1, len(tables)))
                try:
                    t = self.load_sem(did, cancel=cancel)
                except (DataError, OSError, ValueError, KeyError, pd.errors.ParserError) as e:
                    warnings.append("%s is left out: %s" % (name, e))
                    continue
            # one copy, the final column order; a feature the member lacks comes as NaN (features="union"),
            # also when the member has that column as text (meta, E-131)
            mine = set(t.features)
            not_feat = [f for f in feats if f not in mine and f in t.df.columns]
            src = t.df.drop(columns=not_feat) if not_feat else t.df
            part = src.reindex(columns=KEY_COLUMNS + feats + meta + [SRCROW])
            if carearea is not None:
                sel = (part[CAREAREA].astype(str) == str(carearea)).to_numpy()
                if not sel.any():
                    without.append(name)
                    continue
                if not sel.all():
                    part = part.loc[sel].reset_index(drop=True)
            if rename_empty:
                empty = ((part[LOTID] == "") & (part[WAFERID] == "")).to_numpy()
                if empty.any():
                    part.loc[empty, WAFERID] = name
                    nameless.append(name)
            keep = np.ones(len(part), dtype=bool)
            for (lot, waf), idx in part.groupby([LOTID, WAFERID], sort=True, observed=True).indices.items():
                dies = set(zip(part[XINDEX].to_numpy()[idx].tolist(), part[YINDEX].to_numpy()[idx].tolist()))
                if (lot, waf) in held:
                    other, odies = held[(lot, waf)]
                    common = dies & odies
                    label = "%s/%s" % (lot, waf)
                    if common:
                        keep[idx] = False
                        warnings.append("Wafer %s is in both %s and %s with %d die(s) in common: the rows of %s for "
                                        "that wafer are left out." % (label, other, name, len(common), name))
                    else:
                        warnings.append("Wafer %s is split over %s and %s (no die in common): both are kept."
                                        % (label, other, name))
                        held[(lot, waf)] = ("%s, %s" % (other, name), odies | dies)
                else:
                    held[(lot, waf)] = (name, dies)
            if not keep.all():
                part = part.loc[keep].copy()
            if len(part) == 0:
                continue
            if want is not None:
                if carearea is not None:
                    ca_filled.update(f for f in feats if part[f].notna().any())
                sel = _rows_on_dies(part, want)
                lab_w, same, grids = _groups_on_rows(part, feats, sel)
                labels_whole.append(lab_w)
                if not same or sel.any():
                    rows = sel if same else np.ones(len(part), dtype=bool)
                    if not same:
                        kept_whole.append(name)   # its groups read otherwise on the kept dies: every row stays
                    else:
                        part = part.loc[sel].reset_index(drop=True)
                    labels_kept.append(lab_w)
                    member_grids.append((n_stacked, len(part), [([feats[j] for j in idx], size, rc[rows])
                                                                for idx, (size, rc) in grids.items()]))
                    n_stacked += len(part)
                else:
                    part = None                 # no die with TEM: no row, but the member counts as read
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
        for w, names in msgs.items():
            warnings.append("%s: %s" % (", ".join(names), w))
        if want is not None:
            if not parts and sources:
                raise WorkspaceError("No member of the SEM collection has a row on the dies given%s." % (
                    " in care area %s" % (carearea or "(none)") if carearea is not None else ""))
            if _combine_members(labels_whole, len(feats)) != _combine_members(labels_kept, len(feats)):
                # a member without a die with TEM tells two features apart that the others hold together (or
                # the reverse): the stack of the kept dies would group them otherwise, so every row is read
                whole = self.load_sem_collection(collection_id, features, cancel, progress, carearea)
                whole.warnings.append("The dies with TEM alone would group the features otherwise than the "
                                      "whole csv files: every row is read.")
                return whole
            if kept_whole:
                warnings.append("%s: the location groups read otherwise on the dies with TEM alone, so every "
                                "row of %s is kept." % (", ".join(kept_whole), "it" if len(kept_whole) == 1 else "them"))
        report(0.99, "Stacking %d csv" % len(parts))
        if parts:
            out = pd.concat(parts, ignore_index=True, sort=False) if len(parts) > 1 else parts[0].reset_index(drop=True)
        else:
            raise WorkspaceError("No member of the SEM collection has a row left%s." % (
                " in care area %s" % (carearea or "(none)") if carearea is not None else ""))
        if carearea is not None:
            careareas = {str(carearea)}
            # D-31: a feature with no value in this care area belongs to another landing energy (decided on
            # the whole members when `dies` keeps only some rows)
            kept = features_in_carearea(out, feats) if want is None else [f for f in feats if f in ca_filled]
            if len(kept) < len(feats):
                empty = [f for f in feats if f not in kept]
                out = out.drop(columns=empty)
                warnings.append("%d feature(s) have no value in care area %s and are not offered: %s."
                                % (len(empty), carearea or "(none)", ", ".join(empty[:10])
                                   + (" ..." if len(empty) > 10 else "")))
                feats = kept
        if want is not None and not _stack_grids_hold(out, feats, member_grids):
            # the kept dies of several csv files read a position grid of their own (contracts 1.3: the
            # tolerances come from the gaps between the points): every row is read
            whole = self.load_sem_collection(collection_id, features, cancel, progress, carearea)
            whole.warnings.append("The dies with TEM alone would read the position grid otherwise than the whole "
                                  "csv files: every row is read.")
            return whole
        for c in (SITE, XINDEX, YINDEX, SOURCEID, SRCROW):
            if c in out.columns and out[c].dtype != np.int64 and not out[c].isna().any():
                out[c] = out[c].astype(np.int64)
        for c in feats:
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
        rename_empty = len(members) > 1
        overrides = {}
        for did, name in members:
            own, by_wafer = self.alignments(tem_dataset_id, did, carearea=ca)
            if not own and not by_wafer:
                continue

            def key(w, name=name):
                return ("", name) if rename_empty and tuple(w) == ("", "") else tuple(w)

            wafers = self._member_wafers(did) if own else []
            for w in wafers + [w for w in by_wafer if w not in wafers]:
                spec = dict(own)
                spec.update(by_wafer.get(w, {}))
                target = overrides.setdefault(key(w), {})
                for k, s in spec.items():
                    target.setdefault(k, s)
        return {}, overrides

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
        if dataset_id is not None:
            t = self.load_sem(dataset_id)
            what = "The csv %s" % (t.sources[0][1] if t.sources else dataset_id)
            df = t.df[DIE_KEYS + [CAREAREA]].copy()
            df[SOURCE] = t.sources[0][1] if t.sources else ""
            side = "the csv"
        else:
            cid = ALL_SEM if collection_id is None else collection_id
            t = self.load_sem_collection(cid, features="common")
            what = "The collection"
            df = t.df[DIE_KEYS + [CAREAREA, SOURCE]]
            side = "the collection"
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
        n_sem_wafers = len(sem_dies)
        rows = []
        tdies = tem[DIE_KEYS].drop_duplicates()
        used = set()
        for (lot, waf), g in tdies.groupby([LOTID, WAFERID], sort=True, observed=True):
            td = set(zip(g[XINDEX].astype(int).tolist(), g[YINDEX].astype(int).tolist()))
            key = (lot, waf)
            prefix = ""
            if key not in sem_dies and (lot or waf):
                same = [w for w in sem_dies if _same_number(w[0], lot) and _same_number(w[1], waf)]
                if len(same) == 1:
                    key = same[0]
                    prefix = "TEM wafer %s taken as csv wafer %s" % (_wafer_text(lot, waf), _wafer_text(*key))
                elif len(same) > 1:
                    rows.append((lot, waf, "", len(td), 0, sorted(td), 0,
                                 "no csv has this wafer; %s could each be meant, none is taken"
                                 % ", ".join(_wafer_text(*w) for w in sorted(same))))
                    continue
            if key not in sem_dies:
                unmatched = sorted(td)
                if not lot and not waf:
                    note = "TEM has no lot or wafer and %s has %d wafer%s" % (side, n_sem_wafers,
                                                                             "" if n_sem_wafers == 1 else "s")
                else:
                    note = "no csv has this wafer"
                    same = sorted(w for w in sem_dies if w[1] == waf and w != (lot, waf))
                    if not lot and len(same) == 1:
                        note += " (TEM has no lot; %s/%s has this wafer name)" % same[0]
                rows.append((lot, waf, "", len(td), 0, unmatched, 0, note))
                continue
            used.add(key)
            sd = sem_dies[key]
            unmatched = sorted(td - sd)
            notes = [prefix] if prefix else []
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
            dies = v[DIE_KEYS].drop_duplicates()
            replaced = []
            for lot, waf, x, y in dies.itertuples(index=False, name=None):
                w = con.execute("SELECT id FROM wafer WHERE lot = ? AND wafer = ?", (lot, waf)).fetchone()
                if w is None:
                    continue
                cur = con.execute("DELETE FROM tem_value WHERE tem_dataset_id = ? AND wafer_id = ? AND xindex = ? "
                                  "AND yindex = ?", (int(tem_dataset_id), int(w[0]), int(x), int(y)))
                if cur.rowcount and cur.rowcount > 0:
                    replaced.append("%s/%s %s" % (lot, waf, format_die_label(x, y)))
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
