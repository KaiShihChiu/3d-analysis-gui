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
from typing import Any, Dict, List, Optional, Sequence, Tuple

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


# ---------------------------------------------------------------- the series every search keeps to (D-43)

SERIES_AUTO = "Auto"
SERIES_ROWS = "Rows only"
SERIES_COLS = "Columns only"


def series_only(label: Any) -> Optional[Tuple[str, Optional[int]]]:
    """The Series choice as `search_alignment(only=)` takes it: Auto None, Rows only ('row', None), Columns only
    ('col', None), "Row 7" ('row', 7), "Col 3" ('col', 3)."""
    s = str(label or "").strip()
    if not s or s == SERIES_AUTO:
        return None
    if s == SERIES_ROWS:
        return ("row", None)
    if s == SERIES_COLS:
        return ("col", None)
    parts = s.split()
    return ("row" if parts[0].lower() == "row" else "col", int(parts[1]))


def series_label(only: Any) -> str:
    """The label of a stored series choice (the inverse of series_only)."""
    if not only:
        return SERIES_AUTO
    axis, idx = only[0], only[1]
    if idx is None:
        return SERIES_ROWS if axis == "row" else SERIES_COLS
    return "%s %d" % ("Row" if axis == "row" else "Col", int(idx))


def series_words(only: Any) -> str:
    """What the status line says when the series is not Auto ("rows only", "row 7 only"), else ""."""
    if not only:
        return ""
    lab = series_label(only)
    return lab.lower() if only[1] is None else "%s only" % lab.lower()


def series_of(ws: Any, tem_id: Optional[int], carearea: Any) -> Optional[Tuple[str, Optional[int]]]:
    """The stored series choice of the TEM dataset in the care area (`Workspace.alignment_series`), None: Auto."""
    if tem_id is None or ws is None or not hasattr(ws, "alignment_series"):
        return None
    try:
        got = ws.alignment_series(int(tem_id), carearea=carearea)
    except Exception:  # noqa: BLE001 - an unknown care area or dataset: Auto
        return None
    return (str(got[0]), None if got[1] is None else int(got[1])) if got else None


def main_and_series_job(ctx: Any, ws: Any, tem_id: Optional[int], carearea: Any) -> Tuple[Optional[str], Any]:
    """Thread job: the main feature (D-32) and the series choice (D-43) of the TEM dataset in the care area."""
    return main_feature_of(ws, tem_id, carearea), series_of(ws, tem_id, carearea)


def set_series_job(ctx: Any, ws: Any, tem_id: int, carearea: Any, only: Any, where: Any = None) -> Any:
    """Thread job: store the series choice (D-43) for the TEM dataset and care area, with the scope's Rows
    condition it was made under (D-48)."""
    ws.set_alignment_series(int(tem_id), carearea, tuple(only) if only else None, **where_kw(where))
    return only


def where_kw(where: Any) -> Dict[str, Any]:
    """`{"where": {...}}` for a call of semlab.data under the scope's Rows condition (D-48), `{}` for every row: a
    call without one stays the call of before, argument for argument."""
    from semlab.ui.rows import clean_where
    w = clean_where(where)
    return {"where": w} if w else {}


def prep_where(prep: Any) -> Dict[str, List[str]]:
    """The scope's Rows condition a prepared table was read under ({} for every row)."""
    from semlab.ui.rows import clean_where
    return clean_where(getattr(prep, "where", None))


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


# ---------------------------------------------------------------- display names of csv (D-49, W7-ui-csv-label)

class LabelBook(object):
    """The display names (D-49) every name of a csv or a wafer in the window is read through (`wafer_label`,
    `csv_label`, `wafer_tip`, `csv_tip`). Built on a worker thread from `Workspace.csv_labels` (`label_book_job`) and
    swapped whole on the Tk thread (`set_label_book`), so a reader on any thread sees one book or the other.

    - `names`: {dataset id: the csv's own name}; `datasets`: {dataset id: display name} (those that have one);
    - `wafers`: {(lot, wafer) as the SEM data at hand names it: display name}; `sources`: {same key: (dataset id, own
      name, lot cell, wafer cell)}, for the wafers whose csv has a display name (the tooltip's words)."""

    def __init__(self, names: Optional[Dict[int, str]] = None, datasets: Optional[Dict[int, str]] = None,
                 wafers: Optional[Dict[Tuple[str, str], str]] = None,
                 sources: Optional[Dict[Tuple[str, str], Tuple[int, str, str, str]]] = None) -> None:
        self.names = dict(names or {})
        self.datasets = dict((int(d), str(t)) for d, t in (datasets or {}).items() if t)
        self.by_name = dict((self.names[d], t) for d, t in self.datasets.items() if d in self.names)
        self.own_of = dict((t, self.names.get(d, "")) for d, t in self.datasets.items())
        self.wafers = dict(wafers or {})
        self.sources = dict(sources or {})

    def signature(self) -> Any:
        """What a change of the book is compared by (a rename, a clear, another context's wafers)."""
        return (tuple(sorted(self.datasets.items())), tuple(sorted(self.wafers.items())))

    def __repr__(self) -> str:
        return "LabelBook(%d csv with a display name, %d wafers)" % (len(self.datasets), len(self.wafers))


_BOOK = LabelBook()


def label_book() -> LabelBook:
    return _BOOK


def set_label_book(book: Optional[LabelBook]) -> bool:
    """Make `book` the one every name is read through (None: no display names); True when it names anything
    otherwise than the book before. [Tk thread]"""
    global _BOOK
    new = book if book is not None else LabelBook()
    changed = new.signature() != _BOOK.signature()
    _BOOK = new
    return changed


def _book_part(labs: Any, wafers: Dict[Tuple[str, str], str],
               sources: Dict[Tuple[str, str], Tuple[int, str, str, str]], claimed: set) -> None:
    """Add one `CsvLabels` (a collection's or one csv's) to the book's wafers; a key an earlier part named stays
    that part's (the context's collection first: its own rule and member order decide)."""
    for key, src in labs.sources.items():
        k = (str(key[0]), str(key[1]))
        if k in claimed:
            continue
        claimed.add(k)
        shown = labs.wafers.get(key, "")
        if shown:
            wafers[k] = str(shown)
            sources[k] = (int(src[0]), str(src[1]), str(src[2]), str(src[3]))


