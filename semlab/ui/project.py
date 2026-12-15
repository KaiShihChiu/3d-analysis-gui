"""The project behind the window: the open Workspace and ExperimentStore, the context bar's choices,
the prepared SEM tables (an LRU of 3) and the per-feature position grids.

Everything here that touches the workspace, pandas or numpy is a job function (it runs on a worker
thread and imports what it needs inside). The Tk thread only submits and receives.

A *prepared* table is what every tab works on: the SEM data at hand (one csv, or a collection of csv
stacked by `Workspace.load_sem_collection`, D-25) loaded through the cache, filtered to the context's
one care area (D-27: there is no "All"), local coordinates added, location groups found. A feature's
grid is `position_grid` over the feature's points **of every die of the table** (contracts 1.5, inbox
E-12): the row and column numbers of an AlignmentSpec refer to it, so the Features tab, the Alignment
search and its diagram all use this one grid.

The context's SEM value is a dataset id (> 0) for one csv and `collection_key(cid)` (< 0) for a
collection; `ALL_SEM_KEY` is the built-in "All SEM csv".
"""
import collections
import threading
from typing import Any, Dict, List, Optional, Tuple

from semlab.ui.state import SEPARATOR

LRU_SIZE = 3
ALL_WAFERS_LABEL = "All wafers"
NO_TEM_LABEL = "(none)"
BLANK_CAREAREA_LABEL = "(blank)"
SEPARATOR_LABEL = "──── single csv ────"


def collection_key(collection_id: int) -> int:
    """The context value of a SEM collection (negative, so it never meets a dataset id)."""
    return -(int(collection_id) + 1)


ALL_SEM_KEY = collection_key(0)     # semlab.data.ALL_SEM is 0


def is_collection(sem_key: Any) -> bool:
    try:
        return sem_key is not None and int(sem_key) < 0
    except (TypeError, ValueError):
        return False


def collection_id(sem_key: Any) -> Optional[int]:
    """The collection id of a context value, None for a single csv."""
    return -int(sem_key) - 1 if is_collection(sem_key) else None


def is_number(text: Any) -> bool:
    try:
        float(str(text))
    except (TypeError, ValueError):
        return False
    return str(text).strip() != ""


def carearea_text(ca: Any) -> str:
    """A care area in a sentence or status line (D-29): "Care area 500", "Care area LE500",
    "Care area (blank)"."""
    if ca is None:
        return "No care area"
    return "Care area %s" % (ca if str(ca) != "" else BLANK_CAREAREA_LABEL)


def carearea_name(ca: Any) -> str:
    """A care area in a proposed name or file name (D-29): `CA500` for a number, else the text."""
    if ca is None or str(ca) == "":
        return ""
    s = str(ca)
    return "CA" + s if is_number(s) else s


def carearea_label(ca: Any) -> str:
    """A care area in the context bar's box: the value itself, "(blank)" when empty."""
    return BLANK_CAREAREA_LABEL if ca is None or str(ca) == "" else str(ca)


def is_site_average(group: Any, prep: Any) -> bool:
    """A group with one point per site (the csv's site-level average, D-31): drawn at its position."""
    n = getattr(prep, "n_site_rows", 0)
    # only where a site holds several rows (its positions) is a group with one row per site an average
    if not n or getattr(prep, "rows_per_site", 1.0) < 1.5:
        return False
    return int(getattr(group, "n_rows", 0)) <= 1.05 * n


def group_words(group: Any, prep: Any, labels: Optional[Dict[str, str]] = None) -> str:
    """A location group as the user reads it (D-31 words; the owner asked what G1 and G2 mean):
    "G1 TEM positions" (aligned), "G2 other positions", "G3 site average"; never that a feature
    cannot be used. `labels` {group key: label} comes from `semlab.data.label_groups` (`group_labels`);
    without it only the site average is known."""
    if group is None:
        return "-"
    if labels and group.key in labels:
        return "%s %s" % (group.name, labels[group.key])
    if getattr(group, "layout", None) == "site" or is_site_average(group, prep):
        return "%s site average" % group.name
    return "%s positions" % group.name