def label_book_job(ctx: Any, ws: Any, sem_key: Any = None) -> LabelBook:
    """Thread job: the display names of every SEM csv and the wafers they name (D-49), from the workspace only
    (`Workspace.csv_labels`, four queries each; no csv row is read). The wafers as the SEM data at hand names them
    first, then as "All SEM csv" names them, then each csv with a display name alone (its wafers by either rule, so
    a model's or a prediction's wafers of another collection are named too)."""
    if ws is None or not hasattr(ws, "csv_labels"):
        return LabelBook()
    wafers, sources, claimed = {}, {}, set()      # type: Dict[Tuple[str, str], str], Dict[Any, Any], set
    parts = []
    cid = collection_id(sem_key)
    try:
        if cid is not None and cid != 0:
            parts.append(ws.csv_labels(cid))
        elif sem_key is not None and cid is None:
            parts.append(ws.csv_labels(dataset_id=int(sem_key)))
    except Exception:  # noqa: BLE001 - a collection or csv gone since: the others still name their wafers
        pass
    every = ws.csv_labels()
    parts.append(every)
    for labs in parts:
        _book_part(labs, wafers, sources, claimed)
    # each csv with a display name by the other rule too ('dataset': its name, 'ids': its own lot and wafer)
    cells = {}            # type: Dict[int, List[Tuple[str, str]]]
    for labs in parts:
        for key, src in labs.sources.items():
            if (str(src[2]), str(src[3])) not in cells.setdefault(int(src[0]), []):
                cells[int(src[0])].append((str(src[2]), str(src[3])))
    for did, text in every.datasets.items():
        name = every.names.get(did, "")
        own = cells.get(int(did), [])
        one = len(own) <= 1
        for lot, waf in own:
            shown = text if one else "%s:%s" % (text, waf)
            for k in ((lot, name if one else "%s:%s" % (name, waf)), (lot, waf)):
                if k not in claimed:
                    claimed.add(k)
                    wafers[k] = shown
                    sources[k] = (int(did), name, lot, waf)
    return LabelBook(every.names, every.datasets, wafers, sources)


def own_wafer_label(lot: Any, wafer: Any) -> str:
    """A wafer by its own words, "LOT / WAFER" (the csv's own name under Each csv): the form before D-49, for
    keys and for the tooltip of a display name."""
    return "%s / %s" % (lot, wafer) if lot else str(wafer)


def wafer_label(lot: Any, wafer: Any) -> str:
    """THE name of a wafer in the window (D-49): its csv's display name when it has one, else "LOT / WAFER". Every
    chart title, legend, list, table, the context bar and the words of an export name a wafer through it."""
    shown = _BOOK.wafers.get((str(lot), str(wafer)))
    return shown if shown else own_wafer_label(lot, wafer)


def wafer_tip(lot: Any, wafer: Any) -> str:
    """The tooltip of a wafer named by a display name: the csv's own name, lot and wafer; "" when it has none."""
    src = _BOOK.sources.get((str(lot), str(wafer)))
    if src is None or not _BOOK.wafers.get((str(lot), str(wafer))):
        return ""
    return "%s: csv %s, lot %s, wafer %s" % (_BOOK.wafers[(str(lot), str(wafer))], src[1], src[2] or "-",
                                            src[3] or "-")


def csv_label(dataset_id: Any = None, name: Any = None) -> str:
    """THE name of a csv in the window (D-49): its display name when it has one, else its own name. By dataset id
    or by its own name."""
    if dataset_id is not None:
        try:
            did = int(dataset_id)
        except (TypeError, ValueError):
            did = None
        if did is not None:
            shown = _BOOK.datasets.get(did)
            if shown:
                return shown
            if did in _BOOK.names:
                return _BOOK.names[did]
    if name is None:
        return "" if dataset_id is None else str(dataset_id)
    return _BOOK.by_name.get(str(name)) or str(name)


def csv_tip(dataset_id: Any = None, name: Any = None) -> str:
    """The tooltip of a csv named by its display name: "<display name>: csv <own name>"; "" when it has none."""
    shown = csv_label(dataset_id, name)
    own = _BOOK.own_of.get(shown)
    return "%s: csv %s" % (shown, own) if own and own != shown else ""


def name_tip(text: Any) -> str:
    """The tooltip of any shown name (a legend entry, a combobox value, a cell): what the display name stands for,
    "" for a name that is not a display name."""
    t = str(text or "")
    own = _BOOK.own_of.get(t)
    if own:
        return "%s: csv %s" % (t, own)
    for k, shown in _BOOK.wafers.items():
        if shown == t:
            return wafer_tip(*k)
    return ""


def own_csv_name(text: Any) -> str:
    """The csv's own name of a shown csv name (a display name or the own name itself)."""
    t = str(text or "")
    return _BOOK.own_of.get(t) or t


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
        # W3-ui-few-dies (prepare_training): True when `df` holds the rows of the dies with TEM only;
        # `few_notes` what that load read whole, in the owner's words
        self.few = False
        self.few_notes = []           # type: List[str]
        # E-279: the collection's facts a `dies=` table was read with; the builders take them (`facts=`)
        self.facts = None             # type: Any
        self.where = {}               # type: Dict[str, List[str]]   the Rows line's conditions it was read under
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
        # D-41, D-45: what a wafer of the collection is, and each collection wafer as its csv spells it (an
        # alignment of one wafer is stored for the csv under the csv's own lot and wafer); set by _prepared_of
        self.wafer_by = "ids"
        self.csv_wafers = {}          # type: Dict[Tuple[str, str], Tuple[str, str]]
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
        self._gen = 0                         # counts drops: a build that spans one is not kept (E-508)

    def keys(self) -> List[Any]:
        with self._lock:
            return list(self._d.keys())

    def follow_names(self, ws: Any) -> None:
        """Forget every table when the project's name map is not the one they were read with (contracts
        1.2: a changed map never serves a stale table; the key of these tables is the map's hash too)."""
        try:
            digest = ws.name_map().digest()
        except Exception:  # noqa: BLE001 - a workspace without the names keeps its tables
            return
        with self._lock:
            if getattr(self, "_names", None) != digest:
                if getattr(self, "_names", None) is not None:
                    self._d.clear()
                self._names = digest

    def clear(self) -> None:
        with self._lock:
            self._d.clear()
            self._gen = getattr(self, "_gen", 0) + 1

    def drop(self, dataset_id: int) -> None:
        """Forget a csv's tables and every collection's (a collection may hold the csv)."""
        with self._lock:
            for k in [k for k in self._d if k[0] == dataset_id or is_collection(k[0])]:
                del self._d[k]
            self._gen = getattr(self, "_gen", 0) + 1

    def get(self, key: Any) -> Optional[Prepared]:
        with self._lock:
            p = self._d.get(key)
            if p is not None:
                self._d.move_to_end(key)
            return p

    def put(self, key: Any, prep: Prepared) -> None:
        """Keep `prep` under `key` too (a table built under another key that is this one's)."""
        with self._lock:
            self._d[key] = prep
            self._d.move_to_end(key)
            while len(self._d) > self.size:
                self._d.popitem(last=False)

    def get_or_build(self, key: Any, build: Any, ctx: Any = None) -> Prepared:
        """The cached table or `build()`; two jobs asking for the same table at once build it once."""
        while True:
            with self._lock:
                p = self._d.get(key)
                if p is not None:
                    self._d.move_to_end(key)
                    return p
                ev = self._loading.get(key)
                gen = getattr(self, "_gen", 0)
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
                    # E-508: a table read before a drop (a csv added meanwhile) is handed to its caller, not kept
                    if getattr(self, "_gen", 0) == gen:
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
    wafer_by = {}                                    # type: Dict[int, str]
    if files:
        try:
            cl = ws.sem_collections()
        except Exception:  # noqa: BLE001 - a workspace without collections still lists its csv
            cl = None
        if cl is not None:
            for r in cl.itertuples():
                n_mem = int(r.n_members or 0)
                wafer_by[collection_key(int(r.id))] = str(getattr(r, "wafer_by", "dataset") or "dataset")
                if n_mem < 1 or (bool(r.builtin) and len(files) < 2):
                    continue
                colls.append((collection_key(int(r.id)), _wafer_count_label(str(r.name), r.n_wafers, n_mem)))
                members[collection_key(int(r.id))] = [int(m) for m in (r.members or [])]
    out = {"sem_dataset": colls + ([(SEPARATOR, SEPARATOR_LABEL)] if colls else []) + files}  # type: Dict[str, Any]
    # E-509: each collection's csv by their own names, as a prediction's files name them (a held result of other
    # members says so)
    own = dict(files)
    out["members_of"] = dict((k, [own.get(m, str(m)) for m in mem]) for k, mem in members.items())
    tem = ws.tem_datasets()
    out["tem_dataset"] = [(None, NO_TEM_LABEL)] + [(int(r.id), str(r.name)) for r in tem.itertuples()]
    out["wafer"] = []
    out["carearea"] = []
    out["wafer_source"] = {}
    ids = [v for v, _ in files]
    if sem_key in ids:
        row = sem.loc[sem["id"] == sem_key].iloc[0]
        # W5-data-single-csv: one csv is a collection of one under "All SEM csv"'s rule (load_sem_dataset)
        by = wafer_by.get(collection_key(0), "dataset") if hasattr(ws, "load_sem_dataset") else "ids"
        out["wafer_by"] = by
        keys = member_wafer_keys(ws, int(sem_key), str(row["name"]), 1, by)
        out["wafer"] = [(None, ALL_WAFERS_LABEL)] + [(k, wafer_label(k[0], k[1])) for k in keys]
        for k in keys:
            out["wafer_source"][k] = str(row["name"])
        cas = [str(c) for c in (row["careareas"] or [])] or [""]
        out["status"] = str(row.get("status", ""))
    elif sem_key in members:
        cid = collection_id(sem_key)
        names = dict(files)
        mem = members[sem_key]
        seen = []                                    # type: List[Tuple[str, str]]
        out["wafer_by"] = wafer_by.get(sem_key, "dataset")
        for m in mem:
            # as load_sem_collection names them (D-41, D-45): the csv's name under Each csv
            for key in member_wafer_keys(ws, m, names.get(m, str(m)), len(mem), out["wafer_by"]):
                if key not in seen:
                    seen.append(key)
                    out["wafer_source"][key] = names.get(m, str(m))
        out["wafer"] = [(None, ALL_WAFERS_LABEL)] + [(k, wafer_label(k[0], k[1])) for k in seen]
        cas = list(ws.collection_careareas(cid)) or [""]
        out["status"] = "ok"
    else:
        cas = []
    out["carearea"] = [(c, carearea_label(c)) for c in cas]
    out["sem_dataset"] = relabel_options("sem_dataset", out["sem_dataset"])
    return out


def relabel_options(field: str, options: Sequence[Tuple[Any, str]]) -> List[Tuple[Any, str]]:
    """The context bar's choices named through the display names of now (D-49): a csv by `csv_label`, a wafer by
    `wafer_label`; collections, the separator and the other fields as they are. [any thread]"""
    out = []          # type: List[Tuple[Any, str]]
    for v, lab in options:
        if field == "sem_dataset" and isinstance(v, int) and not isinstance(v, bool) and v > 0:
            lab = csv_label(v, lab)
        elif field == "wafer" and isinstance(v, tuple) and len(v) == 2:
            lab = wafer_label(v[0], v[1])
        out.append((v, lab))
    return out


def table_key(sem_key: Any, carearea: Optional[str], where: Any = None) -> Any:
    """The TableCache key of the whole table of `sem_key` in a care area under the scope's condition (D-48);
    every row's key is the one of before, `(sem_key, carearea)`."""
    from semlab.ui.rows import clean_where, where_key
    w = clean_where(where)
    return (int(sem_key), carearea) if not w else (int(sem_key), carearea, "where", where_key(w))


def prepare_table(ctx: Any, ws: Any, cache: TableCache, sem_key: int, carearea: Optional[str],
                  where: Any = None) -> Prepared:
    """Thread job: the prepared table of the SEM data at hand (a csv or a collection) in one care area
    (through the LRU). Every row of the result has the one care area `Prepared.area` (D-27).

    `where` (D-48, the scope's Rows condition, {column: values}): only the rows it keeps, read by the load
    (`where=` on load_sem_collection / load_sem_dataset, member by member where the care area is), before anything
    is computed: the features, groups and positions are those of the kept rows. A condition that keeps no row (or
    names a column the rows lack) raises `NoRowKept`."""
    from semlab.ui.rows import clean_where
    w = clean_where(where)
    more = {"where": w} if w else {}

    def build() -> Prepared:
        from semlab.data import expand_careareas
        cid = collection_id(sem_key)
        if cid is not None:
            name, n = _collection_name(ws, cid)
            cas = list(ws.collection_careareas(cid)) or [""]
            area = carearea if carearea in cas else cas[0]
            ctx.progress(0.0, "Loading %d csv" % n)
            # D-31: every feature of the care area, also one a member lacks (its rows are NaN there);
            # "common" left the All SEM csv pool 3 of the 12 LE500 features (walk, W3-ui-flow)
            with _kept(w, name):
                table = ws.load_sem_collection(cid, features="union", cancel=ctx.cancelled, carearea=area,
                                               progress=lambda f, m="": ctx.progress(0.7 * f, m or "Loading %d csv" % n),
                                               **more)
            df, feats = table.df, list(table.features)
        elif hasattr(ws, "load_sem_dataset"):
            # W5-data-single-csv (contracts 1.8, D-41, D-45): one csv picked alone is a collection of one under
            # "All SEM csv"'s wafer rule, its wafers named as tem_for(dataset_id=) and alignments() name them
            ctx.progress(0.0, "reading the csv")
            one = ws.one_csv_collection(int(sem_key))
            cas = list(ws.collection_careareas(one)) or [""]
            area = carearea if carearea in cas else cas[0]
            with _kept(w, _dataset_name(ws, sem_key)):
                table = ws.load_sem_dataset(int(sem_key), features="union", cancel=ctx.cancelled, carearea=area,
                                            progress=lambda f, m="": ctx.progress(0.7 * f, m or "reading the csv"),
                                            **more)
            df, feats = table.df, list(table.features)
            import os
            name = os.path.splitext(os.path.basename(table.path))[0]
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
            if w:           # a workspace without load_sem_dataset (tests' fakes): the rows kept as the loads keep them
                from semlab.data import filter_rows
                with _kept(w, name):
                    df = filter_rows(df, w)
                    if not len(df):
                        raise NoRowKept("No row of %s is kept by %s." % (name, _words(w)))
        prep = _prepared_of(ctx, ws, sem_key, carearea, name, table, df, feats, area)
        prep.where = w
        return prep

    cache.follow_names(ws)
    return cache.get_or_build(table_key(sem_key, carearea, w), build, ctx)