def group_labels(ws: Any, prep: Any, tem_id: Optional[int]) -> Dict[str, str]:
    """{group key: "TEM positions" | "site average" | "other positions"} of the prepared table for a TEM
    dataset (`semlab.data.label_groups` on copies of the groups: the prepared groups are shared between
    threads). Thread side."""
    import copy
    from semlab.data import label_groups
    aligns, overrides = {}, {}
    if tem_id is not None:
        resolved, _pair, overrides = resolved_alignments(ws, prep, tem_id)
        aligns = {k: r.spec for k, r in resolved.items()}
    gs = label_groups([copy.copy(g) for g in prep.groups], aligns, overrides)
    return {g.key: str(g.label) for g in gs}


# W3-ui-tabs-f: short enough for the "Enters as" column at 1280; the long form is the row's tooltip
ENTERS_WORDS = {"structure": "at TEM position", "site": "site average", "site_mean": "site mean"}
ENTERS_TIPS = {"structure": "enters as its value at the TEM position (the alignment puts it there)",
               "site": "enters as the site's average (the group has one value per site)",
               "site_mean": "enters as the mean over the site's positions: not aligned with TEM; \"align it\" opens "
                            "the Alignment tab on it"}


def enters_of(prep: Any, labels: Dict[str, str], level: str = "STR") -> Dict[str, str]:
    """{feature: how it enters a row} before the table is built (D-31, contracts 1.6 `report["enters"]`):
    an aligned group "structure", a site-average group "site", any other "site_mean". At the DIE level
    every feature is a die aggregate: "site" or "site_mean"."""
    out = {}
    for g in prep.groups:
        lab = labels.get(g.key, "")
        if lab == "TEM positions" and level != "DIE":
            how = "structure"
        elif lab == "site average" or getattr(g, "layout", None) == "site":
            how = "site"
        else:
            how = "site_mean"
        for f in g.features:
            out[f] = how
    return out


def main_feature_of(ws: Any, tem_id: Optional[int], carearea: Any) -> Optional[str]:
    """The stored main feature of a TEM dataset in one care area (D-32), None when none is set."""
    if tem_id is None or ws is None or not hasattr(ws, "main_feature"):
        return None
    try:
        return ws.main_feature(int(tem_id), carearea=carearea)
    except Exception:  # noqa: BLE001 - an unknown care area or dataset: nothing is stored
        return None


def main_read_job(ctx: Any, ws: Any, tem_id: Optional[int], carearea: Any) -> Optional[str]:
    """Thread job: the main feature (D-32) of the TEM dataset in the care area."""
    return main_feature_of(ws, tem_id, carearea)


def group_tip(group: Any, prep: Any, aligned: Optional[str] = None) -> str:
    """The tooltip of a location group: what it is and whether it is aligned."""
    if group is None:
        return "One value per die"
    n = len(group.features)
    if is_site_average(group, prep):
        where = "one value per site, at the site's average position"
    else:
        where = "the same %d positions per die" % int(group.positions_per_die)
    text = "%s: %d feature%s measured at %s" % (group.name, n, "" if n == 1 else "s", where)
    if aligned is None:              # not known here
        return text
    return text + ("; aligned to TEM (%s)" % aligned if aligned else "; not aligned")


def wafer_label(lot: str, wafer: str) -> str:
    return "%s / %s" % (lot, wafer) if lot else str(wafer)


def die_label(die: Optional[Tuple[Any, ...]]) -> str:
    """`(lot, wafer, x, y)` as the user reads it: "LOT01 / W01 (3, -1)" (D-23)."""
    if not die:
        return ""
    if len(die) == 4:
        return "%s %s" % (wafer_label(die[0], die[1]), xy_label(die[2], die[3]))
    return xy_label(die[0], die[1])


def xy_label(x: Any, y: Any) -> str:
    """A die's place, `(x, y)` with a space after the comma (D-23): the form of
    semlab.data.format_die_label, written here because the Tk thread does not import semlab.data
    (tests/ui/test_app.py checks that the two agree)."""
    return "(%d, %d)" % (int(x), int(y))