def _words(w: Any) -> str:
    from semlab.ui.rows import where_words
    return where_words(w)


class _kept(object):
    """`with _kept(where, name):` a load under the scope's condition that keeps no row, or names a column the rows
    lack, raises NoRowKept in the owner's words (D-48); every other error goes through as it is."""

    def __init__(self, where: Any, name: str) -> None:
        self.where, self.name = where, name

    def __enter__(self) -> "_kept":
        return self

    def __exit__(self, kind: Any, exc: Any, tb: Any) -> bool:
        if exc is None or not self.where or isinstance(exc, NoRowKept):
            return False
        from semlab.data import DataError, WorkspaceError
        if not isinstance(exc, (DataError, WorkspaceError)):
            return False
        msg = str(exc)
        if "where names" in msg or "do not have" in msg and "where" in msg:
            raise NoRowKept("The rows cannot be kept by %s: %s" % (_words(self.where), msg))
        if " meets " in msg or "has a row left" in msg or "no row" in msg.lower():
            raise NoRowKept("No row of %s is kept by %s." % (self.name, _words(self.where)))
        return False


def _dataset_name(ws: Any, sem_key: Any) -> str:
    try:
        sem = ws.sem_datasets()
        hit = sem.loc[sem["id"] == int(sem_key)]
        return str(hit["name"].iloc[0]) if len(hit) else str(sem_key)
    except Exception:  # noqa: BLE001 - a name for words only
        return str(sem_key)


def _collection_name(ws: Any, cid: int) -> Tuple[str, int]:
    cl = ws.sem_collections()
    hit = cl.loc[cl["id"] == cid]
    name = str(hit["name"].iloc[0]) if len(hit) else "collection %d" % cid
    return name, int(hit["n_members"].iloc[0]) if len(hit) else 0


def _prepared_of(ctx: Any, ws: Any, sem_key: int, carearea: Optional[str], name: str, table: Any, df: Any,
                 feats: Any, area: Any, facts: Any = None) -> Prepared:
    """The steps after the load, the same for a whole table and the dies with TEM (prepare_training).
    With the collection's `facts` (E-279, contracts 1.6 / 1.8) the features, groups and die positions are
    the whole collection's, read from the facts, not decided again on the rows at hand."""
    ctx.check()
    if facts is not None:
        import copy
        feats = list(facts.filled)
        groups = [copy.copy(g) for g in facts.groups]     # label_groups sets `label` in place
        df, pitch = facts.local(df), facts.pitch
    else:
        from semlab.data import add_local_coords, features_in_carearea, location_groups
        feats = features_in_carearea(df, list(feats))     # D-31: a feature empty here is another care area's
        ctx.progress(0.85, "positions in the die")
        df, pitch = add_local_coords(df)
        ctx.progress(0.95, "location groups")
        groups = location_groups(df, feats)
    prep = Prepared(sem_key, carearea, name, table, df, list(feats), groups, pitch, area=area)
    prep.facts = facts
    if not prep.sources and collection_id(sem_key) is None:
        prep.sources = [(int(sem_key), name)]
    paths = {}
    try:
        paths = {int(r.id): str(r.path) for r in ws.sem_datasets().itertuples()}
    except Exception:  # noqa: BLE001 - the paths only go into a saved run's record
        pass
    prep.member_info = [{"id": int(i), "name": str(n), "path": paths.get(int(i), "")} for i, n in prep.sources]
    cid = collection_id(sem_key)
    if cid is not None:
        prep.wafer_by = str(getattr(facts, "wafer_by", "") or collection_wafer_by(ws, cid))
        prep.csv_wafers = csv_wafer_map(ws, prep.sources, prep.wafer_by)
    elif "WAFERID_CSV" in getattr(df, "columns", []):
        # one csv as a collection of one (load_sem_dataset): "All SEM csv"'s rule names its wafers
        prep.wafer_by = collection_wafer_by(ws, 0)
        prep.csv_wafers = csv_wafer_map(ws, [(int(sem_key), name)], prep.wafer_by)
    return prep


def csv_wafer_map(ws: Any, sources: List[Tuple[int, str]], wafer_by: str) -> Dict[Tuple[str, str], Tuple[str, str]]:
    """Each wafer of a collection (as it names it, `member_wafer_keys`) -> the (lot, wafer) of its csv. The
    first member holding a wafer keeps it (by 'ids', as the loader does)."""
    out = {}          # type: Dict[Tuple[str, str], Tuple[str, str]]
    for did, name in sources:
        try:
            own = [(str(r.LOTID), str(r.WAFERID)) for r in ws.wafers(int(did)).itertuples()]
        except Exception:  # noqa: BLE001 - a member that is gone names no wafer
            continue
        names = member_wafer_keys(ws, int(did), str(name), len(sources), wafer_by)
        for k, o in zip(names, own):
            out.setdefault(k, o)
    return out


def csv_wafer(prep: Any, wafer: Any) -> Tuple[str, str]:
    """The csv's own (lot, wafer) of a wafer of the SEM data at hand: a collection's wafer named by its
    csv (D-41, D-45) goes back to the csv's cells; a single csv's, or one by lot and wafer id, as it is."""
    w = (str(wafer[0]), str(wafer[1]))
    return tuple(getattr(prep, "csv_wafers", {}).get(w, w))  # type: ignore


def table_wafers(prep: Any, lot: Any, wafer: Any) -> List[Tuple[str, str]]:
    """The wafers of the SEM data at hand that a csv's own (lot, wafer) names (images, folders): a
    collection by csv names it once per csv holding it; else the pair itself."""
    own = (str(lot), str(wafer))
    hit = [k for k, o in getattr(prep, "csv_wafers", {}).items() if tuple(o) == own]
    return sorted(hit) or [own]


def to_table_spelling(prep: Any, frame: Any) -> Any:
    """A frame keyed by the csv's own LOTID / WAFERID (an image set's site table) in the spelling of the
    SEM data at hand: each row once per wafer of the table it names (`table_wafers`)."""
    m = getattr(prep, "csv_wafers", {}) or {}
    if not m or frame is None or not len(frame) or "WAFERID" not in frame.columns:
        return frame
    back = {}                 # type: Dict[Tuple[str, str], List[Tuple[str, str]]]
    for k, o in m.items():
        back.setdefault((str(o[0]), str(o[1])), []).append((str(k[0]), str(k[1])))
    keys = list(zip(frame["LOTID"].astype(str), frame["WAFERID"].astype(str)))
    pos, lots, wafs = [], [], []     # type: List[int], List[str], List[str]
    for i, k in enumerate(keys):
        for t in back.get(k, [k]):
            pos.append(i)
            lots.append(t[0])
            wafs.append(t[1])
    out = frame.iloc[pos].copy()
    out["LOTID"], out["WAFERID"] = lots, wafs
    return out.reset_index(drop=True)


# ---------------------------------------------------------------- training on the dies with TEM (W3-ui-few-dies)

# what semlab.data's load_sem_collection(dies=) says when it keeps more than the dies with TEM (contracts 1.8)
_KEPT_WHOLE = "the location groups read otherwise on the dies with TEM alone"
_ALL_ROWS = "every row is read"


def few_dies_words(warning: str) -> str:
    """A note of the dies-with-TEM load as the owner reads it: what was read and that the tables are the
    same; any other note as it is."""
    w = str(warning)
    if _KEPT_WHOLE in w:
        names = w.split(":", 1)[0]
        return ("Training read every row of %s, not only the dies with TEM: on those dies alone the features' "
                "positions would group otherwise. The tables are the same; only the reading took longer." % names)
    if _ALL_ROWS in w:
        return ("Training read every row of every csv, not only the dies with TEM: on those dies alone the "
                "features would group or line up otherwise. The tables are the same; only the reading took longer.")
    return w


def is_few_dies_note(warning: str) -> bool:
    return _KEPT_WHOLE in str(warning) or _ALL_ROWS in str(warning)


# ---------------------------------------------------------------- csv of different layouts (W6-ui-small, E-408)

def layout_note_of(*notes: Any) -> str:
    """The first layouts note (contracts 1.3 "Csv of different layouts in one collection",
    `semlab.data.features.is_layout_note`) among lists of notes, or "". `notes`: lists of strings (a table's or
    the facts' warnings, a search's messages) or location groups (their `notes`)."""
    from semlab.data.features import is_layout_note
    for part in notes:
        for n in part or []:
            texts = getattr(n, "notes", None)
            for t in (texts if texts is not None else [n]):
                if isinstance(t, str) and is_layout_note(t):
                    return t
    return ""


def layout_parts(note: str) -> List[Tuple[str, List[str], bool]]:
    """The layouts a layouts note names, most csv first: [(the grid "30 x 20", its csv names, whether the note
    cut the list with "and N more")]. [] when the note does not read as built (the words changed): then no
    csv is picked for the user."""
    import re
    from semlab.data.features import LAYOUTS_DIFFER
    text = str(note)
    i = text.find(LAYOUTS_DIFFER + ": ")
    j = text.find(". Together they read", i)
    if i < 0 or j < 0:
        return []
    out = []        # type: List[Tuple[str, List[str], bool]]
    for part in text[i + len(LAYOUTS_DIFFER) + 2:j].split("; "):
        m = re.match(r"^(.+) reads? (\d+ x \d+)$", part.strip())
        if m is None:
            return []
        names = [s.strip() for s in m.group(1).split(", ")]
        cut = re.match(r"^(.+) and \d+ more$", names[-1])
        if cut is not None:
            names[-1] = cut.group(1)
        out.append((m.group(2), names, cut is not None))
    return out


def layout_members(parts: Sequence[Tuple[str, List[str], bool]], index: int,
                   sources: Sequence[Tuple[int, str]]) -> Tuple[List[int], bool]:
    """The csv (dataset ids) of layout `index` of a layouts note (`layout_parts`), read from the collection's
    members (`CollectionFacts.sources`: [(id, name)]), not from the note's words alone: the csv the note names,
    and, when that layout's list was cut ("and N more") and no other layout's was, every member the note does
    not name. (ids, whole): `whole` False when the list was cut and the others cannot be told apart (two lists
    cut): then only the named csv are given."""
    if not 0 <= index < len(parts):
        return [], False
    grid, names, cut = parts[index]
    of_id = collections.OrderedDict()     # type: Dict[int, set]   a member may be given under several names
    for i, n in sources:
        of_id.setdefault(int(i), set()).add(str(n))
    want = set(names)
    ids = [i for i, ns in of_id.items() if ns & want]
    if not cut:
        return ids, True
    if sum(1 for p in parts if p[2]) != 1:
        return ids, False
    named = set(n for p in parts for n in p[1])
    return ids + [i for i, ns in of_id.items() if not ns & named], True


def layout_words(note: str) -> str:
    """The short form of a layouts note for a line that cannot hold the whole: "the csv do not share one layout
    (30 x 20 in 4 csv, 1 x 600 in 2, 28 x 20 in 1): make one collection per layout"."""
    parts = layout_parts(note)
    if not parts:
        return "the csv do not share one layout: make one collection per layout"
    grids = ", ".join("%s in %d%s%s" % (g, len(n), "+" if cut else "", " csv" if k == 0 else "")
                      for k, (g, n, cut) in enumerate(parts))
    return "the csv do not share one layout (%s): make one collection per layout" % grids


def tem_dies(tem: Any) -> Any:
    """The dies of a long TEM frame (LOTID, WAFERID, XINDEX, YINDEX), once each, in a stable order."""
    keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
    d = tem[keys].drop_duplicates().astype({"LOTID": str, "WAFERID": str, "XINDEX": "int64", "YINDEX": "int64"})
    return d.sort_values(keys, kind="mergesort").reset_index(drop=True)


def dies_digest(dies: Any) -> str:
    import hashlib
    h = hashlib.sha1()
    for a, b, x, y in dies.itertuples(index=False, name=None):
        h.update(("%s|%s|%d|%d;" % (a, b, int(x), int(y))).encode("utf-8"))
    return h.hexdigest()[:16]


WAFER_BY_WORDS = {"dataset": "Each csv", "ids": "Lot + Wafer id"}     # D-41, D-45: what a wafer is