class Prepared(object):
    """A loaded and prepared SEM table (built on a worker thread; read-only afterwards except the grid
    cache, which has its own lock)."""

    def __init__(self, dataset_id: int, carearea: Optional[str], name: str, table: Any, df: Any,
                 features: List[str], groups: List[Any], pitch: Any, area: Optional[str] = None) -> None:
        self.dataset_id = dataset_id          # the context's SEM value (a collection's is negative)
        self.carearea = carearea              # the context's care area as asked
        self.area = carearea if area is None else area   # the care area of every row (D-27)
        self.collection = collection_id(dataset_id)
        self.sources = list(getattr(table, "sources", None) or [])   # [(dataset id, name)]
        self.warnings = list(getattr(table, "warnings", None) or [])
        self.member_info = []         # type: List[Dict[str, Any]]   [{"id", "name", "path"}]
        self.name = name
        self.table = table
        self.df = df
        self.features = features
        self.groups = groups
        self.pitch = pitch
        self.group_of = {}            # type: Dict[str, Any]
        for g in groups:
            for f in g.features:
                self.group_of[f] = g
        self.wafers = [tuple(x) for x in df[["LOTID", "WAFERID"]].drop_duplicates().itertuples(index=False)]
        keys = df[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates()
        self.dies = [(str(a), str(b), int(c), int(d)) for a, b, c, d in keys.itertuples(index=False)]
        # sites: a group with about one point per (die, site) is a site average (D-31)
        self.n_site_rows = 0
        self.sites_per_die = 1
        if "SITE" in df.columns and len(df):
            s = df[["LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE"]].drop_duplicates()
            self.n_site_rows = int(len(s))
            self.sites_per_die = max(1, int(round(len(s) / float(max(1, len(self.dies))))))
        self.rows_per_site = len(df) / float(self.n_site_rows) if self.n_site_rows else 1.0
        # the csv each wafer comes from (a collection's SOURCEID / SOURCE; one csv: itself)
        self.wafer_source = {}        # type: Dict[Tuple[str, str], Tuple[int, str]]
        if "SOURCEID" in df.columns and "SOURCE" in df.columns:
            w = df[["LOTID", "WAFERID", "SOURCEID", "SOURCE"]].drop_duplicates(["LOTID", "WAFERID"])
            for a, b, sid, sname in w.itertuples(index=False):
                self.wafer_source[(str(a), str(b))] = (int(sid), str(sname))
        elif self.collection is None:
            for wf in self.wafers:
                self.wafer_source[(str(wf[0]), str(wf[1]))] = (int(dataset_id), name)
        self._grids = {}            # type: Dict[Tuple[str, Any, Any], Tuple[Any, Any]]
        self._lock = threading.Lock()

    def grid(self, feature: str, tol_x: Optional[float] = None, tol_y: Optional[float] = None) -> Tuple[Any, Any]:
        """(points with ROW and COL, PositionGrid) of `feature` over every die of the csv. Thread side."""
        key = (feature, tol_x, tol_y)
        with self._lock:
            hit = self._grids.get(key)
        if hit is not None:
            return hit
        from semlab.data import feature_points, position_grid
        pts = feature_points(self.df, feature)
        out = position_grid(pts, tol_x, tol_y)
        with self._lock:
            if len(self._grids) > 64:
                self._grids.clear()
            self._grids[key] = out
        return out


class TableCache(object):
    """The last `LRU_SIZE` prepared tables, shared by the tabs (thread safe)."""

    def __init__(self, size: int = LRU_SIZE) -> None:
        self.size = size
        self._d = collections.OrderedDict()   # type: collections.OrderedDict
        self._lock = threading.Lock()
        self._loading = {}                    # type: Dict[Any, threading.Event]

    def keys(self) -> List[Any]:
        with self._lock:
            return list(self._d.keys())

    def clear(self) -> None:
        with self._lock:
            self._d.clear()

    def drop(self, dataset_id: int) -> None:
        """Forget a csv's tables and every collection's (a collection may hold the csv)."""
        with self._lock:
            for k in [k for k in self._d if k[0] == dataset_id or is_collection(k[0])]:
                del self._d[k]

    def get(self, key: Any) -> Optional[Prepared]:
        with self._lock:
            p = self._d.get(key)
            if p is not None:
                self._d.move_to_end(key)
            return p

    def get_or_build(self, key: Any, build: Any, ctx: Any = None) -> Prepared:
        """The cached table or `build()`; two jobs asking for the same table at once build it once."""
        while True:
            with self._lock:
                p = self._d.get(key)
                if p is not None:
                    self._d.move_to_end(key)
                    return p
                ev = self._loading.get(key)
                if ev is None:
                    ev = self._loading[key] = threading.Event()
                    mine = True
                else:
                    mine = False
            if not mine:
                while not ev.wait(0.05):
                    if ctx is not None:
                        ctx.check()
                continue
            try:
                p = build()
                with self._lock:
                    self._d[key] = p
                    self._d.move_to_end(key)
                    while len(self._d) > self.size:
                        self._d.popitem(last=False)
                return p
            finally:
                with self._lock:
                    self._loading.pop(key, None)
                ev.set()


# ------------------------------------------------------------------------------------ job functions

def open_project(ctx: Any, root: str) -> Tuple[Any, Any]:
    """Thread job: open the workspace database and the experiment store."""
    ctx.progress(None, "opening %s" % root)
    from semlab.data import Workspace
    from semlab.ml import ExperimentStore
    ws = Workspace(root)
    store = ExperimentStore(ws.db_path, artifacts_dir=ws.root)
    return ws, store


def _wafer_count_label(name: str, n_wafers: Any, n_members: int) -> str:
    try:
        n = int(n_wafers)
    except (TypeError, ValueError):
        return "%s (%d csv)" % (name, int(n_members))
    return "%s (%d wafer%s)" % (name, n, "" if n == 1 else "s")


def context_choices(ctx: Any, ws: Any, sem_key: Optional[int]) -> Dict[str, Any]:
    """Thread job: the choices of the four context comboboxes, `(value, label)` each.

    SEM data (D-25): the collections first ("All SEM csv (N wafers)" when the project has more than one
    csv, then the user's), a separator line, then each csv. Care area (D-27, D-29): the care areas of
    the SEM data at hand in natural order, always one chosen, no "All"."""
    sem = ws.sem_datasets()
    files = [(int(r.id), str(r.name)) for r in sem.itertuples()]
    colls = []                                       # type: List[Tuple[Any, str]]
    members = {}                                     # type: Dict[int, List[int]]
    if files:
        try:
            cl = ws.sem_collections()
        except Exception:  # noqa: BLE001 - a workspace without collections still lists its csv
            cl = None
        if cl is not None:
            for r in cl.itertuples():
                n_mem = int(r.n_members or 0)
                if n_mem < 1 or (bool(r.builtin) and len(files) < 2):
                    continue
                colls.append((collection_key(int(r.id)), _wafer_count_label(str(r.name), r.n_wafers, n_mem)))
                members[collection_key(int(r.id))] = [int(m) for m in (r.members or [])]
    out = {"sem_dataset": colls + ([(SEPARATOR, SEPARATOR_LABEL)] if colls else []) + files}  # type: Dict[str, Any]
    tem = ws.tem_datasets()
    out["tem_dataset"] = [(None, NO_TEM_LABEL)] + [(int(r.id), str(r.name)) for r in tem.itertuples()]
    out["wafer"] = []
    out["carearea"] = []
    out["wafer_source"] = {}
    ids = [v for v, _ in files]
    if sem_key in ids:
        row = sem.loc[sem["id"] == sem_key].iloc[0]
        w = ws.wafers(sem_key)
        out["wafer"] = [(None, ALL_WAFERS_LABEL)] + [((str(r.LOTID), str(r.WAFERID)),
                                                      wafer_label(str(r.LOTID), str(r.WAFERID)))
                                                     for r in w.itertuples()]
        cas = [str(c) for c in (row["careareas"] or [])] or [""]
        out["status"] = str(row.get("status", ""))
    elif sem_key in members:
        cid = collection_id(sem_key)
        names = dict(files)
        mem = members[sem_key]
        seen = []                                    # type: List[Tuple[str, str]]
        for m in mem:
            for r in ws.wafers(m).itertuples():
                key = (str(r.LOTID), str(r.WAFERID))
                if key == ("", "") and len(mem) > 1:
                    key = ("", names.get(m, str(m)))   # load_sem_collection names a nameless wafer so
                if key not in seen:
                    seen.append(key)
                    out["wafer_source"][key] = names.get(m, str(m))
        out["wafer"] = [(None, ALL_WAFERS_LABEL)] + [(k, wafer_label(k[0], k[1])) for k in seen]
        cas = list(ws.collection_careareas(cid)) or [""]
        out["status"] = "ok"
    else:
        cas = []
    out["carearea"] = [(c, carearea_label(c)) for c in cas]
    return out


def prepare_table(ctx: Any, ws: Any, cache: TableCache, sem_key: int, carearea: Optional[str]) -> Prepared:
    """Thread job: the prepared table of the SEM data at hand (a csv or a collection) in one care area
    (through the LRU). Every row of the result has the one care area `Prepared.area` (D-27)."""

    def build() -> Prepared:
        from semlab.data import add_local_coords, expand_careareas, features_in_carearea, location_groups
        cid = collection_id(sem_key)
        if cid is not None:
            cl = ws.sem_collections()
            hit = cl.loc[cl["id"] == cid]
            name = str(hit["name"].iloc[0]) if len(hit) else "collection %d" % cid
            n = int(hit["n_members"].iloc[0]) if len(hit) else 0
            cas = list(ws.collection_careareas(cid)) or [""]
            area = carearea if carearea in cas else cas[0]
            ctx.progress(0.0, "Loading %d csv" % n)
            # D-31: every feature of the care area, also one a member lacks (its rows are NaN there);
            # "common" left the All SEM csv pool 3 of the 12 LE500 features (walk, W3-ui-flow)
            table = ws.load_sem_collection(cid, features="union", cancel=ctx.cancelled, carearea=area,
                                           progress=lambda f, m="": ctx.progress(0.7 * f, m or "Loading %d csv" % n))
            df, feats = table.df, list(table.features)
        else:
            ctx.progress(0.0, "reading the csv")
            table = ws.load_sem(sem_key, cancel=ctx.cancelled,
                                progress=lambda f, m="": ctx.progress(0.7 * f, m or "reading the csv"))
            ctx.check()
            ctx.progress(0.75, "care areas")
            cas = list(table.careareas) or [""]
            area = carearea if carearea in cas else cas[0]
            if len(cas) <= 1:
                df, feats = expand_careareas(table.df, table.features, mode="ignore")
            else:
                df, feats = expand_careareas(table.df, table.features, mode="filter", carearea=area)
            import os
            name = os.path.splitext(os.path.basename(table.path))[0]
        ctx.check()
        feats = features_in_carearea(df, list(feats))     # D-31: a feature empty here is another care area's
        ctx.progress(0.85, "positions in the die")
        df, pitch = add_local_coords(df)
        ctx.progress(0.95, "location groups")
        groups = location_groups(df, feats)
        prep = Prepared(sem_key, carearea, name, table, df, list(feats), groups, pitch, area=area)
        if not prep.sources and cid is None:
            prep.sources = [(int(sem_key), name)]
        paths = {}
        try:
            paths = {int(r.id): str(r.path) for r in ws.sem_datasets().itertuples()}
        except Exception:  # noqa: BLE001 - the paths only go into a saved run's record
            pass
        prep.member_info = [{"id": int(i), "name": str(n), "path": paths.get(int(i), "")} for i, n in prep.sources]
        return prep

    return cache.get_or_build((int(sem_key), carearea), build, ctx)


# ---------------------------------------------------------------- alignments of the table at hand (D-27)

def pair_alignments(ws: Any, prep: Prepared, tem_id: int) -> Tuple[Dict[str, Any], Dict[Any, Any]]:
    """(the csv's own alignments by group key, overrides by wafer) of the prepared table in its care
    area; for a collection, `collection_alignments` (every member's own as overrides of its wafers)."""
    if prep.collection is not None:
        return ws.collection_alignments(int(tem_id), prep.collection, carearea=prep.area)
    return ws.alignments(int(tem_id), int(prep.dataset_id), carearea=prep.area)


def resolved_alignments(ws: Any, prep: Prepared, tem_id: int) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[Any, Any]]:
    """(resolved by group key, the pair's own, overrides by wafer) in the table's care area."""
    from semlab.data import resolve_alignments
    pair, overrides = pair_alignments(ws, prep, tem_id)
    resolved = resolve_alignments(prep.groups, ws.project_alignments(carearea=prep.area), pair)
    return resolved, pair, overrides


def member_ids(prep: Prepared) -> List[int]:
    """The SEM dataset ids behind a prepared table (one for a csv)."""
    if prep.collection is None:
        return [int(prep.dataset_id)]
    return [int(i) for i, _ in prep.sources]


class TemCache(object):
    """The long TEM frames by dataset id, dropped when a dataset is written."""

    def __init__(self) -> None:
        self._d = {}      # type: Dict[int, Any]
        self._lock = threading.Lock()

    def get(self, ws: Any, tem_id: int) -> Any:
        with self._lock:
            hit = self._d.get(tem_id)
        if hit is not None:
            return hit
        t = ws.tem_values(int(tem_id))
        with self._lock:
            self._d[tem_id] = t
        return t

    def drop(self, tem_id: Optional[int] = None) -> None:
        with self._lock:
            if tem_id is None:
                self._d.clear()
            else:
                self._d.pop(tem_id, None)