def member_wafer_keys(ws: Any, did: int, name: str, n_members: int, wafer_by: str = "ids"
                      ) -> List[Tuple[str, str]]:
    """One member's wafers as its collection names them (contracts 1.8, D-41, D-45), from its summary:
    under 'dataset' the csv's name, or `<name>:<wafer id>` for a csv that holds several (the lot stays);
    under 'ids' the csv's own (lot, wafer), a wafer without either taking the csv's name when the
    collection has several members."""
    keys = [(str(r.LOTID), str(r.WAFERID)) for r in ws.wafers(int(did)).itertuples()]
    if wafer_by == "dataset":
        one = len(keys) <= 1
        return [(lot, str(name) if one else "%s:%s" % (name, waf)) for lot, waf in keys]
    return [("", str(name)) if k == ("", "") and n_members > 1 else k for k in keys]


def collection_wafer_by(ws: Any, cid: Optional[int]) -> str:
    """A collection's rule of what a wafer is ('dataset' or 'ids'; 'dataset' when not said, D-45)."""
    if cid is None:
        return "ids"
    try:
        cl = ws.sem_collections()
        hit = cl.loc[cl["id"] == int(cid)]
        if len(hit) and "wafer_by" in hit.columns:
            return str(hit["wafer_by"].iloc[0] or "dataset")
    except Exception:  # noqa: BLE001 - an older workspace: the default
        pass
    return "dataset"


def _member_wafers(ws: Any, sources: List[Tuple[int, str]], n_members: int, wafer_by: str = "ids"
                   ) -> Tuple[List[Tuple[str, str]], Dict[Tuple[str, str], Tuple[int, str]]]:
    """Every wafer of the members and the csv it comes from, from the members' summaries (no row read),
    named as load_sem_collection names them (`member_wafer_keys`); a wafer two members hold (by 'ids') is
    the first one's."""
    wafers, src = [], {}       # type: List[Tuple[str, str]], Dict[Tuple[str, str], Tuple[int, str]]
    for did, name in sources:
        for key in member_wafer_keys(ws, int(did), str(name), n_members, wafer_by):
            if key not in src:
                src[key] = (int(did), str(name))
                wafers.append(key)
    return wafers, src


class NoRowKept(Exception):
    """The scope's Rows condition keeps no row (or no die with TEM) of the SEM data at hand, or names a column its
    rows lack (D-44, D-48): every tab says it in its empty state with "Change rows...", the Model tab in its
    readiness list, never as an empty plot or table."""


def collection_facts_in_scope(ctx: Any, ws: Any, cid: int, area: Any, where: Any, name: str,
                              progress: Any = None) -> Any:
    """`Workspace.collection_facts` of the rows the scope's condition keeps (D-48: the facts follow the condition,
    contracts 1.6 "Changed by decision D-48"); every row's facts without one. NoRowKept when nothing is kept."""
    from semlab.ui.rows import clean_where
    w = clean_where(where)
    with _kept(w, name):
        return ws.collection_facts(cid, carearea=area, features="union", cancel=ctx.cancelled,
                                   progress=progress, **({"where": w} if w else {}))


def prepare_training(ctx: Any, ws: Any, cache: TableCache, tem_cache: Any, sem_key: int, carearea: Optional[str],
                     tem_id: Optional[int], whole: bool = True, where: Any = None) -> Optional[Prepared]:
    """What the Model tab trains on (`_prepare_training`) under the scope's Rows condition `where` (D-48,
    {column: values}): one path with a condition or without. A collection's facts are those of the kept rows
    (`collection_facts(where=)`) and the dies-with-TEM load takes the same condition with them; a single csv (or no
    TEM dataset) is the whole table of the kept rows, `prepare_table(where=)`, which the other tabs share. No row
    kept raises `NoRowKept`."""
    return _prepare_training(ctx, ws, cache, tem_cache, sem_key, carearea, tem_id, whole, where=where)


def _prepare_training(ctx: Any, ws: Any, cache: TableCache, tem_cache: Any, sem_key: int, carearea: Optional[str],
                      tem_id: Optional[int], whole: bool = True, where: Any = None) -> Optional[Prepared]:
    """Thread job: what the Model tab trains on (W3-ui-few-dies; contracts 1.8 "A few dies of many large
    csv"). For a collection with a TEM dataset, the members' rows of the TEM dataset's dies only
    (`load_sem_collection(dies=)`): the feature list, the groups and the grids are decided on the whole
    members by the loader, so the modelling tables are the ones of the whole load. The wafers and the
    csv of each come from the members' summaries, so Training dies lists the wafers without TEM too.
    `few` is True on such a table; `few_notes` says in the owner's words what was read whole.

    The whole table (`prepare_table`, shared with the other tabs) for a single csv, without a TEM
    dataset, when no die with TEM has a SEM row, or when the loader had to read every row (that table
    is then kept under the whole key too, so it is held once).

    `whole=False` (the Alignment tab, W3-ui-align-large): None instead of the whole table when there is no
    die with TEM (or no SEM row on one); the caller reads the collection's facts instead.

    `where` (D-48): the scope's Rows condition; the facts are `collection_facts(where=)` and the load takes the
    same condition (one path, with or without one)."""
    from semlab.ui.rows import clean_where, where_key
    w = clean_where(where)
    cid = collection_id(sem_key)
    if cid is None or tem_id is None:
        return prepare_table(ctx, ws, cache, sem_key, carearea, where=w) if whole else None
    dies = tem_dies(tem_cache.get(ws, int(tem_id), sem_key))
    if not len(dies):
        return prepare_table(ctx, ws, cache, sem_key, carearea, where=w) if whole else None
    key = (int(sem_key), carearea, "dies", int(tem_id), dies_digest(dies)) + ((("where", where_key(w)),) if w else ())

    class _NoRow(Exception):
        pass

    def build() -> Prepared:
        from semlab.data import WorkspaceError
        name, n = _collection_name(ws, cid)
        cas = list(ws.collection_careareas(cid)) or [""]
        area = carearea if carearea in cas else cas[0]
        ctx.progress(0.0, "Reading the facts of %d csv" % n)
        # E-279 (contracts 1.6 / 1.8 "A load given the facts keeps the dies' rows only"): with the collection's
        # facts the load keeps the dies' rows always, also where members without TEM widen the grid
        # (sample_data), and the tables take the features, groups and positions from the facts. D-48: the facts
        # of the rows the scope's condition keeps, and the load under the same condition
        facts = collection_facts_in_scope(ctx, ws, cid, area, w, name, progress=lambda f, m="": ctx.progress(
            0.3 * (f or 0.0), m or "Reading the facts of %d csv" % n))
        ctx.check()
        ctx.progress(0.3, "Reading the dies with TEM of %d csv" % n)
        more = {"where": w} if w else {}
        try:
            table = ws.load_sem_collection(cid, features="union", cancel=ctx.cancelled, carearea=area, dies=dies,
                                           facts=facts,
                                           progress=lambda f, m="": ctx.progress(
                                               0.3 + 0.5 * (f or 0.0), m or "Reading the dies with TEM of %d csv" % n),
                                           **more)
        except WorkspaceError as exc:
            if "on the dies given" in str(exc):        # no csv has a row on a die with TEM
                raise _NoRow()
            if w:          # the condition left no row (contracts 1.6: WorkspaceError)
                raise NoRowKept("No row of %s with TEM is kept by %s." % (name, _words(w)))
            raise
        notes = [x for x in (table.warnings or []) if is_few_dies_note(x)]
        table.warnings = [x for x in (table.warnings or []) if not is_few_dies_note(x)]
        prep = _prepared_of(ctx, ws, sem_key, carearea, name, table, table.df, list(table.features), area,
                            facts=facts)
        prep.few_notes = [few_dies_words(x) for x in notes]
        prep.where = w
        if any(_ALL_ROWS in x for x in notes):
            cache.put(table_key(sem_key, carearea, w), prep)   # it is the whole table: other tabs take it as it is
            return prep
        prep.few = True
        prep.wafers, prep.wafer_source = _member_wafers(ws, prep.sources, n,
                                                        str(getattr(facts, "wafer_by", "") or
                                                            collection_wafer_by(ws, cid)))
        return prep

    try:
        cache.follow_names(ws)
        return cache.get_or_build(key, build, ctx)
    except _NoRow:
        if w:
            # the condition left no row on a die with TEM: said, when the dies have rows without it
            if _prepare_training(ctx, ws, cache, tem_cache, sem_key, carearea, tem_id, False) is not None:
                raise NoRowKept("The rows kept by %s hold no die with TEM." % _words(w))
        return prepare_table(ctx, ws, cache, sem_key, carearea, where=w) if whole else None


# ---------------------------------------------------------------- the Alignment tab on a collection (W3-ui-align-large)

class FactsPrepared(object):
    """The Alignment tab's table of a collection (W3-ui-align-large; contracts 1.8 "Alignment on a collection
    reads the grid and its chance level from the facts and the values from the dies with TEM"). It answers
    what the tab reads of a Prepared:

    - from the collection's facts (`Workspace.collection_facts`, no csv row held): `features` (facts.filled),
      `groups`, `group_of`, `pitch`, `dies` (every die), `wafers`, `wafer_source`, `n_site_rows`,
      `sites_per_die`, `rows_per_site`, `sources`, `warnings`;
    - `df`: the rows of the TEM dataset's dies only (prepare_training's `dies=` table, shared with the Model
      tab; empty without a TEM dataset or a die with TEM);
    - `grid(feature)`: `facts.feature_grid(df, feature)`: the points of the dies with TEM on the grid of every
      die, so the search, its chance level and the suggestions equal those on every row;
    - `die_points(ws, die, feature)`: one die's points read when that die is shown (`collection_die_rows`).

    A typed tolerance is not in the facts: the tab asks `prepare_table` (every row) for it."""

    few = True

    def __init__(self, sem_key: int, carearea: Optional[str], area: Any, name: str, facts: Any, df: Any) -> None:
        self.dataset_id = sem_key
        self.carearea = carearea
        self.area = area
        self.collection = collection_id(sem_key)
        self.name = name
        self.facts = facts
        self.df = df
        self.table = None
        self.few_notes = []           # type: List[str]
        self.member_info = []         # type: List[Dict[str, Any]]
        self.sources = [(int(i), str(n)) for i, n in (facts.sources or [])]
        self.warnings = list(facts.warnings or [])
        self.features = list(facts.filled)
        self.groups = list(facts.groups)
        self.pitch = facts.pitch
        self.group_of = {}            # type: Dict[str, Any]
        for g in self.groups:
            for f in g.features:
                self.group_of[f] = g
        d = facts.dies
        self.dies = [(str(a), str(b), int(c), int(e)) for a, b, c, e in
                     d[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].itertuples(index=False)]
        self.wafers = []              # type: List[Tuple[str, str]]
        self.wafer_source = {}        # type: Dict[Tuple[str, str], Tuple[int, str]]
        has_src = "SOURCEID" in d.columns and "SOURCE" in d.columns
        rows = d[["LOTID", "WAFERID"] + (["SOURCEID", "SOURCE"] if has_src else [])].drop_duplicates(
            ["LOTID", "WAFERID"])
        for r in rows.itertuples(index=False):
            w = (str(r[0]), str(r[1]))
            self.wafers.append(w)
            if has_src:
                self.wafer_source[w] = (int(r[2]), str(r[3]))
        self.n_site_rows = int(facts.n_site_rows or 0)
        self.sites_per_die = max(1, int(round(self.n_site_rows / float(max(1, len(self.dies)))))) \
            if self.n_site_rows else 1
        self.rows_per_site = int(facts.n_rows) / float(self.n_site_rows) if self.n_site_rows else 1.0
        self.wafer_by = str(getattr(facts, "wafer_by", "") or "ids")      # set again by prepare_alignment
        self.csv_wafers = {}          # type: Dict[Tuple[str, str], Tuple[str, str]]
        self.where = {}               # type: Dict[str, List[str]]   the scope's Rows condition (D-48), as the facts'
        self._grids = {}              # type: Dict[str, Tuple[Any, Any]]
        self._lock = threading.Lock()

    def grid(self, feature: str, tol_x: Optional[float] = None, tol_y: Optional[float] = None) -> Tuple[Any, Any]:
        """(points of the dies with TEM with ROW and COL, the grid of every die) of `feature`. Thread side."""
        if tol_x is not None or tol_y is not None:
            raise ValueError("A typed tolerance needs every row of the collection (prepare_table).")
        with self._lock:
            hit = self._grids.get(feature)
        if hit is not None:
            return hit
        out = self.facts.feature_grid(self.df, feature)
        with self._lock:
            if len(self._grids) > 64:
                self._grids.clear()
            self._grids[feature] = out
        return out

    def die_points(self, ws: Any, die: Any, feature: str) -> Any:
        """The points of one die (any die of the collection, with or without TEM) as `grid` labels them, read
        from the members' table caches when the die is shown (0.07 s at 20 csv of 238,000 rows). Thread side."""
        import pandas as pd
        d = tuple(die)
        if self.df is not None and len(self.df):
            pts, _ = self.grid(feature)
            mine = pts.loc[(pts["LOTID"] == d[0]) & (pts["WAFERID"] == d[1]) & (pts["XINDEX"] == d[2])
                           & (pts["YINDEX"] == d[3])]
            if len(mine):
                return pts
        rows = ws.collection_die_rows(int(self.collection), pd.DataFrame([list(d)], columns=["LOTID", "WAFERID",
                                                                                             "XINDEX", "YINDEX"]),
                                      carearea=self.area, features="union", facts=self.facts,
                                      **({"where": self.where} if self.where else {}))
        return self.facts.feature_grid(rows, feature)[0]


def _holds_any(dies: Any, tem: Any) -> bool:
    """Whether a die of `tem` (LOTID, WAFERID, XINDEX, YINDEX) is among the collection's `dies`: without one
    the `dies=` load would read every member to find no row (2 s on 20 csv of 238,000 rows)."""
    keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
    if not len(dies) or not len(tem):
        return False
    a = set((str(l), str(w), int(x), int(y)) for l, w, x, y in dies[keys].itertuples(index=False))
    return any((str(l), str(w), int(x), int(y)) in a for l, w, x, y in tem[keys].itertuples(index=False))


def prepare_alignment(ctx: Any, ws: Any, cache: TableCache, tem_cache: Any, sem_key: int, carearea: Optional[str],
                      tem_id: Optional[int], tolerance: bool = False, where: Any = None) -> Any:
    """Thread job: the Alignment tab's table (W3-ui-align-large). A collection without a typed tolerance: a
    FactsPrepared (the collection's facts and the rows of the TEM dataset's dies, never every row). A single
    csv, or a typed tolerance: the whole table (`prepare_table`), as before. `where` (D-48): the scope's Rows
    condition; the facts, the dies' rows and every search on them are those of the kept rows."""
    from semlab.ui.rows import clean_where
    w = clean_where(where)
    cid = collection_id(sem_key)
    if cid is None or tolerance:
        return prepare_table(ctx, ws, cache, sem_key, carearea, where=w)
    name, n = _collection_name(ws, cid)
    cas = list(ws.collection_careareas(cid)) or [""]
    area = carearea if carearea in cas else cas[0]
    ctx.progress(0.0, "Reading the facts of %d csv" % n)
    facts = collection_facts_in_scope(ctx, ws, cid, area, w, name, progress=lambda f, m="": ctx.progress(
        0.6 * (f or 0.0), m or "Reading the facts of %d csv" % n))
    ctx.check()
    df = None
    if tem_id is not None and _holds_any(facts.dies, tem_dies(tem_cache.get(ws, int(tem_id), sem_key))):
        ctx.progress(0.6, "Reading the dies with TEM of %d csv" % n)
        try:
            tp = prepare_training(ctx, ws, cache, tem_cache, sem_key, carearea, tem_id, whole=False, where=w)
        except NoRowKept:        # the kept rows hold no die with TEM: the facts alone, as without a TEM die
            tp = None
        if tp is not None:
            df = tp.df
    if df is None:
        import pandas as pd
        df = ws.collection_die_rows(cid, pd.DataFrame(columns=["LOTID", "WAFERID", "XINDEX", "YINDEX"]),
                                    carearea=area, features="union", facts=facts, **({"where": w} if w else {}))
    fp = FactsPrepared(sem_key, carearea, area, name, facts, df)
    fp.where = w
    fp.wafer_by = str(getattr(facts, "wafer_by", "") or collection_wafer_by(ws, cid))
    fp.csv_wafers = csv_wafer_map(ws, fp.sources, fp.wafer_by)
    return fp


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


def tem_side(sem_key: Any) -> Tuple[str, Optional[int]]:
    """The SEM side TEM is matched to for a context value (contracts 1.8, "TEM finds its wafers through
    `Workspace.tem_for`"): ("collection", id), ("dataset", id), or ("raw", None) without SEM data."""
    if sem_key is None:
        return ("raw", None)
    cid = collection_id(sem_key)
    if cid is not None:
        return ("collection", int(cid))
    return ("dataset", int(sem_key))


def tem_for_side(ws: Any, tem_id: int, sem_key: Any) -> Any:
    """`Workspace.tem_for` of the side of `sem_key`: the TEM long form with LOTID and WAFERID as that SEM
    data spells them, the rows that match nothing left out (`attrs["unmatched"]`). [thread]"""
    kind, sid = tem_side(sem_key)
    if kind == "collection":
        return ws.tem_for(int(tem_id), collection_id=sid)
    if kind == "dataset":
        return ws.tem_for(int(tem_id), dataset_id=sid)
    return ws.tem_values(int(tem_id))


def tem_match_job(ctx: Any, ws: Any, tem_cache: Any, sem_key: Any, tem_id: int) -> Dict[str, Any]:
    """Thread job: how the TEM dataset matches the SEM data at hand (`tem_for` through the cache): the dies
    matched, and `attrs["unmatched"]` as it is, for the line under the context bar (W5-ui-wafer-by)."""
    t = tem_cache.get(ws, int(tem_id), sem_key)
    names = ws.tem_datasets()
    hit = names.loc[names["id"] == int(tem_id)]
    n = int(len(t[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates())) if len(t) else 0
    return {"sem_key": sem_key, "tem_id": tem_id, "tem_name": str(hit["name"].iloc[0]) if len(hit) else str(tem_id),
            "n_matched": n, "unmatched": list(t.attrs.get("unmatched") or []),
            "collection": collection_id(sem_key) is not None}


class TemCache(object):
    """The TEM long frames by (dataset id, SEM side): `get(ws, tem_id, sem_key)` is `Workspace.tem_for` of
    that side (W5-ui-wafer-by: every TEM read that is joined to SEM rows goes through it; the raw
    `tem_values` only without SEM data). Dropped when a TEM dataset is written (`drop(tem_id)`) and, for
    every side, when the SEM datasets or a collection change (`drop_sides`)."""

    def __init__(self) -> None:
        self._d = {}      # type: Dict[Tuple[int, Tuple[str, Optional[int]]], Any]
        self._lock = threading.Lock()

    def get(self, ws: Any, tem_id: int, sem_key: Any = None) -> Any:
        key = (int(tem_id), tem_side(sem_key))
        with self._lock:
            hit = self._d.get(key)
        if hit is not None:
            return hit
        t = tem_for_side(ws, int(tem_id), sem_key)
        with self._lock:
            self._d[key] = t
        return t

    def drop(self, tem_id: Optional[int] = None) -> None:
        with self._lock:
            if tem_id is None:
                self._d.clear()
            else:
                for k in [k for k in self._d if k[0] == int(tem_id)]:
                    self._d.pop(k, None)

    def drop_sides(self) -> None:
        """A SEM dataset, a collection's members or its wafer rule changed: every matched frame goes (the raw
        ones stay)."""
        with self._lock:
            for k in [k for k in self._d if k[1][0] != "raw"]:
                self._d.pop(k, None)
