# Contracts: the public API of `data`, `ml`, `plot` and `runtime`

`builder-ui` codes against this file before the other packages exist, so a name, an argument or a return
type here is not a suggestion. A builder who finds a signature here that cannot work writes it under
`## Requests` in the handoff (`- to main: ...`) and implements the nearest thing that keeps the call
shape, rather than changing it silently. Everything not listed here is private to its package.

Conventions for every package:

- Python 3.8: `typing.Optional`, `List`, `Dict`, `Tuple` (no `list[int]`, no `X | Y`), `dataclasses`.
- A function marked **[thread]** may run in a worker thread. **[process]** means it is also a
  module-level function whose arguments and result pickle, safe for the process pool. **[tk]** means
  the Tk thread only. A function with no mark is cheap and pure (under 5 ms on realistic input).
- `cancel: Optional[Callable[[], bool]] = None` and `progress: Optional[Callable[[float, str], None]] =
  None`: when `cancel` returns true the function raises its package's `Cancelled`; `progress` gets a
  fraction in 0..1 and a short message, at most about 20 times a second.
- Empty input gives an empty result of the documented type (an empty DataFrame keeps its columns),
  never `None` and never an exception, unless a line says otherwise.
- The canonical column names are in `architecture.md` section 1.

---

## 1. `semlab.data`

Everything below is importable from `semlab.data` (re-exported in its `__init__`).

### 1.1 Errors

```python
class DataError(Exception): ...            # base; str(e) is a message fit to show the user
class SemCsvError(DataError): ...          # not a usable SEM csv (says which required column is missing)
class TemCsvError(DataError): ...          # mapping does not fit the file
class WorkspaceError(DataError): ...       # database missing, locked beyond the timeout, bad id
class AlignmentError(DataError): ...       # bad arguments to the alignment functions
class Cancelled(Exception): ...            # raised when cancel() returned true
```

### 1.2 Column roles and the SEM csv

```python
@dataclass
class ColumnRoles:
    x: str                         # source column used as WAFERXREL        (required)
    y: str                         # ... WAFERYREL                          (required)
    xindex: str                    # ... XINDEX                             (required)
    yindex: str                    # ... YINDEX                             (required)
    lot: Optional[str] = None      # LOTID      (absent: every row gets "")
    wafer: Optional[str] = None    # WAFERID    (absent: "")
    site: Optional[str] = None     # SITE       (absent: -1)
    radius: Optional[str] = None   # WAFERRADIUS
    relativeid: Optional[str] = None
    carearea: Optional[str] = None # CAREAREA   (absent: "")
    features: List[str] = field(default_factory=list)   # source names of the feature columns
    meta: List[str] = field(default_factory=list)       # other columns, kept as they are
    def to_json(self) -> str: ...
    @staticmethod
    def from_json(text: str) -> "ColumnRoles": ...

def detect_roles(columns: Sequence[str], sample: Optional[pd.DataFrame] = None) -> ColumnRoles
```
`detect_roles` matches the key names without regard to case and surrounding blanks. Every other column
is proposed as a feature when no `sample` is given, or when at least half of its non-blank cells in
`sample` read as numbers; else it is proposed as `meta`. The proposal is what `sniff_csv` shows;
`load_sem_csv` decides (D-33, below). Raises `SemCsvError` naming the missing ones when `x`, `y`, `xindex`
or `yindex` cannot be found.

```python
@dataclass
class CsvSniff:
    path: str
    kind: str                      # 'sem_csv' | 'tem_csv' | 'other_csv'
    columns: List[str]
    delimiter: str                 # ',' ';' or '\t'
    roles: Optional[ColumnRoles]   # for 'sem_csv'
    preview: pd.DataFrame          # the first n_rows as read (strings not converted)
    reason: str                    # one line: why this kind

def sniff_csv(path: str, n_rows: int = 50) -> CsvSniff                      # [thread]
```
Reads the header and at most `n_rows` lines, never the whole file. A file is `sem_csv` when
`WAFERXREL`, `WAFERYREL`, `XINDEX` and `YINDEX` are all in its header (any case). It is `tem_csv` when it
is not a SEM csv and `sniff_tem_csv` finds a die and at least one numeric value column. Otherwise
`other_csv`. A file that cannot be read gives kind `other_csv` with the error in `reason`.

```python
@dataclass
class SemTable:
    path: str
    df: pd.DataFrame               # canonical key columns + feature columns + meta columns
    roles: ColumnRoles
    features: List[str]            # feature column names as they stand in df (source names)
    careareas: List[str]           # sorted distinct CAREAREA values ([""] when there is none)
    n_dropped_rows: int            # rows without a usable XINDEX/YINDEX or position
    warnings: List[str]

def load_sem_csv(path: str, roles: Optional[ColumnRoles] = None,
                 missing_values: Sequence[float] = (-999.0,),
                 cancel=None, progress=None) -> SemTable                    # [thread] [process]
```
- Key columns are renamed to the canonical names and typed as in `architecture.md`. `LOTID`, `WAFERID`
  and `CAREAREA` are stripped strings.
- In every feature column a value equal to one of `missing_values` (within `1e-9`) becomes `NaN`.
  Feature columns are float64. A feature column that is `NaN` in every row stays in `df` and is named
  in `warnings`.
- A row whose `XINDEX`, `YINDEX`, `WAFERXREL` or `WAFERYREL` is missing or not a number is dropped and
  counted. The order of the remaining rows is the file's order; the index is a fresh `RangeIndex`.
- Reads in chunks of 50,000 rows so `cancel` and `progress` work on a large file.
- Raises `SemCsvError` when the file has no usable row or no feature column.
- **Feature or column of the file (decision D-33, main's; W3-data-text-majority as built).**
  `detect_roles` and `sniff_csv` only propose: a column that is not a key is proposed as a feature
  when at least half of its non-blank cells in the sample read as numbers, else as `meta`.
  `load_sem_csv` decides. Without `roles`, the roles are proposed from the first 500 rows and
  decided over the whole file: among a column's filled cells (not empty, not one of
  `missing_values`, not a pandas NA word such as `NA`, `N/A`, `nan`) the column is a feature when
  at least half read as numbers (after the normalisation of 1.4), else it is a metadata column kept
  with its cells; a column with no filled cell is a feature. Where the whole file differs from the
  proposal, `warnings` says so ("Column X holds text in n of m filled cells (data row r: 'v'): it
  is a column of the file, not a feature." or "Column X reads as numbers in n of m filled cells: it
  is a feature.") and `SemTable.roles` holds the decided roles. With `roles`, the roles are kept as
  given. In every feature column a cell holding text (a boolean counts as text) is `NaN`, and
  `warnings` names it once per feature: "Feature X: n cells hold text (data row r: 'v'); they are
  read as missing." One `ERR` written by a tool does not remove a feature.
- **A role set by hand is never changed by the load (D-33).** `Workspace.load_sem` passes the stored
  roles when the user set them (`set_sem_roles`, `set_file_kind` with roles; stored as
  `roles_source = 'user'`) and none when the scan proposed them (`'scan'`); it then stores the roles
  the load decided. A dataset stored before workspace schema "5" counts as set by the user unless
  its roles equal the scan's proposal for the file. This is how the user keeps a code column of
  digits (`0500`) as a column of the file. Workspace schema "5", `LOADER_VERSION` "6".
- Accepted as built (2026-12-14): `df` always holds `RELATIVEID` (NaN when the csv has none) and
  `WAFERRADIUS` (computed as `hypot(WAFERXREL, WAFERYREL)`, with a warning, when absent); a feature or
  metadata column whose name equals a canonical or derived name (`XLOCAL`, `ROW`, `value`, `TEM`...) is
  dropped with a warning. Also public: `load_sem_cached`, `clear_table_cache`, `Workspace.tables_dir`,
  `Workspace.thumbs_dir` (the folder to give `make_thumbnail`), `Workspace.alignment_rows(tem_id,
  sem_id)` (spec, score and source of each stored alignment); `load_tem_csv` and `Workspace.tem_values`
  set `attrs["structures"]` beside `attrs["warnings"]`.

**Names that differ from the defaults (decision D-15; the owner, 2026-12-14).** Nothing downstream
depends on what a feature is called: every numeric column that is not a key column is a feature. What
must be told to the program is (a) which column is which key when the headers differ, and (b) that
two csv files of one project call the same feature by different names. Both are stored once for the
project and applied to every csv, so alignment, models and prediction work unchanged.

```python
@dataclass
class NameMap:
    key_aliases: Dict[str, List[str]] = field(default_factory=dict)
        # role ('x','y','xindex','yindex','lot','wafer','site','radius','relativeid','carearea')
        # -> other header names that mean it, e.g. {'x': ['X_REL'], 'xindex': ['DIE_X']}
    feature_rules: List[Tuple[str, str]] = field(default_factory=list)
        # (regular expression, replacement), applied in order with re.sub to each source feature name
    feature_aliases: Dict[str, str] = field(default_factory=dict)
        # name after the rules -> the name used in the project (exact match, after the rules)
    def to_json(self) -> str: ...
    @staticmethod
    def from_json(text: str) -> "NameMap": ...

def detect_roles(columns, sample=None, names: Optional[NameMap] = None) -> ColumnRoles
def sniff_csv(path, n_rows=50, names: Optional[NameMap] = None) -> CsvSniff
def load_sem_csv(path, roles=None, missing_values=(-999.0,), cancel=None, progress=None,
                 names: Optional[NameMap] = None) -> SemTable
def rename_features(source: Sequence[str], names: Optional[NameMap]) -> Dict[str, str]   # source -> project name
def preview_names(columns: Sequence[str], names: NameMap,
                  sample: Optional[pd.DataFrame] = None) -> pd.DataFrame
    # column, role ('' for none), project_name, note ('alias', 'rule 2', 'collision with <column>', '')
```
- Key names are matched without regard to case and blanks, against the canonical name and then the
  aliases of each role. A csv is `sem_csv` when the four required roles are found either way.
- `SemTable.features` and the feature columns of `df` carry the **project names**;
  `SemTable.source_names: Dict[str, str]` (project name to source name) keeps what the file said, and
  `ColumnRoles.features` stays the source names.
- Two source columns that end on the same project name raise `SemCsvError` naming both; a bad regular
  expression raises `DataError` naming the rule. A rule or alias that matches nothing is not an error.
- `rename_features` is what any caller uses to say what a file's feature will be called, without
  loading it. With `names=None` every function behaves as before.
- The table cache key includes the name map's hash, so changing the map never serves a stale table.

### 1.3 Features, care areas, positions

```python
def expand_careareas(df: pd.DataFrame, features: Sequence[str], mode: str = "filter",
                     carearea: Optional[str] = None) -> Tuple[pd.DataFrame, List[str]]   # [thread]
```
- `mode="filter"`: keep the rows whose `CAREAREA == carearea`; the feature names are unchanged.
  `carearea=None` with a single care area in `df` means that one; with several it raises `DataError`.
- `mode="pivot"`: every feature becomes one column per care area, named `"<feature>@<carearea>"`,
  holding the feature's value on the rows of that care area and `NaN` elsewhere. Rows are not merged
  here: positions are matched later through the position grid. With one care area the names are left
  unchanged.
- `mode="ignore"`: `df` and the names unchanged.
- Returns the frame and the feature column names to use from here on.
- **One care area at a time for alignment and training (decision D-27; the owner, 2026-12-14: "for
  alignment or model training the data must be filtered by CAREAREA beforehand, because it stands
  for a different landing energy, which measures different positions; they must not be mixed").**
  - The alignment search, `build_model_table`, `build_die_table`, `build_predict_table` and
    `tem_coverage` are only ever given a frame of one care area (`mode="filter"`). Each of them
    raises `DataError` naming the care areas when its frame holds more than one distinct `CAREAREA`
    value: the rule is held by the functions, not by the caller's good behaviour.
  - `mode="pivot"` stays in the package for a side-by-side look in the Features tab only; nothing
    that aligns, trains or predicts may be fed a pivoted frame (the `@` names are refused the same
    way).
  - A stored alignment belongs to a care area. Every alignment method of the workspace takes
    `carearea: str` and it is part of the key: `save_alignment`, `delete_alignment`, `alignments`,
    `alignment_rows`, `save_project_alignment`, `delete_project_alignment`, `project_alignments`,
    `project_alignment_rows`, `collection_alignments`. An alignment found on one landing energy is
    never offered, inherited or resolved for another, also not as "similar features". A csv with no
    `CAREAREA` column has the one care area `""`.
  - Migration: an alignment stored before this takes the care area of its csv when that csv has
    exactly one; otherwise it is kept under the care area `"?"`, listed by `alignment_rows` so the
    UI can say "stored before care areas were kept apart: align again", and never resolved.
  - `tem_coverage(..., carearea=)`: a TEM die is matched when the csv has rows of that die **in
    that care area**; the note otherwise reads "die (3, -1) was not measured in LE500".
  - In a collection the care areas are the union over the members; a member without the chosen
    one gives no rows and is named in `warnings`.
  - **A care area is usually a number (the owner, 2026-12-14; decision D-29).** It stays text in
    `df` (it is a label, never a quantity), but one care area must have one spelling in every csv,
    or the same landing energy splits in two across the files of a collection and an alignment
    stored for `1` is not found for `1.0`. Measured by main on the loader as built: `1` reads `'1'`,
    `1.0` reads `'1.0'`, `01` reads `'01'`, `5e2` reads `'5e2'`, and the list sorts as text
    (`'1000', '2000', '500'`). So:
    - a `CAREAREA` cell that reads as a whole number is stored as that integer's text: `1`, `1.0`,
      `01`, ` 1 `, `1e0` and a Unicode-minus or full-width form of them are all `'1'`; a number that
      is not whole keeps its shortest text (`'1.5'`); a text that is no number is kept stripped
      (`'LE500'`); an empty cell is `''`, shown as "(blank)", and a csv that has both blank and
      named care areas says so in `warnings` with the row count;
    - `SemTable.careareas`, the workspace's lists and every UI list are in natural order: numbers
      by value (`500, 1000, 2000`), then texts;
    - the same reading is applied to the care area given to `expand_careareas`, to the alignment
      keys and to a stored model's care area, so `1`, `"1"` and `1.0` from a caller find the same
      rows (`normalize_carearea(value) -> str`, public).
  - `LOTID` and `WAFERID` are text as well and a wafer written `3` in the SEM csv and `3.0` or `03`
    in the TEM file is the same wafer to the owner: a lot or wafer cell that reads as a whole number
    with only zeros after the point drops the `.0` (`'3.0'` is `'3'`), in SEM and TEM alike; leading
    zeros are kept as written, and where a TEM wafer finds no csv under its exact text,
    `tem_coverage` matches it to the wafer that is numerically equal when exactly one is, with the
    note "TEM wafer '03' taken as csv wafer '3'". No match by number is made silently or when two
    wafers could be meant.

```python
@dataclass
class LocationGroup:
    key: str            # "G" + first 10 hex of sha1 of "\n".join(sorted(features)); stable across runs
    name: str           # "G1", "G2", ... ordered by the number of features, largest first
    features: List[str] # the features measured at the group's positions (decision D-35)
    notes: List[str]    # one sentence per feature and csv whose cells are empty at some of the group's rows
    n_rows: int         # rows where the group is measured
    positions_per_die: int   # median number of distinct positions of the group in a die
    kind: str           # 'series' when positions_per_die >= 2, else 'single'

def location_groups(df: pd.DataFrame, features: Sequence[str]) -> List[LocationGroup]   # [thread]
```
"Different features can have different physical locations" is exactly this: one group is one set of
locations, and it is aligned to TEM as a unit. A feature with no valid row is in no group.

**A group says where a feature is measured, not which of its cells happen to be filled (decision
D-35).** Until W3-data-group-missing two features shared a group only when filled on exactly the same
rows, so five `ERR` cells in one csv of eight took GLR_BSW_L0 out of the structure group: the group key
changed, the stored alignment no longer covered it, it entered the training table as its site's mean,
and LOWO gave it 0.177 for a true 0.8 (qa, acceptance E22). The rule now:

- Inside one csv, features filled on the same rows form a bucket. Buckets are taken from the largest
  down, and one joins the first group whose rows (the union of its members' rows) it covers on at
  least `GROUP_SHARE = 0.9`, with at most `1 - GROUP_SHARE` of its own rows outside them, while every
  member keeps `GROUP_SHARE` of the grown union.
- The guard: a bucket does not join when the rows it lacks or adds are filled by features measured
  apart from it. Without it a column filled on every row (a code column read as a feature) would take
  the structure group over, since the structure features cover 90.6 % of its rows on `per_wafer_edge`.
- A collection compares the per-csv groups member by member (D-25): a collection where one csv has the
  holes gives the same groups, key and feature order as the collection without them.
- The group's rows are the union of its features' rows, so its key, rows, grid and `place_label()` are
  those without the holes, and a stored alignment applies.
- A feature's empty cells there are missing values in the tables, said once per feature and csv in
  `notes`, which the three table builders copy into `report["warnings"]`: "GLR_BSW_L0 in LOT01_W03 has
  no value at 5 of 30,000 positions of its group (first: LOT01 W03, die (-2,-4), data row 4); they are
  read as missing."
- The cost, accepted: a feature measured by design at a strict part of the positions stays a group of
  its own at 50 % (every second structure) and at 17 of 20, but joins at 18 or 19 of 20 with its
  missing position in every die; the warning says so. Telling a design from scattered holes (the same
  cell missing in most dies) is not built in version 1.
- Checked on 151 frames (every fixture and preset, each csv and "All", per care area): 141 give the
  groups they gave before; the 10 that differ are `bad_rows.csv` (its `ERR` cells in GLR_FSW_L0 no
  longer split it off) and `per_wafer_edge`. Groups are computed from the frame each time and never
  cached, so no cache version changes.

```python
@dataclass
class DiePitch:
    pitch_x: float      # change of WAFERXREL per step of XINDEX (0.0 when positions are die-relative)
    pitch_y: float
    die_relative: bool  # true when the positions carry no die pitch

def add_local_coords(df: pd.DataFrame, pitch: Optional[DiePitch] = None
                     ) -> Tuple[pd.DataFrame, DiePitch]                                  # [thread]
```
Adds `XLOCAL` and `YLOCAL`, the position inside the die, so that the same structure has the same local
position in every die. Method, per axis: (1) least-squares slope of `WAFERXREL` on `XINDEX` over all
rows; (2) `XLOCAL = WAFERXREL - slope * XINDEX`; (3) cluster `XLOCAL` with the automatic tolerance of
`position_grid`, refit the slope on `WAFERXREL - centre of its cluster`, and repeat (2) and (3) twice,
which removes the bias that dies with missing points put on the first slope. With one distinct `XINDEX`,
or when the slope moves a point by less than the tolerance over the whole index range, the slope is 0
and `die_relative` is true. Finally `XLOCAL` and `YLOCAL` are shifted so their minimum is 0. Pass `pitch`
to reuse a known one. An empty `df` returns the two columns empty and `DiePitch(0.0, 0.0, True)`.

```python
@dataclass
class PositionGrid:
    row_centers: np.ndarray     # YLOCAL of each row, ascending; ROW is the index into it
    col_centers: np.ndarray     # XLOCAL of each column, ascending; COL is the index into it
    tol_x: float
    tol_y: float
    cells: pd.DataFrame         # occupied cells: ROW, COL, XLOCAL, YLOCAL (cell centre), n_points
    @property
    def n_rows(self) -> int: ...
    @property
    def n_cols(self) -> int: ...
    def series_cells(self, axis: str, index: int) -> List[Tuple[int, int]]: ...

def position_grid(points: pd.DataFrame, tol_x: Optional[float] = None,
                  tol_y: Optional[float] = None) -> Tuple[pd.DataFrame, PositionGrid]   # [thread]
```
`points` needs `XLOCAL` and `YLOCAL` (any number of dies). Returns the points with `ROW` and `COL` added,
and the grid. Clustering is one-dimensional per axis: sort the distinct values, start a new cluster
where the gap to the previous value exceeds the tolerance, and take the mean as the centre.

Automatic tolerance (`None`), decided per axis from the gaps themselves, because a fixed share of the
span fails at both ends (2 % of an axis's own span splits a single column into one cluster per point;
2 % of the larger span, as first built, merges a line of 600 positions 0.015 apart into a few):

1. *Flat axis.* When the axis span is under 2 % of the larger of the two spans (or under `1e-9`), the
   axis is one cluster: the points differ only by jitter.
2. *Gap split.* Otherwise sort the gaps between consecutive distinct values. Measurement jitter makes
   many small gaps (inside a position) and position spacing makes larger ones (between positions).
   Find the largest ratio between two neighbouring gaps in that sorted list. The split is accepted
   when that ratio is at least 4, or at least 2 when the median gap above the split is at least 16
   times the median gap below it (measured by builder-data, W2b-data-600: on the line of 600 pooled
   over 50 dies the ratio at the true boundary is only about 2.6). The tolerance is the geometric
   mean of the two gaps on either side of the split. When die keys are present a split may not give
   more clusters than one die has points in one care area (otherwise a tiny gap between two
   near-equal jitter values splits every point); the next-best split is taken instead.
3. *No split.* When no split is accepted, every gap is of one kind. If values repeat exactly (fewer
   distinct values than half the points) or there is only one die, the gaps are spacings and the
   tolerance is half the smallest gap; otherwise the axis is one cluster.

Known limit, accepted: one die alone, measured in two care areas, on positions whose spacing is not
larger than the jitter between the two readings (the line of 600 at 0.015 with 0.005 jitter) cannot be
resolved from gaps and comes out as 1 by 1200. Pooled over dies or within one care area it is right.
The UI shows the grid it found and the tolerance field is there for that case.

The returned `tol_x`, `tol_y` are what was used, so the UI can show them and the user can override
them. This must give 20 by 30 and 1 by 600 on the two `real` layouts of `data-formats.md`, 2 by 6,
4 by 1 and 1 by 1 on the small geometry, with and without jitter, pooled over dies and for one die.
`series_cells("row", r)` is the occupied cells of row `r` ordered by `COL`; `series_cells("col", c)` the
occupied cells of column `c` ordered by `ROW`. An axis other than `"row"` or `"col"`, or an index out of
range, raises `AlignmentError`.

```python
def feature_points(df: pd.DataFrame, feature: str, lot: Optional[str] = None,
                   wafer: Optional[str] = None,
                   die: Optional[Tuple[int, int]] = None) -> pd.DataFrame                # [thread]
```
The rows where `feature` is valid, filtered, with the columns `LOTID, WAFERID, XINDEX, YINDEX, SITE,
CAREAREA, WAFERXREL, WAFERYREL` (plus `XLOCAL, YLOCAL, ROW, COL` when `df` has them) and `value`.

```python
def die_aggregate(df: pd.DataFrame, features: Sequence[str], how: str = "mean") -> pd.DataFrame   # [thread]
```
One row per die: `LOTID, WAFERID, XINDEX, YINDEX`, then per feature the aggregate over its valid rows
(`how` in `mean`, `median`, `std`, `min`, `max`, `count`). This is the merge of the `-999` rows into one
feature vector per die.

```python
def series_table(points: pd.DataFrame, grid: PositionGrid, axis: str, index: int) -> pd.DataFrame   # [thread]
```
`points` is the output of `position_grid` for one feature (it has `value`, `ROW`, `COL`). Returns one row
per die: `LOTID, WAFERID, XINDEX, YINDEX`, then one column per cell of `grid.series_cells(axis, index)`,
named `P0, P1, ...` in series order, holding the mean of the feature's values in that cell (`NaN` when
the die has none). This is what "plotting across structures" draws: one line per row of this table.

### 1.4 TEM

```python
@dataclass
class TemMapping:
    layout: str = "wide"                   # 'wide': one column per structure | 'long': structure + value columns
    die: Optional[str] = None              # one column holding the die ("3,-2", "X3Y-2", "(3,-2)", "3_-2", "3 -2")
    xindex: Optional[str] = None           # or two columns
    yindex: Optional[str] = None
    lot: Optional[str] = None              # column, or None
    wafer: Optional[str] = None
    default_lot: str = ""                  # used when there is no lot column
    default_wafer: str = ""
    structures: List[str] = field(default_factory=list)   # wide: the value columns, in order
    structure: Optional[str] = None        # long: the column of structure names
    value: Optional[str] = None            # long: the column of values
    def to_json(self) -> str: ...
    @staticmethod
    def from_json(text: str) -> "TemMapping": ...

@dataclass
class TemSniff:
    path: str
    columns: List[str]
    mapping: Optional[TemMapping]          # the guess; None when no die column is found
    preview: pd.DataFrame
    reason: str

def parse_die_label(text: object) -> Optional[Tuple[int, int]]
def format_die_label(x: int, y: int) -> str                                              # "(3, -1)"
def sniff_tem_csv(path: str, n_rows: int = 50) -> TemSniff                               # [thread]
def load_tem_csv(path: str, mapping: TemMapping) -> pd.DataFrame                         # [thread]
def tem_long_to_grid(values: pd.DataFrame, structures: Sequence[str]) -> pd.DataFrame
def tem_grid_to_long(grid: pd.DataFrame, structures: Sequence[str]) -> pd.DataFrame
```
- The long form is the only form the rest of the program sees: columns `LOTID, WAFERID, XINDEX, YINDEX,
  STRUCTURE, ORD, TEM`, one row per measured value, no `NaN` in `TEM`. `ORD` is the 0-based index of
  `STRUCTURE` in the dataset's structure order.
- Structure order: wide layout, the order of `mapping.structures`; long layout, natural order of the
  names (`T2` before `T10`), which the user can reorder in the UI.
- `parse_die_label` takes the first two signed integers in the text; `None` when there are not two.
  **Every usual way of writing a die is read (decision D-23; the owner: "(XINDEX, YINDEX)", or all
  of these forms).** Measured by main on 2026-12-14, all giving (3, -1): `(3, -1)`, `(3,-1)`,
  `( 3 , -1 )`, `3,-1`, `3 -1`, `3;-1`, `3/-1`, `3_-1`, `3|-1`, `X3Y-1`, `X3_Y-1`, `x=3 y=-1`,
  `[3, -1]`, `{3,-1}`, `(+3, -1)`, `(3.0, -1.0)`, `die 3 -1`, `D(3,-1)`; and two columns (die x, die
  y) through the mapping.
  - **The sign must survive any minus character.** Before the numbers are searched, the text is
    normalised: NFKC (full-width digits and signs become ASCII), and every dash that a spreadsheet or
    a word processor may put for a minus (U+2212 minus sign, U+2010 hyphen, U+2011, U+2012 figure
    dash, U+2013 en dash, U+2014 em dash, U+FE63, U+FF0D) becomes `-`. As built before this, `(3, −1)`
    with U+2212 was read as (3, 1): a wrong die with no message, which then matched another die's SEM.
  - A dash between the two numbers with no other separator (as built, W3-data-die-forms): a dash
    attached to the second number is its minus sign, so `3-1` and `3 -1` are (3, -1) and `-3-1` is
    (-3, -1); a dash with a space after it is a separator, so `3 - 1` and `3- 1` are (3, 1). Such a
    die column is ambiguous to a reader, so the sniff's `reason` names how it is read
    (`'3-1' is read as (3, -1)`), and the mapping dialog shows that reason.
  - The form the product writes and shows is `(x, y)`:
    `format_die_label(x: int, y: int) -> str` (`"(3, -1)"`), exported from `semlab.data`, used by
    every label, export and the TEM editor; `parse_die_label(format_die_label(x, y)) == (x, y)`.
    The fixtures keep writing several styles on purpose.
  - The normalisation is not only for the die label. One reader, `schema.to_float`, takes every
    number written as text in `load_sem_csv` (keys and features), `load_tem_csv` (die x / die y and
    values), `tem_grid_to_long` (the editor grid and paste) and `Workspace.create_tem_dataset` /
    `replace_tem_values`; a cell that does not read and holds a non-ASCII character is normalised
    (`schema.normalize_number_text`) and read again, so U+2212 and full-width signs are a minus
    there too. ASCII text and numeric columns take the path they took before. Before this a SEM row
    whose XINDEX was written with U+2212 was dropped with a warning, and a price column written
    `U+2212 2.50` would have been guessed as the die column.
  - Accepted as left: no field of the cached table changed, so `LOADER_VERSION` stays "2"; a SEM csv
    with a Unicode minus that was loaded before this change keeps its cached result until the file
    changes or the cache is cleared. No workspace with real data exists yet; the bump goes with the
    next change that needs one.
  **A column of decimal numbers is not guessed as the die column** (found by qa, W2-fixtures: a
  price column `2.50` parsed as die (2, 50)): `sniff_tem_csv` guesses `die` by content only for a
  column that is not of numeric dtype and in which no value parses as a single float (`"2.50"`,
  `"-3.0"`, `"1e3"`). A column *named* `die`, or mapped as the die column by the user, is still read
  with `parse_die_label` as it is, so `"2.5"` there is die (2, 5).
- `sniff_tem_csv` guesses: a column named `die` (any case) or whose values all parse as a die label is
  `die`; columns named like `XINDEX`/`YINDEX` (`x`, `diex`, `die_x`, `xindex`...) are the pair; columns
  named `lot`/`lotid`, `wafer`/`waferid` are those; a file with a column named `structure` (or `site`,
  `name`) and one named `value` (or `tem`, `cd`) is long; otherwise every remaining numeric column is a
  structure, in file order.
- `load_tem_csv` raises `TemCsvError` when a mapped column is not in the file, when no row has a
  readable die, or when no value is numeric. Cells that are empty or `-999` are skipped. A die listed
  twice keeps the mean of its values per structure and the fact is not silent: the frame's
  `attrs["warnings"]` lists such dies.
- The grid form is for the editor: one row per die (`LOTID, WAFERID, XINDEX, YINDEX`), one column per
  structure, `NaN` where there is no value. The two conversions are inverses on the measured values.

### 1.5 Alignment

```python
@dataclass(frozen=True)
class AlignmentSpec:
    kind: str = "series"       # 'series' | 'die'
    axis: str = "row"          # 'row' | 'col'            (series only)
    index: int = 0             # which row or column of the grid
    reverse: bool = False      # TEM order reversed before pairing
    offset: int = 0            # TEM element i pairs with SEM series position i + offset
    def label(self) -> str: ...            # e.g. "Row 2, reversed, offset +1" / "One value per die"
    def to_json(self) -> str: ...
    @staticmethod
    def from_json(text: str) -> "AlignmentSpec": ...

@dataclass
class Candidate:
    spec: AlignmentSpec
    r2: float                  # the ranking score (see below); NaN is never ranked
    r2_raw: float              # squared Pearson r of the pooled pairs without centring
    n_pairs: int
    n_dies: int                # dies that contribute at least one pair
    slope: float               # least-squares line SEM = intercept + slope * TEM over the pooled pairs
    intercept: float
    series_length: int         # m, positions in the SEM series
    tem_length: int            # n, structures in the TEM dataset
    r2_chance: float           # the R2 the best of this many candidates reaches by luck (see Chance level)

@dataclass
class AlignmentResult:
    feature: str
    candidates: List[Candidate]        # best first; empty when no candidate reaches min_pairs
    best: Optional[Candidate]
    by_die: pd.DataFrame               # LOTID, WAFERID, XINDEX, YINDEX, axis, index, reverse, offset,
                                       # r2, n_pairs, agrees (the die's own best equals `best`),
                                       # r2_chance, determined (the die's own best r2 >= its r2_chance)
    grid: PositionGrid
    n_dies_with_tem: int
    n_candidates: int                  # how many candidates were scored, listed or not
    messages: List[str]                # what the user should know (too few pairs, ties, disagreement)

def search_alignment(points: pd.DataFrame, tem: pd.DataFrame, grid: PositionGrid, feature: str = "",
                     min_pairs: int = 3, allow_partial: bool = False,
                     die: Optional[Tuple[str, str, int, int]] = None,
                     slope_sign: int = 0,
                     only: Optional[Tuple[str, int]] = None) -> AlignmentResult          # [thread] [process]

def alignment_pairs(points: pd.DataFrame, tem: pd.DataFrame, grid: PositionGrid, spec: AlignmentSpec,
                    die: Optional[Tuple[str, str, int, int]] = None) -> pd.DataFrame          # [thread]
```

Inputs: `points` is one feature's points with `ROW`, `COL` and `value` (the output of `position_grid`),
for every die of interest; `tem` is the long form; the structure count `n` is `tem["ORD"].max() + 1`.
`die=(lot, wafer, xindex, yindex)` restricts both to one die. Only dies present in both take part.

**The search.**

1. *SEM series.* Every row and every column of `grid` that has at least 2 occupied cells is a series.
   Its positions are `grid.series_cells(axis, index)`, `m` of them. For a die, the value at a position is
   the mean of the die's points in that cell, `NaN` when it has none. A missing point leaves a gap; it
   never shifts the positions after it.
2. *TEM series.* For a die, `t[i]` is the value of the structure with `ORD == i`, `NaN` when the die
   lacks it. Reversed: `t'[i] = t[n - 1 - i]`.
3. *Offsets.* TEM element `i` pairs with SEM position `i + offset`. With `allow_partial=False` the
   shorter series lies wholly inside the longer: `0 <= offset <= m - n` when `n <= m`, and
   `m - n <= offset <= 0` when `n > m`. With `allow_partial=True` every offset from `-(n - 1)` to `m - 1`
   is tried. This is how "TEM sometimes has more points and sometimes fewer" is handled.
4. *Candidates.* Every (series, direction, offset). A pair counts when both values are not `NaN`.
5. *Score.* For one die: `r2` is the squared Pearson correlation of its pairs. For several dies: both
   values are centred per die (the die's mean over its pairs is subtracted; a die with fewer than 2 pairs
   is left out) and `r2` is the squared Pearson correlation of all centred pairs together. Centring is
   what makes the score judge the order inside the die: without it, die-to-die variation gives every
   candidate a high R2. `r2_raw` is the same without centring. A candidate with fewer than `min_pairs`
   pairs, or with zero variance on either side, has `r2 = NaN` and is not listed.
6. *Ranking.* By `r2` descending; ties within `1e-9` by `n_pairs` descending, then `axis` (`row` first),
   `index`, `reverse` (forward first), `abs(offset)`. `best` is the first.
7. *Per die.* `by_die` holds each die's own best (same search on that die alone) and whether it agrees
   with `best`. A die with fewer than `min_pairs` pairs for every candidate has `NaN` there and
   `agrees = False`.
8. *Messages.* Added when: no candidate reaches `min_pairs`; `best.n_pairs < 5` ("R2 from N pairs can be
   high by chance"); the two best differ by less than 0.02; more than a quarter of the dies disagree;
   the best forward and the best reversed candidate of the same series differ by less than 0.02 ("the
   direction cannot be told from this feature").
9. *Slope sign.* R2 is a squared correlation, so it cannot tell a profile from its mirror image when
   the profile is a straight line or symmetric: forward with a positive slope and reversed with a
   negative slope then score the same. `slope_sign=+1` lists only candidates whose fitted slope is
   positive, `-1` only negative, `0` (the default) all. The user sets it when they know that the
   feature rises with TEM (or falls), which is often what settles the direction.

10. *A fixed series.* `only=("row", 7)` scores only the candidates of that row (or `("col", c)` of that
    column): the user knows which row TEM cuts and the search settles the direction and the offset.
    A series that does not exist raises `AlignmentError`.

**The project's alignment** (owner, 2026-12-14): TEM cuts one row or one column of the grid, the same
one throughout a project, so an alignment is found once and reused by every csv of the project **by
default**. It is a default, not a rule: any csv may be aligned again on its own, and that is stored
for the csv and TEM dataset (`save_alignment`) without touching the project's. A spec whose series
does not exist in the csv at hand (a grid with fewer rows) gives that group no rows in
`build_model_table` and one line in its warnings; it does not raise. It is
stored per location group for the project (`Workspace.save_project_alignment`, section 1.8) and
resolved by `resolve_alignments` below. A result of `search_alignment` lists every scored candidate,
so the candidate whose `spec` equals an inherited one is found in `result.candidates` and compared
with `result.best`: that comparison is the check the UI shows when a csv inherits an alignment.

```python
@dataclass
class ResolvedAlignment:
    spec: AlignmentSpec
    origin: str        # 'pair' (this csv and TEM dataset) | 'project' | 'project-similar'
    group_key: str     # the key of the stored alignment it came from

def resolve_alignments(groups: Sequence[LocationGroup],
                       project: Dict[str, Tuple[AlignmentSpec, List[str]]],
                       pair: Dict[str, AlignmentSpec]) -> Dict[str, ResolvedAlignment]
```
For each location group of the csv at hand: the pair's own alignment when it has one; else the
project's alignment stored under the same group key; else the project's alignment whose stored feature
list shares the most features with the group, when that share (intersection over union) is at least
0.5 (`'project-similar'`: a csv of the same project with a feature added or missing). A group with none
is absent from the result.

**Scale.** The owner's data has 600 positions per die and 50 dies. With a 20 by 30 grid and 24 TEM
structures that is about 700 candidates; with one line of 600 positions and 80 structures about 1,000.
The search is therefore computed for all dies and all offsets of a series at once with numpy (build
the die-by-position matrix of each series once, slide the TEM matrix over it), never by a Python loop
over dies times candidates times pairs, and `by_die` comes out of the same per-die sums rather than a
second search per die. Budget: under 500 ms for those two cases and under 2 s for 600 against 600 over
50 dies. With many candidates and few pairs a high R2 by chance is more likely, so `AlignmentResult`
also carries `n_candidates: int` (how many were scored) and a message is added when the best has
fewer than 8 pairs among more than 100 candidates.

**Chance level** (decision D-10; measured by builder-data, W2b-data-600). With TEM unrelated to SEM,
the best of the roughly 600 to 2,200 candidates of the grid, all of them wrong, scored: pooled over 24
dies 0.08 at 3 pairs per die and 0.01 at 24; **on one die 1.00 at 3 and 4 pairs, 0.99 at 6, 0.76 at 12
and 0.38 at 24**. Pooled scoring is safe; one die's own best is not evidence until it has many pairs,
and an adjusted R2 does not change that. So every score is reported with the level luck alone reaches:

- Under no relation the centred squared correlation follows `Beta(1/2, (dof - 1) / 2)` with
  `dof = n_pairs - n_dies` (for one die `n_pairs - 1`). `r2_chance` is that distribution's quantile at
  `1 - 0.05 / n_candidates` (`scipy.stats.beta.ppf`), `1.0` when `dof < 2`. It is an approximation
  (positions next to each other are not independent) and is a guide, not a test.
- `Candidate.r2_chance` uses the candidate's own pairs and dies and the result's `n_candidates`.
- A message is added when `best.r2 < best.r2_chance`: "The best alignment (R2 0.41) is not above what
  chance gives for N candidates and k pairs (0.76)."
- `by_die` gets `r2_chance` and `determined`. A die whose own best is under its chance level is
  **undetermined**: it is not counted or listed as disagreeing, whatever its `agrees` says.
- The ranking does not change: candidates are still ordered by `r2`.

**One value per die.** When `n == 1`, or the grid has a single occupied cell, there is nothing to search:
the single candidate is `AlignmentSpec(kind="die")`, each die's TEM value (mean over its structures)
pairs with the die's mean feature value, and `r2 = r2_raw` is the squared correlation over dies.

**Accepted as built (2026-12-14, builder-data W2-data).**

- A candidate needs an overlap of at least `max(min_pairs, 3)` positions: with two pairs in a die the
  centred correlation is always 1, so two-position candidates would win by construction. Rows and
  columns of two cells are therefore never candidates.
- `Candidate.slope` is the slope within the die (centred pairs pooled; the plain fit for one die),
  `intercept = mean(SEM) - slope * mean(TEM)` over the scored pairs, and `slope_sign` filters on that
  slope: a raw pooled slope cannot tell forward from reversed when die means vary. `n_pairs` and
  `n_dies` count only the pairs that enter the score.
- The one-value-per-die mode is also used when the median die has at most one occupied cell.
- `by_die` for a die with no fit: axis `""`, index -1, reverse False, offset 0, r2 NaN, agrees False.
  In the one-value-per-die mode `alignment_pairs` gives STRUCTURE `""`, ORD, ROW and COL -1, XLOCAL
  and YLOCAL NaN.
- **The grid is the feature's grid over every die.** An `AlignmentSpec`'s row and column index refer
  to `position_grid` over the feature's points of all dies; `build_model_table` rebuilds it that way.
  A caller that wants one die builds the grid from all dies and passes `die=` to the search, never a
  grid built from one die's points (it could number rows differently).

`alignment_pairs` returns the pairs of one candidate: `LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD,
ROW, COL, XLOCAL, YLOCAL, TEM, SEM`, one row per pair, ordered by die and `ORD`. The UI draws the paired
scatter from `TEM`/`SEM`, and labels the position diagram from `ROW`/`COL`/`STRUCTURE`.

Raises `AlignmentError` when a required column is missing. No die in common gives an empty result with
a message, not an exception.

**A stored alignment names the same structures on any SEM data of its care area (W3-data-grid-anchor,
accepted as built; inbox E-140).** `ROW` and `COL` of a `PositionGrid` are ordinals inside the extent
of the frame the grid was built from: the same structures read "Row 8" on a collection and "Row 7" on
one member when another member has more rows. So:
- `PositionGrid` has `origin_x`, `origin_y: float` (NaN when the points carry no `WAFERXREL` /
  `WAFERYREL`): the die-relative coordinate (`WAFERXREL - pitch * XINDEX`) of `XLOCAL = 0`,
  `YLOCAL = 0` in its frame; `has_origin`, `row_coords()` (`row_centers + origin_y`) and
  `col_coords()`. `row_coords()` does not change between frames.
- `AlignmentSpec.anchor: Optional[SeriesAnchor]` (not part of equality):
  `SeriesAnchor(line, start, step, tol_line, tol_along)` in die-relative coordinates: the line's y
  (row) or x (column), the coordinate along it of series position `offset`, the position spacing and
  the match tolerances (the larger of the grid tolerance and a quarter of the spacing to the next
  line or position). `search_alignment` anchors every candidate when the grid has an origin;
  `anchor_spec(spec, grid)` anchors a spec given in a grid's numbers.
- `resolve_spec(spec, grid)` gives the spec in another grid's numbers (nearest line within
  `tol_line`, position nearest `start`) and raises `AlignmentError` naming the coordinate, the
  nearest line and the grid's range when there is none. It never shifts. `build_model_table`,
  `build_die_table`, `build_predict_table`, `inference_output` and `alignment_pairs` resolve every
  series spec on their grid; a spec that does not resolve leaves its group empty for its wafers with
  one warning.
- `label()` is the grid's own numbers ("Row 8, forward, offset +2"); `place_label()` is the same on
  every selection ("Row at y 2.95, forward, first TEM structure at x 1.4") and is what the UI shows
  where a stored alignment is named.
- An alignment stored before this has no anchor: it is read in the grid's numbers as before, with
  one warning "made before anchors: check" (also in `place_label()`); storing it again from a search
  anchors it. The anchor lives in the stored JSON; the workspace schema stays "5".
- Main's probe on `sample_data` (12 csv, pandas 2.0.3): the collection's spec used on `LOT01_grid`
  alone and the reverse give the same SEM value per TEM structure as each one's own spec (384 rows,
  difference 0); read without the anchor the values differ by up to 2.95.
- `ROW` and `COL` in the predict table are the numbers of the frame it was built on (the
  selection's grid: the die map and series chart draw on them, and `inference_output` places the
  predictions by them, so `predicted` comes from `build_predict_table` on the same frame as `sem`).
  `ROW` and `COL` in the inference output are the numbers of each row's own csv grid (its local
  coordinates and position grid from that csv's rows alone), so a member csv's output file holds
  the same `ROW` and `COL` per row as the output of that csv alone, whatever else was selected
  (W3-data-output-rowcol, E-155; main's first answer, "the frame's numbers", is withdrawn). `ORD`
  and `STRUCTURE` name the TEM structure on every selection.

### 1.6 The modelling table

```python
@dataclass
class ModelTable:
    df: pd.DataFrame        # LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD, SITE, TEM, then the features
    features: List[str]
    target: str             # "TEM"
    level: str              # 'STR' (one row per TEM structure) | 'DIE' (one row per die); see Two levels
    report: Dict[str, Any]  # n_rows, n_dies, n_wafers, missing (feature -> fraction NaN),
                            # unaligned_groups (names), site_conflicts (int), warnings (list of str)

def build_model_table(df: pd.DataFrame, features: Sequence[str], tem: pd.DataFrame,
                      alignments: Dict[str, AlignmentSpec],
                      wafer_alignments: Optional[Dict[Tuple[str, str], Dict[str, AlignmentSpec]]] = None,
                      tol_x: Optional[float] = None, tol_y: Optional[float] = None,
                      single_how: str = "mean") -> ModelTable                             # [thread]

def join_site_features(table: pd.DataFrame, site_features: pd.DataFrame) -> pd.DataFrame   # [thread]
```
- `df` is a SEM frame after `expand_careareas` and `add_local_coords`; `features` its feature names;
  `alignments` maps `LocationGroup.key` to the spec for all wafers; `wafer_alignments` holds one wafer's
  overrides, keyed `(lot, wafer)`.
- One row per TEM value (die and structure). For every location group that has a spec, each of its
  features takes the value at the SEM position the spec pairs with that structure (the mean of the
  die's points in that cell). A group of kind `single`, or a spec of kind `die`, gives the die's
  aggregate (`single_how`) to every structure of the die. A feature whose group has no spec is left out
  and its group is named in `report["unaligned_groups"]`.
- `SITE` is the site of the SEM points of the *anchor* group (the aligned group with the most features)
  in that cell; `-1` when there are none. When other groups' points for the same row come from a
  different site, `report["site_conflicts"]` counts it.
- A TEM value whose die is not in `df`, or that falls outside the SEM series, still gives a row, with
  `NaN` features. Nothing is dropped here; `prepare_xy` in `ml` decides what a model can use.
- `join_site_features` left-joins a frame keyed `LOTID, WAFERID, SITE` (image features) onto the table
  and returns the joined frame; rows without a match get `NaN`.

**Inside one care area every feature enters (decision D-31; the owner, 2026-12-15: "as long as the
CAREAREA is the same, the features can all be mixed for training. A feature may also be a site-level
average, and that can be used too"; and of such a feature: "there is still the die's average
position").** This replaces "a feature whose group has no spec is left out" above. The care area is
the only wall (decision D-27); inside it no feature is kept out of a table because of where it was
measured. How a feature's value reaches a row, `ModelTable.report["enters"]` (feature -> one of):

- `structure`: its location group has an alignment; the row takes the value at the SEM position
  paired with the row's TEM structure (as above).
- `site`: its location group has one point per site (a **site-level average**: the csv row carries
  the average position of the die or site, and the feature's value there); every row of that site
  takes that value. This is the kind `single`, joined by `SITE` within the die when a die has more
  than one site, else by die. The group has a position (`WAFERXREL`, `WAFERYREL` of its row; `XLOCAL`,
  `YLOCAL` near the middle of the die) and is drawn there; nothing in the package or the UI calls it
  position-less.
- `site_mean`: its location group has several points per die but no alignment (it is measured at
  other positions of the same care area); every row of the site takes the mean of the group's
  values over that site (`single_how`). An alignment stored for the group later turns it into
  `structure`; it is a refinement the user may make, never a condition for using the feature.
- A table builder needs one aligned group at the STR level, the **anchor** (the positions TEM is
  paired with). With none it raises `DataError` ("align the TEM series first"), as before. The DIE
  level needs none.
- `report["unaligned_groups"]` stays, now meaning "entered as site means", and
  `report["warnings"]` says it once per group in plain words ("EDGE_* (4 features) are not measured
  at the TEM positions: each row has their site's mean"). `build_predict_table` and
  `inference_output` follow the same rule, so a model is applied to what it was trained on.
- `build_die_table` is unchanged in its numbers (every feature is a die aggregate already); its
  `enters` reads `site` or `site_mean` for every feature under `die_features="all"`.
- The feature lists the workspace and `SemTable` give for a care area hold only the features that
  have a value in that care area; a feature that is empty there belongs to another landing energy
  and is not a candidate (`features_in_carearea(df, features) -> List[str]`, public).
- `LocationGroup` gains `kind` values that say this without a guess: `grid` (several points per
  die on rows and columns), `line`, `site` (one point per site: was `single`; `single` is kept as an
  alias when read back) and a `label` for the UI: "TEM positions" for the anchor, "site average",
  "other positions".

Accepted as built (2026-12-15, builder-data W3-data-inference, decisions D-31, D-32, D-28), over the
blocks of 1.3, 1.6 and 1.8 where they differ:

- `LocationGroup.kind` stays `series` / `single` (the search reads it). New: `layout` (`grid`,
  `line`, `site`, decided per site) and `label`. `label_groups(groups, alignments,
  wafer_alignments=None)` gives the labels; every group that enters as `structure` reads "TEM
  positions", not only the anchor. `features_in_carearea(df, features, carearea=None)`. The
  builders' `report` gains `groups` (one description per group) beside `enters`.
- An unaligned group is joined by site within the die when the die has more than one site of it,
  else by die. The owner's site average (one row per site, the others `-999`) forms a group of its
  own because groups are formed by which rows hold values; its row and position are kept, and a
  position that coincides with another group's structure changes nothing.
- `build_model_table` and `build_predict_table` raise `DataError` ("align the TEM series first")
  when no group is aligned; before, they returned a table without features.
- Before this run a `single` group entered a table only when an alignment had been stored for it:
  on `sample_data` the Model pool listed the 6 features of G1 alone for that reason.
- Left as it is, to change when a die has more than one site in real data: a group that is
  aligned as one value per die (kind `die`, or an aligned `single`) gives the die's aggregate, not
  the site's.
- Main feature: `save_alignment` and `save_project_alignment` take `feature=""`;
  `suggest_main_feature(..., top=None)` gives all and has the extra columns `n_pairs`, `kind`,
  `level`, `layout`; a site group is scored as one cell per die and marked level `DIE` (with two
  sites per die the search as built finds no candidate: under the 3-pair minimum). Measured: 12
  features and 24 dies with TEM in 0.49 s; 50 dies of 600 positions in 0.48 s; with unrelated TEM
  none of 12 features stands above its chance level. Workspace schema "4".
- Inference output: `inference_output(..., carearea=None)` last; `SEEN` is taken per die from a
  `SEEN` column of `predicted` when it has one; `SemTable.files` (size and mtime per file) and
  `SRCROW`; `LOADER_VERSION` "4". Measured: 33,050 rows built and written in 0.69 s. `ROW` and `COL`
  are on each aligned group's own grid and empty for site groups. Not measured: 20 csv (budget 30
  s). Known limit: in a collection the care-area column is found through the first member's
  column names; a member whose care-area header differs keeps its loaded rows only, with a warning.
- The stacked frame's `SOURCE`, `LOTID`, `WAFERID`, `CAREAREA` are categorical: 142 MB at 20
  members of 30,000 rows (262 MB before). **A groupby over them needs `observed=True` on the
  target pandas (2.0.3)**: without it every combination becomes a group of size 0. The fault showed
  only under `.venv`, not under the newer pandas of `py -3.12`.

**Two levels (decision D-12).** `ModelTable` gets `level: str` (`'STR'` for the table above, `'DIE'`
below). The two tables of one run share their key columns and their feature names, so a model fitted
on one can be applied to the other.

```python
LEVELS = ("STR", "DIE")

def build_die_table(df: pd.DataFrame, features: Sequence[str], tem: Optional[pd.DataFrame],
                    die_features: str = "all",
                    alignments: Optional[Dict[str, AlignmentSpec]] = None,
                    wafer_alignments: Optional[Dict[Tuple[str, str], Dict[str, AlignmentSpec]]] = None,
                    how: str = "mean", tol_x: Optional[float] = None,
                    tol_y: Optional[float] = None) -> ModelTable                          # [thread]

def build_predict_table(df: pd.DataFrame, features: Sequence[str],
                        alignments: Dict[str, AlignmentSpec],
                        wafer_alignments: Optional[Dict[Tuple[str, str], Dict[str, AlignmentSpec]]] = None,
                        positions: str = "series", tem: Optional[pd.DataFrame] = None,
                        tol_x: Optional[float] = None, tol_y: Optional[float] = None,
                        single_how: str = "mean") -> ModelTable                           # [thread]
```
- `build_die_table`: **one row per die of `df`**, with or without TEM. Columns
  `LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE ("")`, `ORD (-1)`, `SITE` (the die's site when it has
  one, else -1), `TEM`, `N_TEM`, then the features. `TEM` is the die's TEM: the mean of its TEM values
  (`N_TEM` of them; a dataset with one value per die gives that value and `N_TEM = 1`); `NaN` and
  `N_TEM = 0` for a die without TEM or when `tem` is `None`. Features:
  - `die_features="all"`: the aggregate (`how`) of each feature over every valid position of the die
    (what `die_aggregate` gives). Needs no alignment.
  - `die_features="aligned"`: the aggregate over only the positions that the alignment pairs with a
    TEM structure of that die's dataset (for a die without TEM: the same series positions as the dies
    that have it, taken from the spec and the dataset's structure count). A feature whose group has
    no spec, or whose group is `single` or aligned as kind `die`, falls back to `"all"`.
  `report` as for `build_model_table`, plus `n_dies_with_tem`.
- `build_predict_table`: the STR-level rows **of every die**, for applying a model, level `'STR'`.
  `positions="series"`: one row per die and per cell of the aligned series of the anchor group (the
  whole row or column TEM cuts: 20 or 30 cells on the owner's grid). `ORD` is the TEM ordinal the spec
  gives that cell (it can be negative or beyond the last structure: a cell TEM did not cut), and
  `STRUCTURE` the structure's name when `tem` is given and the ordinal is one of its structures, else
  `""`. `positions="all"`: one row per die and per occupied cell of the anchor group's grid (600 per
  die), with `ROW`, `COL`, `XLOCAL`, `YLOCAL` added, `ORD = -1` off the series. In both, a feature of
  another aligned group takes the value its own spec pairs with the same ordinal and is `NaN` where
  there is none; `single` and kind-`die` groups give the die's aggregate. `TEM` is filled where `tem`
  has a value for that die and structure, else `NaN`. Budget: `positions="all"` on 50 dies (30,000
  rows) under 3 s.
- The rows of `build_model_table` are, for the dies with TEM, the rows of
  `build_predict_table(positions="series", tem=tem)` whose `TEM` is not `NaN` (plus the TEM values
  that found no SEM partner); a test holds the two to each other.

**The inference output (decision D-28; the owner, 2026-12-14: "the output of inference must contain
all the columns of the original csv that have nothing to do with features, with their predictions
and the ground truth, if that die has TEM").**

```python
def inference_output(sem: SemTable, predicted: pd.DataFrame,
                     die_predicted: Optional[pd.DataFrame] = None,
                     tem: Optional[pd.DataFrame] = None,
                     alignments: Optional[Dict[str, AlignmentSpec]] = None,
                     wafer_alignments=None, extra: Optional[Dict[str, Any]] = None,
                     cancel=None, progress=None) -> pd.DataFrame                          # [thread]
def write_inference_csv(frame: pd.DataFrame, folder: str, split: str = "source",
                        cancel=None, progress=None) -> List[str]                          # [thread]
```
- **One output row per row of the original csv** (of the care area the model was trained on), in
  the file's order, for every die of the target: the dies with TEM and the dies without.
- **Every column of the file that is not a feature is there, under the file's own header and with
  the file's own text**: the key columns (`WAFERXREL`, `WAFERYREL`, `WAFERRADIUS`, `SITE`, `LOTID`,
  `WAFERID`, `XINDEX`, `YINDEX`, `RELATIVEID`, `CAREAREA`, whatever the file calls them), the
  metadata columns (also one the user set as metadata) and the columns given the role Ignore. A
  feature column is left out only where it has a value in the rows written; a feature column with
  no valid value there (all empty or -999) is written back as the file's text (D-33). For this
  `SemTable.df` keeps `SRCROW` (the 0-based data row in the file), so the rows the loader dropped
  are known, and the columns are read again from the file as text; a file that changed since it was
  loaded is refused by its size and mtime, with that reason.
- Then, appended, always in this order and under these names (a file that already has a column of
  one of these names gets its own renamed `<name>_orig`, said in `attrs["warnings"]`):
  - `TEM_PRED`: the prediction for the structure this row belongs to. `predicted` is the frame of
    `build_predict_table` (`positions="all"` or `"series"`) with a column `TEM_PRED`; a row of the
    anchor group gets the prediction of its own cell (`ROW`, `COL`); a row of another aligned group
    gets the prediction of the structure its position is paired with; empty where no predicted cell
    belongs to the row.
  - `TEM_PRED_DIE`: the die's prediction, the same on every row of the die: `die_predicted`
    (`LOTID, WAFERID, XINDEX, YINDEX, TEM_PRED`) when given (a DIE model), else the mean of the die's
    `TEM_PRED` along the TEM series.
  - `TEM`: the ground truth of the structure the row is paired with, on the rows of the TEM series
    of a die that has TEM; empty elsewhere. `TEM_DIE`: the die's TEM (the given value, else the mean
    of its structures) on every row of a die that has TEM. `RESIDUAL` and `RESIDUAL_DIE` where both
    sides exist.
  - `STRUCTURE`, `ORD`, `ROW`, `COL` (where the row sits in the grid and on the TEM series),
    `HAS_TEM` (0/1 per die), `SEEN` (`train`, `wafer`, `new`: contracts 2.2), `SOURCE` (the csv),
    and what `extra` gives as constant columns (`MODEL` name and version, `LEVEL`).
- A row the loader dropped (no usable die or position) is in the output with its columns and empty
  predictions, so the output has as many rows as the file has in that care area; rows of other
  care areas are not in it (decision D-27) and the count left out is in `attrs["warnings"]`.
- `write_inference_csv`: `split="source"` writes one file per csv, `<csv name>_pred.csv`;
  `split="one"` writes `predictions.csv`. utf-8 with BOM (the file is opened in a spreadsheet),
  missing as empty cells, never `-999`. Returns the paths. Budget: a csv of 30,000 rows built and
  written under 2 s; 20 of them under 30 s with progress per file and cancel between files.

Accepted as built (2026-12-14, builder-data W2d-data-levels):

- `build_predict_table` without `tem` takes the structure count as the series from the offset to its
  end: exact for a forward spec, a guess for a reversed one. **The caller passes `tem` whenever the
  TEM dataset is known**, and the UI always does.
- A wafer whose anchor group has no spec, or whose csv lacks the anchor series, gets no prediction
  rows and one warning in the report. `die_features="aligned"` with a missing series leaves that
  group's features empty with the same warning; it does not fall back to `"all"` silently.
- A die's `SITE` in the DIE table is its most frequent site, the smaller on a tie.
- `report` of all three builders has `n_dies_with_tem` and `n_wafers_with_tem`, and a warning
  starting "N dies with TEM (on W wafers): ..." under 3 dies.
- `parse_die_label("31.2")` is (31, 2): a lone decimal splits at the point. The guard against price
  columns is in the sniffer (section 1.4).
- With shuffled TEM a few dies may pass their own chance level by luck (the level is set per die at
  5 %), so "undetermined" is expected for most, not all, of them.

### 1.7 Images

```python
@dataclass(frozen=True)
class ImageName:
    channel: str    # 'internal' | 'topo1' | 'topo2' | 'topo3' | 'topo4'
    site: int

def parse_image_name(filename: str) -> Optional[ImageName]
def guess_wafer_from_path(folder: str, known: Sequence[Tuple[str, str]]) -> Optional[Tuple[str, str]]
def load_image_array(path: str, crop_bottom: int = 0) -> np.ndarray            # [thread] [process]
def to_display_image(arr: np.ndarray, p_low: float = 1.0, p_high: float = 99.0)  # -> PIL.Image.Image, mode "L"
def make_thumbnail(path: str, size: int, cache_dir: str) -> str                 # [thread] [process]
```
- `parse_image_name` matches, without regard to case, `Internal_Site_<N>_.tiff`, `Internal_Site_<N>.tiff`,
  `Topography<k>_Site_<N>.tiff` and `Topography<k>_Site_<N>_.tiff` with `k` in 1..4, and `.tif` as well.
  Anything else is `None`.
- **Image names that differ from the defaults (decision D-15).** The two built-in forms are only the
  first entries of a list the project can extend.
  ```python
  @dataclass(frozen=True)
  class ImagePattern:
      template: str          # 'S{site}_TOPO{k}', '{channel}_Site_{site}_', '{lot}/{wafer}/img_{site}'
      channel: str = ""      # the channel's name; may hold '{k}' ('topo{k}'); '' when the template has {channel}
      is_regex: bool = False # template is a regular expression with the named groups site and, optionally,
                             # channel, k, lot, wafer
  DEFAULT_IMAGE_PATTERNS: Tuple[ImagePattern, ...]      # the forms listed above
  IMAGE_EXTENSIONS = (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp")

  def parse_image_name(filename: str, patterns: Optional[Sequence[ImagePattern]] = None,
                       folder: str = "") -> Optional[ImageName]
  def check_image_pattern(pattern: ImagePattern) -> Optional[str]      # None, or why it cannot be used
  def suggest_image_pattern(filename: str, site_text: str, channel_text: str = "") -> ImagePattern
  def preview_image_patterns(paths: Sequence[str],
                             patterns: Sequence[ImagePattern]) -> pd.DataFrame
      # path, channel, site, lot, wafer, pattern (index of the one that matched, -1 for none)
  ```
  - A template is matched against the file name without its extension, without regard to case, and
    must match the whole name. `{site}` is one or more digits and is required; `{k}` digits;
    `{channel}`, `{lot}`, `{wafer}` letters, digits, `-` and `.`; `*` is any text. A template with `/`
    is matched against the end of the folder path as well (`folder`), which is how lot and wafer are
    read from folders. The first pattern that matches wins; the project's patterns come before the
    defaults.
  - `ImageName` gains `lot: str = ""` and `wafer: str = ""`; its `channel` is any name the patterns
    give (`internal`, `topo1`..`topo4` for the defaults). Image feature columns are named from it
    (`IMG_<channel>_<feature>`), so they follow whatever the project calls its channels.
  - **A channel name is one name whatever its case (decision D-37).** Seen in the window: a project
    pattern `S{site}_{channel}` gave the channels `TOPO1`, `TOPO2` beside the built-in `topo1`,
    `topo2`, and feature columns `IMG_TOPO1_*` beside `IMG_topo1_*`, so a model trained on one folder
    could not predict on the other. A name equal, case ignored, to a built-in name (`internal`,
    `topo<N>`) is spelled as the built-in and, when its pattern names no detector, takes the
    built-in's detector (`topo<N>` SE, `internal` BSE). Any other name keeps the first spelling
    registered in the workspace (the image table's earliest row, then the project patterns' channel
    names in order, then files in walk order). `parse_image_name(..., channels=())` and
    `preview_image_patterns(..., channels=())` take the registered spellings first;
    `fold_channel(name, first=())` gives the one spelling of a name. A scan and a Save of the
    patterns bring rows already stored in two spellings to one without walking a folder (opening a
    workspace writes nothing, so until then both show); `images(channel=)` ignores case;
    `SCHEMA_VERSION` does not move. Words that differ by more than case are different channels:
    `INT` is not `internal` (name it in the pattern's Channel name), `TOPO01` is not `topo1`. An
    image feature set extracted before D-37 keeps its column names: extract it again.
  - `suggest_image_pattern("W03_S012_TOPO2.tif", site_text="012", channel_text="TOPO2")` gives the
    template `*_S{site}_{channel}`: the marked parts become placeholders, the text between them stays,
    other runs of digits become `*`. It is a starting point the user can edit.
  - With `patterns=None` the defaults apply and everything behaves as before.
  - **The defaults match by what the owner can vouch for, not by a whole file name** (owner,
    2026-12-14): a **BSE** image has the word `Internal` and the word `Site` with its site number; an
    **SE** image has `Topography<N>` and the site number in the same form. So the two built-in
    patterns are searches for those tokens anywhere in the name, in either order, without regard to
    case, whatever comes before, between or after them:
    - BSE: the name holds `internal` and `site` followed by optional `_`, `-`, `.` or blanks and then
      digits (the site). Channel `internal`.
    - SE: the name holds `topography` followed by optional separators and digits (`N`), and `site`
      followed by optional separators and digits. Channel `topo<N>`, for any `N` (not only 1 to 4).
    - The site number is the digits right after `site`; other digits in the name (a lot, a date, a
      frame counter) are ignored. A name with both `internal` and `topography<N>` is taken as SE and
      reported in the scan's warnings. A name with `site<digits>` and neither word matches no default.
    So `Internal_Site_12_.tiff`, `LOT01_W03_Internal_Site_012_x2.tif`, `site-12 internal.tiff` and
    `Topography3_Site_12.tiff`, `W03-Site12-Topography3-001.tif` are all read with no pattern added.
    `ImageName` gains `detector: str` (`'BSE'`, `'SE'` or `''` for a channel the project named itself),
    and `ImagePattern` an optional `detector: str = ""`, so the UI can group channels by detector.
- `guess_wafer_from_path` returns the known `(lot, wafer)` both of whose strings are parts of the folder
  path (compared without regard to case); when only one known wafer id matches and its lot is unique
  for it, that pair; else `None`.
- `load_image_array` returns a 2-D float32 array (a colour image is converted to luminance, a multi-page
  file gives its first page), with `crop_bottom` rows removed from the bottom (the data bar). Raises
  `DataError` for a file Pillow cannot read.
- `to_display_image` stretches between the two percentiles to 8 bit.
- `make_thumbnail` writes a PNG of at most `size` pixels on its longer side into `cache_dir`, named by
  the key in `architecture.md` section 4, and returns its path; an existing file is returned as it is.

### 1.8 The workspace

```python
@dataclass
class ScanSummary:
    source_id: int
    n_files: int
    n_new: int
    n_changed: int
    n_missing: int
    by_kind: Dict[str, int]
    errors: List[str]

class Workspace:
    def __init__(self, root: str) -> None            # creates the folder, the database and the cache folders
    root: str
    db_path: str
    cache_dir: str
    def close(self) -> None                          # closes the calling thread's connection

    # sources and files                                                        all [thread]
    def add_source(self, path: str, recursive: bool = True) -> int             # existing path: its id
    def remove_source(self, source_id: int) -> None
    def sources(self) -> pd.DataFrame                # id, path, recursive, added_at, last_scan_at, n_files
    def scan_source(self, source_id: int, cancel=None, progress=None) -> ScanSummary
    def files(self, kind: Optional[str] = None) -> pd.DataFrame
        # id, source_id, path, folder, name, kind, size, mtime, status, error

    # SEM datasets
    def sem_datasets(self) -> pd.DataFrame
        # id, file_id, name, path, n_rows, n_wafers, n_dies, n_sites, n_features, careareas (list), status
    def load_sem(self, dataset_id: int, cancel=None, progress=None) -> SemTable    # through the cache
    def summarise_sem(self, dataset_id: int, cancel=None, progress=None) -> None   # fills the counts and wafers
    def set_sem_roles(self, dataset_id: int, roles: ColumnRoles) -> None
    def wafers(self, dataset_id: Optional[int] = None) -> pd.DataFrame             # LOTID, WAFERID, n_dies, n_rows

    # TEM datasets
    def tem_datasets(self) -> pd.DataFrame
        # id, name, origin, path, structures (list), n_values, n_dies, n_wafers, updated_at
    def create_tem_dataset(self, name: str, values: pd.DataFrame, structures: Sequence[str],
                           origin: str = "manual", file_id: Optional[int] = None,
                           mapping: Optional[TemMapping] = None) -> int
    def tem_values(self, tem_dataset_id: int) -> pd.DataFrame                      # the long form
    def replace_tem_values(self, tem_dataset_id: int, values: pd.DataFrame,
                           structures: Optional[Sequence[str]] = None) -> None
    def rename_tem_dataset(self, tem_dataset_id: int, name: str) -> None
    def delete_tem_dataset(self, tem_dataset_id: int) -> None

    # alignments
    def save_alignment(self, tem_dataset_id: int, sem_dataset_id: int, group_key: str,
                       spec: AlignmentSpec, score: Optional[Dict[str, Any]] = None,
                       source: str = "user", wafer: Optional[Tuple[str, str]] = None) -> None
    def delete_alignment(self, tem_dataset_id: int, sem_dataset_id: int, group_key: str,
                         wafer: Optional[Tuple[str, str]] = None) -> None
    def alignments(self, tem_dataset_id: int, sem_dataset_id: int
                   ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]
        # (this pair's own alignments by group key, overrides by wafer)

    # the project's names (decision D-15): applied by the scan and by every load
    def name_map(self) -> NameMap
    def save_name_map(self, names: NameMap) -> None        # datasets it changes are marked for reload
    def image_patterns(self) -> List[ImagePattern]         # the project's, without the defaults
    def save_image_patterns(self, patterns: Sequence[ImagePattern]) -> ScanSummary
        # re-reads the names of every registered image file and of the files kept as 'image_unmatched';
        # no folder is walked again
    def set_file_kind(self, file_id: int, kind: str, roles: Optional[ColumnRoles] = None) -> None
        # the user's word on a file the scan classed otherwise ('sem_csv' with roles, 'tem_csv', 'other_csv')

    # the project's alignments: one per location group, used by every csv and TEM dataset
    def save_project_alignment(self, group_key: str, spec: AlignmentSpec, features: Sequence[str],
                               score: Optional[Dict[str, Any]] = None, source: str = "user") -> None
    def delete_project_alignment(self, group_key: str) -> None
    def project_alignments(self) -> Dict[str, Tuple[AlignmentSpec, List[str]]]
        # group key -> (spec, the group's feature names when it was stored)

    # images
    def images(self, lot: Optional[str] = None, wafer: Optional[str] = None,
               channel: Optional[str] = None) -> pd.DataFrame
        # id, path, folder, name, channel, site, LOTID, WAFERID ("" when the folder has no wafer)
    def image_folders(self) -> pd.DataFrame          # folder, n_images, LOTID, WAFERID, wafer_source
    def set_folder_wafer(self, folder: str, lot: str, wafer: str) -> None
```
- `scan_source` walks the path (nested folders when the source is recursive), upserts `file` rows,
  marks files that vanished `missing`, creates `sem_dataset` rows (name: the file name without its
  extension, made unique with ` (2)`) with detected roles, `image` and `image_folder` rows (wafer
  guessed from the path against the known wafers), and returns the summary. It reads csv headers only.
  A path that does not exist marks its files `missing` and puts one line in `errors`; it does not raise.
- The two arguments `build_model_table` takes are built by the caller: `resolve_alignments(groups,
  ws.project_alignments(), pair)` gives the alignment of each group (its `spec`), and the wafer
  overrides come from `alignments()` unchanged.
- The scan uses `name_map()` and `image_patterns()`. A file with an image extension whose name no
  pattern matches is kept with kind `image_unmatched` (path, size, mtime), so the Registry can list it
  and a pattern added later picks it up without walking the folders again. Tables `meta` holds the
  name map and the patterns as JSON (`name_map`, `image_patterns`).
- TEM csv files are only classified by the scan. A TEM dataset is made by the user through the mapping
  dialog (`create_tem_dataset` with `origin="file"`) or by hand (`origin="manual"`).
- `create_tem_dataset` and `replace_tem_values` take the long form, create missing `wafer` rows, and
  raise `WorkspaceError` on a duplicate name.
- Every method raises `WorkspaceError` for an id that does not exist.
- Writes use one transaction each. Methods may be called from any thread; never from the Tk thread.

Accepted as built (2026-12-14, builder-data W2f-data-names, decisions D-15 and D-16). These hold over
the text of 1.2, 1.7 and 1.8 where they differ:

- `sniff_csv`: a wide table whose die keys repeat (fewer distinct dies than half the preview rows, at
  least 4 rows) is `other_csv`, not `tem_csv`. A SEM csv with other headers therefore lists as "other
  csv" until a name map or `set_file_kind` says otherwise. `sniff_tem_csv` is unchanged.
- Rules apply first, then exact aliases. `SemTable.features` and `df` carry the project names;
  `ColumnRoles.features` keeps the source names; `SemTable.source_names` maps project to source.
  `LOADER_VERSION` is "2".
- `NameMap` also has `is_empty()`, `digest()`, `check()`, `compiled_rules()`, `to_json()`,
  `from_json()`. `preview_names` returns columns `column, role, project_name, note`.
- An image file no pattern matches has kind `image_unmatched` and status ok: it is not a scan error.
  `ScanSummary.warnings` (new last field) holds, among others, a name with both `Internal` and
  `Topography`, which is read as SE.
- The default patterns accept every extension in `IMAGE_EXTENSIONS` and any `Topography<N>`.
- `ImageName.detector` is left out of equality. `ImagePattern` has `to_dict()` and `from_dict()`.
  `Workspace.images()` gains a last column `detector`.
- `preview_image_patterns(paths, patterns)` tries only the patterns it is given: pass the project's
  plus `DEFAULT_IMAGE_PATTERNS` to see both. Its columns: `path, channel, site, lot, wafer, pattern`.
- `suggest_image_pattern` without `channel_text` gives the channel `internal`.
- Lot and wafer read from a `{lot}/{wafer}` pattern are stored on the folder (`image_folder`, source
  `path`), never over a user's choice.
- `save_name_map` marks a dataset for reload by clearing its summary counts (no separate flag).
  `set_file_kind(file_id, kind, roles=None)` takes the roles from the name map when not given, and
  later scans keep a user's kind (`file.kind_source` is `scan` or `user`).
- Workspace schema version 2. A workspace made before it is rebuilt on opening, every row and id kept.

**Several csv as one table: the collection (decision D-25; the owner, 2026-12-14).** The owner's data
is one csv per wafer; the training rows are the aligned dies with TEM, a different number in each
csv, and the model is then applied to other dies and to wafers it never saw. Everything above that
takes one SEM frame (positions, alignment search, `build_model_table`, `build_die_table`,
`build_predict_table`) already works on a frame with several wafers. What was missing is the frame.

```python
ALL_SEM = 0          # the built-in collection: every SEM csv of the project that loads

class Workspace:
    def sem_collections(self) -> pd.DataFrame
        # id, name, members (list of sem dataset ids), n_members, n_wafers, n_dies, n_rows, builtin
        # ALL_SEM is always the first row
    def create_sem_collection(self, name: str, dataset_ids: Sequence[int]) -> int
    def set_sem_collection(self, collection_id: int, name: Optional[str] = None,
                           dataset_ids: Optional[Sequence[int]] = None) -> None
    def delete_sem_collection(self, collection_id: int) -> None
    def load_sem_collection(self, collection_id: int, features: str = "common",
                            cancel=None, progress=None) -> SemTable          # [thread]
    def collection_alignments(self, tem_dataset_id: int, collection_id: int
                   ) -> Tuple[Dict[str, AlignmentSpec], Dict[Tuple[str, str], Dict[str, AlignmentSpec]]]
    def tem_coverage(self, tem_dataset_id: int, collection_id: Optional[int] = None,
                     dataset_id: Optional[int] = None) -> pd.DataFrame       # [thread]
    def append_tem_values(self, tem_dataset_id: int, values: pd.DataFrame) -> None
```
- `load_sem_collection` loads each member through its cache and stacks the rows, in member order. The
  result is an ordinary `SemTable`: `df` gets the columns `SOURCE` (the member's dataset name) and
  `SOURCEID` (its id), `path` is `""`, and a new field `sources: List[Tuple[int, str]]` (id, name; one
  pair for a table read from one file) says where the rows came from.
  - `features="common"`: the features every member has, after the name map, in the first member's
    order; each feature left out is named once in `warnings` with the members that lack it.
    `features="union"`: every feature, `NaN` where a member has none.
  - A member that fails to load does not fail the collection: it is left out and named in `warnings`;
    no usable member raises `WorkspaceError`.
  - **A wafer is (LOTID, WAFERID), and a wafer is never doubled without a word.** A member whose lot
    and wafer are both empty takes its dataset name as `WAFERID` (warning). Two members holding the
    same (LOTID, WAFERID): the rows of both are kept only when their sets of dies do not overlap (one
    wafer split over two files); when they overlap, the later member's rows of that wafer are left
    out and the warning names both files. Joining the columns of two files of the same wafer
    (different recipes as more features) is not in version 1.
  - Budget: 20 members of 30,000 rows from warm caches under 2 s; never on the Tk thread.
  - **A few dies of many large csv (the owner, 2026-12-15: training takes a few dies of each csv).**
    `load_sem_collection(..., dies=None)`: `dies` is a frame with LOTID, WAFERID, XINDEX, YINDEX (the
    TEM values will do). Only the rows of these dies are kept, member by member before the stack, so
    the whole members are never held together. Lot and wafer are compared as `normalize_wafer_text`
    spells them, after an empty lot and wafer has taken the dataset name. A member with no die in
    `dies` gives no row; no row at all raises `WorkspaceError`. Without `dies` nothing changes.
    - Decided on the whole members, exactly as without `dies`: the feature list (common or union and
      its warnings), the wafer rules above and their warnings, the care area's features, `sources`,
      `careareas`, `files`.
    - **The filter never changes a table.** A member whose location groups (D-35 membership,
      positions per die and per site, the position grid cell for cell) read otherwise on its kept dies
      is kept whole, and a warning names it. When the stack of the kept dies would group the features
      or read the grid otherwise, every row is read and a warning says so. The reason is measured: on
      `per_wafer_edge`, care area 500, 4 kept dies per wafer read group A as a grid of 156 rows, not 32
      (the gap tolerances of 1.3 come from the points), and 251 of 256 STR rows differed.
    - With `dies` the STR table equals the one built on all rows value for value, and the DIE table's
      rows are the all-rows table's rows with TEM. The builders' notes count the kept rows only.
    - The alignment search is not narrowed: its grid and its chance level are read from every die.
    - Measured (builder-data, 20 csv of 237,780 rows and 33.8 MB each, TEM on 4 dies of each, one
      care area): all rows: cold load 12.7 s, warm 1.84 s with a traced peak of 2.0 GB, the two
      builders 7.2 s and 5.2 s. With `dies`: cold 15.9 s, warm 5.5 s with a peak of 162 MB (3.2 s of
      it the guard, which reads each whole member's groups and grid), the builders 0.15 s and 0.10 s.
      The cold read is the csv parse and no filter removes it. Not built: the members' grids kept in
      the cache, which would remove most of the guard's 3.2 s.
- `collection_alignments` returns what `alignments()` returns, for the whole collection, so
  `resolve_alignments` and the three builders take it unchanged: the first dictionary is empty (the
  project's alignment is the default of every csv), and an alignment a member stored for itself
  ("This csv and TEM dataset only") comes back as overrides of that member's wafers, under its
  wafers' own overrides.
- `tem_coverage` is the die-level alignment the owner asks for before any training: one row per
  wafer of the TEM dataset and of the SEM side, with `LOTID, WAFERID, SOURCE, n_tem_dies, n_matched,
  unmatched (list of (x, y)), n_sem_dies, note`. A TEM die is matched when a member has that lot,
  wafer and die. `note` says why not when it is not: "no csv has this wafer", "wafer found, die
  (3, -1) is not in it", "TEM has no lot or wafer and the collection has N wafers".
- A TEM dataset may be built from several files (one TEM csv per wafer is as usual as one for all):
  `append_tem_values` adds the long-form rows of another file to an existing dataset (same structure
  names, or `WorkspaceError` naming the difference; a die already present is replaced and counted in
  the returned frame's warnings as `replace_tem_values` does). When a TEM file has no lot or wafer
  column, `sniff_tem_csv` proposes `default_lot` / `default_wafer` from the file's path against the
  project's known wafers, as the image folders do.
- Workspace schema version 3 (tables for the collections); a version 2 workspace is migrated on
  opening with every row and id kept.

**The main feature (decision D-32; the owner, 2026-12-15: "TEM has a main feature that corresponds
to it, so we choose one main feature and align it with TEM automatically").**

```python
class Workspace:
    def set_main_feature(self, tem_dataset_id: int, feature: Optional[str],
                         carearea: Optional[str] = None) -> None       # None clears it
    def main_feature(self, tem_dataset_id: int, carearea: Optional[str] = None) -> Optional[str]
    def main_features(self) -> pd.DataFrame        # tem_dataset_id, tem_name, carearea, feature, set_at

def suggest_main_feature(df: pd.DataFrame, features: Sequence[str], tem: pd.DataFrame,
                         top: int = 5, cancel=None, progress=None) -> pd.DataFrame      # [thread]
    # feature, group, r2, r2_chance, margin (r2 - r2_chance), spec (the best candidate), n_dies:
    # best first; the frame is of one care area (D-27)
```
- The main feature is the project's name of the feature (after the name map), stored per TEM
  dataset and care area; `carearea=None` as on the alignment methods. A stored alignment records
  the feature it was found with (`alignment_rows` / `project_alignment_rows`: column `feature`,
  empty for a pooled search), so the UI can say when the main feature changed since.
- `suggest_main_feature` runs the existing search once per feature (or once per group with the
  per-feature scores it already has) and ranks by the margin over the chance level, not by R2
  alone; budget: 12 features, 24 dies with TEM, under 1 s. A site-average feature is scored as kind
  `die` (one value per die against the die's TEM) and is marked so: it can be a main feature only
  at the DIE level.
- `semlab.ml`: `ValidationConfig.main_feature: Optional[str] = None` and
  `SelectionConfig.keep: Sequence[str] = ()` (features every fold keeps, counted in `n_features`);
  with a main feature the baselines gain `main_feature` (a ridge on it alone, the same folds),
  beside `mean` and `best_single`. The record's `data["main_feature"]` is written by the UI.

Accepted as built (2026-12-15, builder-data W3-data-collections, decisions D-25, D-27, D-29). These
hold over the text above where they differ:

- `load_sem_collection(collection_id, features="common", cancel=None, progress=None,
  carearea=None)`: with `carearea` only that care area's rows are stacked.
  `collection_careareas(collection_id) -> List[str]` (natural order).
  `guess_tem_wafer(path) -> Tuple[Optional[Tuple[str, str]], str]` (the wafer proposed for a TEM
  file without lot or wafer, and the reason); `sniff_tem_csv` does not call it, the UI does.
- `append_tem_values` returns the dataset's long frame, the replaced dies in `attrs["warnings"]`;
  the file may hold fewer structures than the dataset, more raises.
- An empty lot and wafer take the dataset name as `WAFERID` only in a collection of more than one
  member, so a project of one csv without lot or wafer still matches a TEM file without them.
- `alignment_rows` and `project_alignment_rows` gain a last column `carearea`; `tem_coverage`
  returns `attrs["warnings"]` and `attrs["carearea"]`.
- `carearea=None` on the alignment methods is the csv's (or collection's, or project's) only care
  area and raises `DataError` naming them when there are several. For the project it is worked out
  over every SEM csv that is not missing, summarising what was not yet summarised, so the answer
  does not depend on which summaries happen to exist.
- A feature name holding `@` is refused by the search and the builders (a pivoted frame).
- **The fault D-27 closed, found in the code:** a location group's key is a hash of its feature
  names, and filtering by care area keeps the names, so two care areas of one csv had the same
  keys and the project's alignment made on one was used for the other as "project". A test holds
  the keys equal and the alignment absent under the other care area at every level.
- With `features="union"` a member lacking a feature no longer splits the group or loses it (the
  group key is the union's; the builders take a group's points from any of its features).
- `LOADER_VERSION` is "3" (`SemTable.sources`; the care-area and wafer spelling). Every csv is read
  again once. `SRCROW` (decision D-28) is not in it and will move it to "4".
- Measured: 20 members of 30,000 rows from warm caches in 0.29 s; the stacked frame is 281 MB
  (`memory_usage(deep=True)`), 96 MB of it the 20 float64 features and most of the rest the text
  columns `LOTID`, `WAFERID`, `CAREAREA`, `SOURCE` held per row. To change (W3-data-inference): make
  those four categorical in the stacked frame, with the builders' merges checked on categoricals.

---

## 2. `semlab.ml`

Everything below is importable from `semlab.ml`.

### 2.1 Errors

```python
class MlError(Exception): ...      # str(e) fit to show the user (too few groups, no usable feature...)
class Cancelled(Exception): ...
```

### 2.2 Validation

```python
SCHEMES = ("LOFO", "LODO", "LOWO")
DEFAULT_ALPHAS = tuple(float(a) for a in np.logspace(-3, 3, 13))

def group_labels(df: pd.DataFrame, scheme: str, site_scope: str = "wafer") -> np.ndarray
```
String labels, one per row: `LOWO` is `LOTID|WAFERID`; `LODO` is `LOTID|WAFERID|XINDEX|YINDEX`; `LOFO`
(Leave-One-Site(FoV)-Out) is `LOTID|WAFERID|SITE` with `site_scope="wafer"` (one field of view) and
`SITE` alone with `site_scope="number"` (the same site number on every wafer is one group). Rows with
`SITE == -1` under `LOFO` each get their own group (`"?<row position>"`). Unknown scheme: `MlError`.

```python
@dataclass
class SelectionConfig:
    method: str = "auto"                 # 'none' | 'auto' | 'forward'
    max_features: Optional[int] = None   # cap on what is kept; None: no cap beyond the method's own
    corr_prune: float = 0.98             # |r| above which one of two features is dropped (auto, forward)
    k_grid: Tuple[int, ...] = (1, 2, 3, 5, 8, 12, 20, 30)   # sizes tried by 'auto'

@dataclass
class ValidationConfig:
    scheme: str = "LODO"
    alphas: Tuple[float, ...] = DEFAULT_ALPHAS
    standardize: bool = True
    max_missing: float = 0.2             # a feature with a larger NaN fraction is dropped before validation
    site_scope: str = "wafer"
    selection: SelectionConfig = field(default_factory=SelectionConfig)
    def to_dict(self) -> Dict[str, Any]: ...
    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "ValidationConfig": ...

@dataclass
class PreparedData:
    X: np.ndarray               # float64, (n_rows, n_features), NaN allowed
    y: np.ndarray               # float64, no NaN
    feature_names: List[str]
    groups: np.ndarray          # labels of group_labels for the kept rows
    row_index: np.ndarray       # positions of the kept rows in the frame given
    dropped_features: Dict[str, str]    # name -> reason ('missing 34 %', 'constant', 'not numeric')
    n_dropped_rows: int                 # rows without a target or without any feature value

def prepare_xy(df: pd.DataFrame, features: Sequence[str], config: ValidationConfig,
               target: str = "TEM") -> PreparedData                                  # [thread]
```
Raises `MlError` when no row or no feature is left, or when fewer than 2 groups remain.

```python
@dataclass
class FoldBatch: ...            # opaque and picklable: X, y, names, config, and the folds of this batch

@dataclass
class FoldResult:
    group: str
    test_index: np.ndarray      # positions into PreparedData rows
    y_true: np.ndarray
    y_pred: np.ndarray
    n_train: int
    alpha: float
    selected: List[str]
    train_rmse: float

@dataclass
class FinalModel:
    features: List[str]         # the selected features, in order
    coef: np.ndarray            # per feature, in the feature's own units
    coef_std: np.ndarray        # per feature, for standardised inputs (comparable sizes)
    intercept: float
    alpha: float
    impute: np.ndarray          # the median used for a missing value, per feature
    x_mean: np.ndarray
    x_scale: np.ndarray
    def to_dict(self) -> Dict[str, Any]: ...
    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "FinalModel": ...

@dataclass
class ValidationResult:
    scheme: str
    config: ValidationConfig
    n_rows: int
    n_groups: int
    n_features_in: int
    metrics: Dict[str, float]           # r2, rmse, mae, bias, pearson_r, train_rmse, rmse_fold_mean, rmse_fold_std
    predictions: pd.DataFrame           # row (position in the frame given to prepare_xy), group, y, y_pred, residual
    folds: pd.DataFrame                 # group, n_train, n_test, alpha, n_selected, rmse, train_rmse
    selection: pd.DataFrame             # feature, frequency (share of folds that selected it), in_final,
                                        # coef, coef_std ; sorted by frequency then |coef_std|, descending
    final_model: FinalModel
    dropped_features: Dict[str, str]
    warnings: List[str]
    duration_s: float

def make_fold_batches(data: PreparedData, config: ValidationConfig, n_batches: int) -> List[FoldBatch]
def run_fold_batch(batch: FoldBatch) -> List[FoldResult]                             # [process]
def fit_final_model(data: PreparedData, config: ValidationConfig) -> FinalModel      # [process]
def combine(data: PreparedData, config: ValidationConfig, folds: Sequence[FoldResult],
            final_model: FinalModel, duration_s: float = 0.0) -> ValidationResult    # [thread]
def run_validation(df: pd.DataFrame, features: Sequence[str], config: ValidationConfig,
                   target: str = "TEM", cancel=None, progress=None) -> ValidationResult   # [thread] [process]
def predict(model: FinalModel, df: pd.DataFrame) -> np.ndarray                       # [thread]
```
`run_validation` is `prepare_xy`, every fold in the calling thread, `fit_final_model`, `combine`: the
reference path, used by tests and by a small problem. The application uses the pieces so the folds run
in the process pool: `make_fold_batches` splits the groups into at most `n_batches` batches of near
equal size (never an empty batch); the results of all batches, in any order, go to `combine`.

**The procedure of one fold** (the held-out group is never looked at before step 6):

1. Train rows are all rows of the other groups; test rows are the held-out group's.
2. Impute: each feature's `NaN` becomes the median of that feature over the train rows (0.0 when the
   train rows have none).
3. Scale (when `standardize`): subtract the train mean, divide by the train standard deviation; a
   feature whose train standard deviation is below `1e-12` is dropped for this fold.
4. Select on the train rows only (`select_features`, below).
5. Fit `sklearn.linear_model.RidgeCV(alphas=config.alphas)` on the selected train columns. That is its
   efficient leave-one-out over the train rows; the chosen alpha is `alpha_`. Use `best_score_` where a
   score is needed, never `store_cv_values`, `cv_values_` or their later names: they differ between
   sklearn releases.
6. Predict the test rows.

**Metrics** are computed on the out-of-fold predictions of all rows together: `r2 = 1 - SSE / SST` with
`SST` around the mean of all `y` (it can be negative; it is `NaN` when `SST` is 0); `rmse`; `mae`;
`bias = mean(y_pred - y)`; `pearson_r`; `train_rmse` is the mean of the folds' train RMSE;
`rmse_fold_mean` and `rmse_fold_std` are over the folds' own RMSE. A fold with one test row has an RMSE
(its absolute error) and takes part like any other.

**The final model** is steps 2 to 5 on all rows. Its `coef` and `intercept` are converted back to the
features' own units, so `predict` is impute, then `intercept + X @ coef`.

**Two levels (decision D-12).** A model is trained at one level, `STR` (one row per TEM structure) or
`DIE` (one row per die), and evaluated at both under the same folds. The two frames come from
`semlab.data` (`build_model_table`, `build_die_table`) and share key columns and feature names.

```python
LEVELS = ("STR", "DIE")

# ValidationConfig gains:
#     level: str = "STR"            # the level the model is trained at
# FinalModel gains:
#     level: str = "STR"
# ValidationResult gains:
#     level: str
#     cross: Optional[CrossLevel]   # None when no frame of the other level was given

@dataclass
class CrossLevel:
    level: str                  # the level evaluated at: the one the model was not trained at
    how: str                    # 'aggregate' (trained STR, scored DIE) | 'apply' (trained DIE, scored STR)
    metrics: Dict[str, float]   # r2, rmse, mae, bias, pearson_r, n_rows, n_groups
    predictions: pd.DataFrame   # row (position in the other frame), group, y, y_pred, residual
    warnings: List[str]

def run_validation(df, features, config, target="TEM", cancel=None, progress=None,
                   other: Optional[pd.DataFrame] = None) -> ValidationResult
def make_fold_batches(data, config, n_batches, other: Optional[pd.DataFrame] = None) -> List[FoldBatch]
def combine(data, config, folds, final_model, duration_s=0.0,
            other: Optional[pd.DataFrame] = None) -> ValidationResult
def die_keys(df: pd.DataFrame) -> np.ndarray       # 'LOTID|WAFERID|XINDEX|YINDEX' per row

@dataclass
class LevelComparison:
    scheme: str
    table: pd.DataFrame     # 4 rows: trained ('STR'|'DIE'), evaluated ('STR'|'DIE'), r2, rmse, mae, bias, n_rows, n_groups
    str_result: ValidationResult
    die_result: ValidationResult
    messages: List[str]

def compare_levels(str_result: ValidationResult, die_result: ValidationResult) -> LevelComparison
```
- `df` is the frame of `config.level`; `other` is the frame of the other level, for the same run.
  Without `other` everything is as before and `cross` is `None`.
- **Folds are made of whole dies at both levels.** `config.scheme` under `level="DIE"` is `LODO` (one
  die out) or `LOWO`; `LOFO` is accepted only when every die has one site (it is then LODO), else
  `MlError`. Under `level="STR"` with `other` given, a scheme whose groups cut through a die (LOFO
  with several sites per die) still runs, and `cross` is `None` with the warning that a die-level
  score needs die-wise folds.
- **Trained STR, scored DIE (`how="aggregate"`)**: for each die of `other` that has a `TEM` and at
  least one out-of-fold STR prediction, the die's prediction is the mean of its STR predictions; `y`
  is the die's `TEM` in `other`. This asks whether structure-level modelling gets the die mean right.
- **Trained DIE, scored STR (`how="apply"`)**: each fold's model (its own imputation, scaling,
  selection and ridge, all from the training dies' DIE rows) predicts the STR rows of `other` that
  belong to the held-out dies; `y` is their `TEM`. This asks what is lost when only a die mean of TEM
  is known. A FoldResult carries these rows' predictions (`cross_index`, `cross_pred`), so the batched
  path and the reference path agree to `1e-9`.
- Metrics of `cross` are computed like the others, on its rows together.
- **Smallest sizes.** `prepare_xy` raises `MlError` under 2 groups as before. A `DIE` run with fewer
  than 3 dies with TEM raises `MlError("A DIE-level model needs at least 3 dies with TEM; this data
  has N.")`: with 2, each fold would train on one point. Warnings: fewer than 8 dies with TEM at
  `DIE` level ("N dies: N points; this score means little"); `how="apply"` when more than 5 % of the
  STR feature values lie outside the range of the DIE training rows ("the die model is applied
  outside the range it was trained on").
- `compare_levels` takes the two results of one scheme, both with `cross`, and returns the four rows
  of the table in `requirements.md` section 4. It raises `MlError` when the two were not run on the
  same dies (the sets of die keys with TEM differ) or the same scheme.
- `predict(model, df)` is unchanged and takes a frame of either level: a `STR` model on DIE rows, a
  `DIE` model on STR rows. It never refuses; the caller says which was which.
- Budget: a DIE-level run on 50 dies is under 2 s for the three schemes (1 s until D-36: auto with
  the ranking redone per held-out unit measures 1.06 to 1.34 s at 40 features); `other` adds under 10 % to an
  STR run on 30,000 rows.

Accepted as built (2026-12-14, builder-ml W2d-ml-levels): `ExperimentStore.link_pair(a, b)` writes
`data["pair"]` of both once both are saved; `FoldResult` also carries `cross_outside` and
`cross_values`, `PreparedData` gains `dies` and `info`; the group and die counts are checked before
anything else, so one die gives the "at least 2 groups" error at both levels; extra warnings for one
die per fold, for schemes that coincide, and for "nothing could be scored at the other level";
`compare_levels` takes "the same dies" as the die-frame rows both results scored. Measured on 24 dies
of 20 structures under LODO: `str_str` 0.953, `str_die` 0.925, `die_die` 0.950, `die_str` 0.756.

**The range note replaces the range warning** (main's decision on builder-ml's request): structure
values always spread wider than the die means a DIE model was trained on (46 % outside on the test
frame), so a warning at 5 % would fire on every real run and teach the user to ignore warnings.
`CrossLevel` instead carries `spread: float`, the median over the selected features of
`sd(STR values) / sd(DIE training values)`, and `outside: float` (the share outside the training
range), both shown as plain facts beside the `apply` score ("structure values spread 3.1 times wider
than the die means this model was trained on"). No warning is raised for it. The warning stays for
**prediction on another csv at the model's own level**, where values outside the training range are
not expected: `predict_report(model, df, train_range) -> Dict[str, Any]` gives `n_rows`,
`n_imputed`, `outside` (share per feature and overall) and `missing_features`; `FinalModel` gains
`x_min` and `x_max` (per feature, over the training rows) for it.

**Trained on some wafers, applied to others (decision D-25).** The owner trains on dies of several
wafers and applies the model to other dies and to wafers it never saw. Two things follow.

- The model remembers what it was trained on: `FinalModel` gains `train_wafers: List[Tuple[str, str]]`
  and `train_dies: List[Tuple[str, str, int, int]]` (lot, wafer, x, y), filled by `fit_final_model`
  from the prepared rows, stored with the experiment and read back (empty for a model stored before
  they existed, which the report then says: "this model does not know its training dies").
- `predict_report` says where each predicted row stands. Beside what it gives today, `where`: a
  frame with one row per wafer of `df`: `LOTID, WAFERID, kind, n_dies, n_rows, outside` with `kind`
  one of `trained` (the wafer has training dies), `unseen` (it has none), and for a `trained` wafer
  `n_dies_trained`; and a column `SEEN` for the rows of `df` (`train` for a training die, `wafer`
  for another die of a training wafer, `new` for a die of an unseen wafer), returned as an array in
  row order. `outside` is per wafer, so a wafer whose features sit outside the training range is
  named, not averaged away. A score against TEM is called validation only on rows with `SEEN` other
  than `train`.
- Which validation answers which question, in the words the UI uses: LOWO, "a wafer the model never
  saw"; LODO, "another die of the wafers it knows"; LOFO, "another site". With a different number
  of training dies per wafer the pooled score follows the largest wafers, so the summary also gives
  the mean and the worst of the per-wafer RMSE under LOWO (`rmse_fold_mean` exists; add
  `rmse_fold_max` and the group it belongs to, `worst_group`), and the folds table has `n_test_dies`.
- A learning curve over wafers (`wafer_curve`): for k = 1 .. W-1 training wafers, the RMSE on the
  held-out wafer, averaged over the held-out wafer and over up to `n_draws` random choices of the k
  (default 20, seeded): `wafer_curve(data, config, n_draws=20, seed=0, cancel=None, progress=None)
  -> pd.DataFrame` with `k, rmse_mean, rmse_lo, rmse_hi, n`. It tells the owner whether one more
  wafer of TEM would still help. Batched like the permutation test, so the UI runs it in the pool.

Accepted as built (2026-12-15, builder-ml W3-ml-unseen), over the block above where they differ:

- `predict_report` returns `where` (columns `validate.WHERE_COLUMNS`) and `seen`, a lowercase key
  holding the array the UI writes as its `SEEN` column; `kind` and `seen` can also be `unknown` (a
  model stored before it knew its training dies, or a frame without lot and wafer).
- `worst_group` is `ValidationResult.worst_group` and `ExperimentStore.extras(exp_id)["worst_group"]`,
  not a metric (metrics stay numbers). `metrics["rmse_fold_max"]`; folds column `n_test_dies`.
  No per-fold R2 is given: a held-out wafer of one die has none worth showing, and its RMSE is said
  to be that die's. A warning says when the wafers' die counts differ by 3 times or more.
- `wafer_curve`: `n_draws` counts draws per k (the held-out wafers take turns; every pair is drawn
  when there are no more than `n_draws`); `rmse_lo` / `rmse_hi` are the 10th and 90th percentile;
  extra column `dies_mean`; every draw in `attrs["draws"]`. Pool path:
  `make_wafer_curve_batches`, `run_wafer_curve_batch`, `wafer_curve_result`. Measured with 128
  draws: 8 wafers of 3,750 rows in 1.30 s on one thread, 1.57 s over 8 workers.
- **Two faults found on unequal wafers, both fixed.** (1) Under LOWO the selection score left out
  dies, so a feature that is constant within a wafer looked predictive: 5.75 noise features per
  fold and R2 -2.85 on 30,000 rows, against 2.12 and 0.60 with wafers left out (ceiling 0.80).
  (2) The bootstrap's R2 of a resample that drew a one-die wafer several times divided by rounding
  noise (lower bound -7e11); such a resample is now left out and counted in a warning.
- **The inner choices leave out what the scheme holds out (decision D-30).** Section 2.3's "the
  selection score leaves out whole dies" becomes: the selection score, and the choice of alpha,
  leave out the unit the scheme holds out: wafers under LOWO when the training rows hold 3 or
  more, else dies, else rows, with a fold note at each fallback. For alpha this is
  `ValidationConfig.alpha_by: str = "scheme"`; `"rows"` is RidgeCV's own leave-one-row-out, kept as
  the named alternative. As built before this, alpha was always chosen by rows, and with a TEM
  offset per wafer it took 0.01 to 0.3 in every fold, which left large coefficients on the noise
  features that got in. To build (W3-ml-registry): `alpha_by`, from the per-group statistics
  `_GroupLoo` already has, with a test at 30,000 rows and the two settings compared.

**Scale.** The owner's modelling table reaches 30,000 rows (600 structures by 50 dies) with 12 to 40
features, and LODO then has 50 folds that each train on 29,400 rows. Every step must be sized for
that: leave-one-out scores come from the feature-by-feature Gram matrix or an SVD of the tall matrix,
never from an n-by-n matrix; `forward` and `auto` reuse one decomposition per fold where they can; a
fold batch carries `X` once, not once per fold. Budgets (one process, this machine): the three schemes
with `auto` on 30,000 by 12 in under 30 s, on 30,000 by 40 in under 90 s, and `forward` on 30,000 by 40
in under 5 minutes. A timing on fewer rows does not count.

**Warnings** in the result: fewer than 5 groups; more features than train rows in some fold; `r2` below
0; a chosen alpha at either end of the grid in more than half the folds.

### 2.3 Feature selection

```python
def select_features(X: np.ndarray, y: np.ndarray, config: SelectionConfig,
                    alphas: Sequence[float]) -> List[int]                            # [process]
```
`X` is imputed and scaled train data. Returns the indices of the columns to keep, in the order chosen
(most useful first), never empty.

- `none`: every column, in the given order (`max_features` truncates after ranking by `|r|` with `y`).
- `auto`:
  1. Rank the columns by `|Pearson r|` with `y`, descending.
  2. Prune: walk the ranking and drop a column whose `|r|` with an already kept column exceeds
     `corr_prune`.
  3. For each `k` in `k_grid` that is at most the number of columns left (and that number itself), fit
     `RidgeCV(alphas)` on the first `k` and read its leave-one-out mean squared error
     (`-best_score_`). Keep the smallest `k` whose error is within 2 % of the lowest.
  4. `max_features` caps `k`.
- `forward`: after the same pruning, start empty and add the column that lowers the leave-one-out mean
  squared error of `RidgeCV` most; stop when the best addition improves it by less than 1 %, or at
  `max_features` (default 20), or when no column is left.

**A fixed number of features, a per-fold record, and every combination (decision D-14; the owner,
2026-12-14).** The user ticks the candidate features (the pool) and may ask for exactly `k` of them.

```python
# SelectionConfig gains:
#     n_features: Optional[int] = None   # exactly this many (fewer only when the pool is smaller after pruning)
#     method also takes 'best'           # the best subset of the pool by the selection score

# FoldResult gains:
#     coef: np.ndarray        # of the selected features, in the features' own units
#     coef_std: np.ndarray    # for standardised inputs
#     intercept: float
# ValidationResult gains:
#     fold_features: pd.DataFrame   # long: group, feature, selected (bool), rank, coef, coef_std
#     baselines: pd.DataFrame       # name ('mean', 'best_single:<feature>'), r2, rmse, mae
#     ci: Dict[str, float]          # r2_lo, r2_hi, rmse_lo, rmse_hi, level (0.95), n_boot ; NaN under 3 groups
# ValidationResult.selection gains the columns:
#     rank_mean, coef_mean, coef_sd, sign_agreement    # over the folds that selected the feature

@dataclass
class CombinationConfig:
    sizes: Tuple[int, ...] = (1, 2, 3)        # subset sizes to score
    must_include: Tuple[str, ...] = ()        # features every subset holds (they count in its size)
    max_combinations: int = 20000

def count_combinations(n_features: int, config: CombinationConfig) -> int
def make_combination_batches(data: PreparedData, config: ValidationConfig, combos: CombinationConfig,
                             n_batches: int) -> List[Any]                             # picklable
def run_combination_batch(batch: Any) -> pd.DataFrame                                # [process]
def evaluate_combinations(data: PreparedData, config: ValidationConfig, combos: CombinationConfig,
                          cancel=None, progress=None) -> pd.DataFrame                # [thread] [process]

@dataclass
class PermutationResult:
    observed_r2: float
    null_r2: np.ndarray        # one out-of-fold R2 per permutation
    p_value: float             # (1 + number of null >= observed) / (1 + n)
    n: int
def run_permutation_batch(batch: Any) -> np.ndarray                                  # [process]
def permutation_test(data: PreparedData, config: ValidationConfig, n: int = 200, seed: int = 0,
                     cancel=None, progress=None) -> PermutationResult                # [thread] [process]
```
- **`n_features = k`**: `auto` keeps the first `k` of its pruned ranking; `forward` adds until it has
  `k` and does not stop early; `best` scores every subset of size `k` of the pruned pool when there
  are at most 5,000 of them and takes the lowest selection score, else it is `forward` with a warning
  saying so. With `n_features=None`, `best` tries sizes 1 to `max_features` (default 4) under the
  same cap. All of it runs inside each training fold, like every selection.
- **`fold_features`** has one row per fold and per feature offered: whether the fold selected it, the
  order in which it was chosen (`rank`, 1 first, `NaN` when not selected) and its coefficients (`NaN`
  when not selected). It is what the stability of a feature across folds is read from:
  `frequency` (share of folds), `rank_mean`, `coef_mean`, `coef_sd` and `sign_agreement` (share of
  the selecting folds whose coefficient has the sign of the final model's) in `selection`.
- **`baselines`**, computed in every run from the same folds at no real cost: `mean` predicts the
  training rows' mean (its R2 is at or below 0 by construction; its RMSE is the number to beat) and
  `best_single` is the one-feature ridge of the feature chosen inside each fold. A warning is added
  when the model's RMSE is not below `best_single`'s.
- **`ci`**: a bootstrap over groups (2,000 resamples of the groups with their out-of-fold predictions,
  seed 0) of R2 and RMSE, 2.5th and 97.5th percentile. Under 3 groups it is `NaN` and a warning says
  why. A die is the unit that repeats, so rows are never resampled one by one.
- **`evaluate_combinations`** scores every subset of the pool of the sizes asked: one row per subset
  with `features` (the names joined with `;`), `k`, `r2`, `rmse`, `mae`, `bias`, `alpha` (the median
  over folds) and `rank` (1 is the lowest RMSE), sorted by `rank`. A subset's numbers equal
  `run_validation` with `selection.method="none"` on exactly those features, to `1e-8`: the same
  folds, imputation and scaling from the training rows, alpha chosen inside each fold. It builds what
  it needs once per fold for all features and reads each subset from that; it never refits from the
  rows per subset. More subsets than `max_combinations` raises `MlError` with the count, before any
  work. **Budgets (changed 2026-12-14, decision D-21):** on a modelling table of the size TEM gives
  (a row or a column of one die, by the dies with TEM: 480 rows on `real`), 12 features with sizes 1
  to 4 (793 subsets) under 5 s; measured 1.65 s. On 30,000 rows it is a long job, not an instant
  one: measured 793 subsets in 209.6 s in one process and 100.4 s over 8 workers, 10,700 subsets
  about 2,850 s. The first text asked for 10 s and 60 s there, which cannot hold together with "equal
  to `run_validation` to `1e-8`": `RidgeCV` picks alpha by its exact leave-one-row-out error, and that
  needs one pass over the training rows for every alpha, subset and fold. **Exactness is kept**: a
  row of the table is a number the user can reproduce with a run. The job reports progress per batch
  and stops at `cancel`; the caller shows the count and, from the first batch, the time left.
  Choosing alpha by a rule computable from the Gram block (GCV, or leaving whole dies out) would meet
  the first budgets; it is not built, and would be a named option whose table says so, never a
  silent change.
- **What the combination table is not.** The best of many subsets is chosen by the same folds that
  score it, so its score is optimistic. The frame carries that in `attrs["note"]` and the UI shows
  it. The honest number is a run whose selection happens inside each fold (`auto`, `forward`, `best`).
- **`permutation_test`** reruns the validation of `config` with `y` shuffled over the kept rows
  (`numpy.random.RandomState(seed)`), `n` times, and compares the observed out-of-fold R2 with them.
  It answers "could this score be chance", which matters most when few dies have TEM. Budget: 200
  permutations on 1,500 rows by 12 features with `auto` under 60 s over the pool; it reports progress
  and stops at `cancel`.

`forward` may score a candidate set with any calculation that equals `RidgeCV`'s leave-one-out mean
squared error (`-best_score_`) to `1e-8`; as built it uses one SVD per set (`select.loo_mse_fast`).

Accepted as built (2026-12-14, builder-ml W2e-ml-selection), call shapes above kept:

- Measured: with `n_features=3` on 30,000 rows, `auto` 2.43 s, `forward` 2.23 s, `best` 4.49 s; every
  fold and the final model keep exactly 3; a pool smaller than k keeps the pool and says so.
  `n_features` is ignored by method `none`. Baselines and interval add 3.95 % to a 1.70 s run.
  Permutation test: 200 permutations on 1,500 rows in 20.7 s over 4 workers.
- For the pool path: `rank_combinations(frames) -> DataFrame` joins the batches' frames and ranks
  them; `make_permutation_batches(...)`, `observed_r2(...)` and `permutation_result(...)` make the
  batches of a permutation test and join their results. Their signatures are in the module
  docstrings of `semlab/ml/combos.py` and `semlab/ml/permute.py`.
- `predict_report(model, df, level=None)`: no range warning when `df` is at the other level; the
  result also holds `n_imputed_values` and `warnings`; `outside` is `{"per_feature", "overall"}`. It
  warns only at the model's own level and when more than 5 % of the values lie outside the range the
  model was trained on.
- `select_features(..., notes=)`; `FoldResult` also holds `single_feature`, `single_pred`,
  `train_mean`, `notes`. `best_single` is the one-feature ridge of the fold's feature with the
  largest |r| (whatever the selection method), and the table names it after the feature most folds
  chose.
- A combination's `alpha` is the median over the folds that have one (a fold in which every column
  of the subset is constant has none). `coef_sd` is the population standard deviation.
- `imgfeat.CHANNELS` is gone (D-15): the columns of `site_feature_table` follow the order in which
  the channels first appear in the index, named `IMG_<channel>_<feature>`.

Accepted as built (2026-12-14): `predictions.residual` is `y - y_pred` (so `bias` is minus its mean);
`rmse_fold_std` is the population standard deviation; a feature constant within a fold's train rows is
dropped also when `standardize=False`; `prepare_xy` gives the reason `'not in table'` for a named
feature the frame lacks.

**The selection score leaves out whole dies (accepted as built, 2026-12-14, builder-ml W2b-ml-scale).**
At the owner's scale the leave-one-row-out score is wrong for a feature that is constant within a die
(a `single` group, a die aggregate, an image feature): the die's other 599 rows vouch for it. Measured
on 30,000 rows with a per-die TEM offset: 23 of 24 die-level noise features were let in and LOWO R2
fell to -1.45; with whole dies left out it is 0.77 against a ceiling of 0.81.

- `select_features(X, y, config, alphas, groups=None)`: with `groups` given and at least 3 of them,
  `auto` and `forward` score a candidate set by leave-one-group-out ridge error over the training rows
  (exact, from per-group sums; equal to brute force to `1e-9`); without, by the leave-one-row-out
  error that equals `RidgeCV`'s `-best_score_` to `1e-8`. One decomposition per fold serves every
  candidate set.
- The validation passes the dies of the training rows: `PreparedData.selection_groups` and
  `FoldBatch.selection_groups` (optional fields, last; the scheme's groups when the frame has no die
  columns).
- A warning names the die-level features the final model keeps and says their effect rests on the
  number of dies, not of rows.
- Known limit, accepted: with 50 dies a few of many die-level noise features still pass by chance
  (3 of 24 on the test frame). The warning is the answer in version 1; a stricter rule waits for the
  owner's data.
- The parent process sets `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to `1`
  before it creates the process pool (the application, and any test that spawns one): on this machine
  a threaded OpenBLAS made small solves about 100 times slower beside other busy processes.

Selection runs inside each training fold, so the held-out group never influences it. The share of folds
that selected a feature (`ValidationResult.selection.frequency`) is the stability the UI shows.

**Auto selection prunes backwards (decision D-34, main's; W3-ml-select-prune as built).** Auto ranks
by correlation and tries the top 1, 2, 3, 5, 8, 10...; a true feature ranked 6th then drags five noise
features into the formula the owner copies (on `per_wafer`, one TEM die decided between 3 and 8
features). So after the top k is chosen by the inner error:
- features are dropped one at a time while the smaller set's inner error stays within a margin of
  the best: the standard error of the **paired difference** per held-out unit (the smaller set's
  error minus the best set's, weighted by unit size), never less than `prune_floor` (2 % of the
  lowest inner error); with fewer than 10 held-out units the floor alone. The plain standard error
  of the best set is not used: on wafers with an offset no feature explains it is mostly that
  offset, shared by both sets, and it threw a true feature out.
- The main feature (`SelectionConfig.keep`) is never dropped, one feature always stays, and nothing
  is pruned when the user asks for an exact number of features. Each step scores every drop-one
  candidate from one batched inverse (no solve per candidate).
- `SelectionConfig.prune: bool = True`, `prune_floor: float = 0.02`. `FoldResult` and `FinalModel`
  gain `k_ranked`, `pruned`, `inner_before`, `inner_after` (the same four columns follow `selected`
  in `result.folds`); `FinalModel.prune_note` is the sentence for the user. An old record reads
  back with pruning off.
- The result warns on a feature of the final model that fewer than half of the folds selected:
  "X is in the final model but was selected in 2 of 5 folds: its place in the formula rests on the
  rows of this run, not on what the folds agree on."
- Measured by builder-ml on `per_wafer` (LOWO, truth 2.5 / 0.8 / 1.5, noise 0.30): with six wafers
  the model is unchanged (2.478, 0.847, 1.524; RMSE 0.3018) and every fold now keeps the true
  three (before: 3, 3, 3, 8, 5, 8); without the one-die wafer the final model is the true three
  (2.469, 0.871, 1.529; RMSE 0.3044) where it was 8 features. A weak true feature (coefficient
  0.20 at unit noise) is kept in 5 of 5 seeds; at 0.10 it is mostly dropped.
- Known cost, accepted: under LODO a feature that is constant per wafer works as a wafer label,
  because the held-out die's wafer is in training; pruning may remove it (on the wafer-offset test
  frame LODO R2 0.430 to 0.349 while LOWO rose 0.443 to 0.555). The score that matters for the
  owner's use, a wafer the model never saw, is LOWO; `prune=False` is the switch.

**The inner error of auto is honest (decision D-36, main's; W3-ml-nested-rank as built).** Until then
auto ranked by correlation on all training rows and scored prefixes of that one ranking, so the units
that scored a feature set had helped choose it. Seen in the window on `sample_data` (24 TEM dies,
LODO) with 31 image columns of noise, one value per site: five noise columns kept, inner RMSE 0.48,
validated 0.819, worse than the main feature alone (0.742). Now:

- Auto (`SelectionConfig.nested_rank=True`, the default) scores each k with the ranking redone
  without each held-out selection unit: |r| from the other units, the top-k pool walked again, the
  unit scored with its own columns. The final model of a fold ranks once on all its training rows,
  which is right because nothing it reports is scored on those rows.
- k goes up the grid from the smallest; a larger k replaces the current one only when it lowers the
  inner error by more than max(paired SE, `prune_floor` x current), the floor alone under 10 units.
- Pruning (`prune=True`) is one backward pass in a fixed order over the chosen top k, `keep`
  excepted; a feature is dropped when removing it from every unit's set leaves the inner error
  within the same margin of the reference. (A greedy best-of-candidates search on the nested score
  was tried and searched noise subsets; "the smallest k within one SE of the lowest" was tried and
  chose k = 1 wrongly.)
- `nested_rank=False` is the auto of D-34 (one ranking on all training rows); a record stored
  before D-36 reads back False, and the window sends the field explicitly.
- `ValidationResult.reference_check` (`semlab.ml.ReferenceCheck`) says whether the selected model
  beats the main feature alone (else the best single feature): `not_better`, `reference`
  ('main_feature' or 'best_single'), `feature`, `model_rmse`, `reference_rmse`, `diff_mse`,
  `se_diff_mse` (paired over the held-out groups, NaN under 10), `n_groups`; None without either
  baseline; `extras(id)["reference_check"]` gives it as a dict for a stored run (None for a run
  saved before D-36). The window puts an action on it ("Use the main feature alone").
- Measured by builder-ml (before / after): noise case, 24 dies by 16 rows, 2 true features and 31
  die-constant noise columns, LODO, 20 seeds: a noise column in the final model in 9 / 2 of 20
  seeds, mean validated RMSE 0.671 / 0.614 against 0.682 for the main feature alone, a seed worse
  than the main feature by more than one paired SE 1 / 0. `sample_data` with 31 image columns:
  validated RMSE 0.928 / 0.626 (main feature alone 0.742), every fold keeps the two true features.
  `per_wafer`: the true three with and without LOT03-W01, as before. A real die-level column is
  found in 5 of 5 seeds. Cost: 30,000 rows by 12 features, three schemes 2.54 / 2.85 s (budget
  30 s); by 40 features 6.84 / 8.14 s (budget 90 s); the DIE run of 50 dies by 40 features, auto
  0.47 / 1.17 s (its budget is 2 s since this change, section 2.2).
- What it does not promise: 2 of 20 noise seeds still keep a noise column. With many candidate
  columns and few TEM dies no selection is safe; `reference_check` is the guard that says so.

### 2.4 Image features

```python
@dataclass
class ImageFeatureConfig:
    stats: bool = True
    pca_components: int = 8        # 0 turns PCA off
    thumb_size: int = 64           # side of the square the image is reduced to for PCA
    crop_bottom: int = 0           # rows removed from the bottom (the data bar)
    glcm_levels: int = 16
    def to_dict(self) -> Dict[str, Any]: ...
    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "ImageFeatureConfig": ...

STAT_NAMES: Tuple[str, ...]        # the keys image_stats returns, in order

def image_stats(path: str, config: ImageFeatureConfig) -> Dict[str, float]           # [process]
def image_vector(path: str, config: ImageFeatureConfig) -> np.ndarray                # [process]

@dataclass
class PcaResult:
    scores: np.ndarray                     # (n_images, n_components)
    explained_variance_ratio: np.ndarray
    components: np.ndarray                 # (n_components, thumb_size ** 2)
    mean: np.ndarray

def fit_pca(vectors: np.ndarray, n_components: int) -> PcaResult                     # [thread]

@dataclass
class ImageFeatureResult:
    features: pd.DataFrame                 # one row per image: path, then the feature columns
    columns: List[str]
    pca: Optional[PcaResult]
    failed: Dict[str, str]                 # path -> why it could not be read

def extract_image_features(paths: Sequence[str], config: ImageFeatureConfig,
                           cancel=None, progress=None) -> ImageFeatureResult         # [thread] [process]
def assemble_image_features(paths: Sequence[str], stats: Sequence[Optional[Dict[str, float]]],
                            vectors: Sequence[Optional[np.ndarray]],
                            config: ImageFeatureConfig) -> ImageFeatureResult        # [thread]
def site_feature_table(features: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame  # [thread]
```
- `image_stats` reads the image itself with Pillow (it must not import `semlab.data`), crops, and works
  on the image scaled to 0..1 between its 1st and 99th percentile. Its keys, all floats:
  `mean, std, skew, kurtosis, p05, p50, p95, entropy` (of a 64-bin histogram), `grad_mean, grad_std`
  (Sobel gradient magnitude, `scipy.ndimage`), `lap_var` (variance of the Laplacian, a sharpness
  measure), `fft_b0 ... fft_b7` (share of spectral power in 8 radial bands of equal width, the DC term
  left out), `glcm_contrast, glcm_homogeneity, glcm_energy, glcm_correlation` (grey-level co-occurrence
  at `glcm_levels` levels, offsets (0,1) and (1,0) averaged, computed with numpy). Raises `MlError` for a
  file that cannot be read.
- `image_vector` returns the image reduced to `thumb_size` square (Pillow, bilinear), scaled the same
  way, flattened, float32.
- `fit_pca` uses `sklearn.decomposition.PCA` (`svd_solver="randomized"`, `random_state=0`) with
  `min(n_components, n_images - 1, thumb_size ** 2)` components; fewer than 2 images gives zero
  components.
- `extract_image_features` is the reference path in one thread. The application runs `image_stats` and
  `image_vector` as a process map and gives the lists (`None` for a failed image) to
  `assemble_image_features`, which fits the PCA and builds the same result. PCA columns are
  `pc1 ... pcK`.
- `site_feature_table`: `index` has `path, LOTID, WAFERID, SITE, channel`. Returns one row per site,
  `LOTID, WAFERID, SITE`, then one column per channel and feature named `IMG_<channel>_<feature>`. This
  is the frame `semlab.data.join_site_features` takes.

### 2.5 The experiment record

```python
@dataclass
class ExperimentRecord:
    id: int
    name: str
    created_at: str                 # ISO 8601, local time
    scheme: str
    config: Dict[str, Any]          # ValidationConfig.to_dict()
    data: Dict[str, Any]            # what the run was fed: see below
    metrics: Dict[str, float]
    features: List[Dict[str, Any]]  # rows of ValidationResult.selection
    model: Dict[str, Any]           # FinalModel.to_dict()
    versions: Dict[str, str]        # python, numpy, pandas, scipy, sklearn, semlab
    notes: str
    tags: List[str]
    duration_s: float

class ExperimentStore:
    def __init__(self, db_path: str, artifacts_dir: str) -> None
    def save(self, name: str, result: ValidationResult, data: Dict[str, Any],
             notes: str = "", tags: Sequence[str] = ()) -> int                       # [thread]
    def list(self) -> pd.DataFrame                                                   # [thread]
        # id, name, created_at, scheme, r2, rmse, mae, n_rows, n_groups, n_features, selection, tags, notes
    def get(self, exp_id: int) -> ExperimentRecord                                   # [thread]
    def predictions(self, exp_id: int) -> pd.DataFrame                               # [thread]
    def folds(self, exp_id: int) -> pd.DataFrame                                     # [thread]
    def update(self, exp_id: int, name: Optional[str] = None, notes: Optional[str] = None,
               tags: Optional[Sequence[str]] = None) -> None                         # [thread]
    def delete(self, exp_id: int) -> None                                            # [thread]

    def save_image_features(self, name: str, result: ImageFeatureResult,
                            config: ImageFeatureConfig) -> int                       # [thread]
    def image_feature_sets(self) -> pd.DataFrame      # id, name, created_at, n_images, n_columns
    def load_image_features(self, set_id: int) -> pd.DataFrame      # path + feature columns
    def delete_image_features(self, set_id: int) -> None
```
- `data` is written by the UI and stored as it is. The UI puts in: `sem_dataset` (id, name, path, size,
  mtime), `tem_dataset` (id, name, n_values), `carearea_mode`, `carearea`, `alignments` (group key to
  spec json), `features_in` (the names offered to the model), `image_feature_set` (id or null),
  `n_rows`. That is enough to say what a result was computed from and to load the settings back.
- `save` writes every column of `result.predictions` and `result.folds` to the two csv files. Before it
  calls `save`, the UI adds the key columns of each row (`LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE,
  SITE`, looked up through `row`) to `result.predictions`, so a stored experiment can be drawn on a
  wafer map and read without the original table. `predictions(exp_id)` returns what was written.
- **Levels (decision D-12).** `ExperimentRecord` gains `level: str` (`'STR'` for records written
  before) and `cross: Optional[Dict[str, Any]]` (`level`, `how`, `metrics`, `warnings`); `list()` gains
  the columns `level`, `cross_r2`, `cross_rmse`; `save` writes `cross.predictions` to
  `experiments/<id>/predictions_cross.csv` (key columns added by the UI as for the main ones) and
  `cross_predictions(exp_id) -> pd.DataFrame` reads it (empty frame when there is none). `data` also
  holds `die_features` (`'all' | 'aligned'`) and `pair` (the id of the experiment of the other level
  from the same comparison run, or null). An existing database gains the columns without losing a row.
- **Csv files of a run (decision D-14).** `save` also writes `experiments/<id>/fold_features.csv`
  (`ValidationResult.fold_features`) and `baselines.csv`; `fold_features(exp_id)` and
  `baselines(exp_id)` read them. `folds.csv` gains `bias` and `selected` (the fold's features joined
  with `;`, in the order chosen). `metrics` holds the four `ci` values.
  ```python
  def save_combinations(self, name: str, table: pd.DataFrame, data: Dict[str, Any],
                        config: ValidationConfig, combos: CombinationConfig) -> int      # [thread]
  def combination_runs(self) -> pd.DataFrame    # id, name, created_at, scheme, level, n_combinations, sizes, best_rmse
  def load_combinations(self, run_id: int) -> pd.DataFrame
  def delete_combinations(self, run_id: int) -> None
  def save_permutation(self, exp_id: int, result: PermutationResult) -> None            # experiments/<id>/permutation.csv
  def permutation(self, exp_id: int) -> Optional[PermutationResult]
  ```
  A combination run is its own record (table `combination_run`, file `combinations/<id>.csv`): it is
  an exploration, not an experiment, and never appears among the experiments' scores.
- **Collections (decision D-25).** `data` also holds `sem_collection` (id, name) and `sem_members`
  (a list of id, name, path, size, mtime, lot, wafer: one per csv of the run), `training_wafers`
  (lot, wafer, n_dies, n_rows per wafer that gave rows) and `excluded_wafers`. `sem_dataset` stays
  for a run on one csv.
- Unknown id: `MlError`. A deleted experiment's folder is removed.

### 2.6 The model registry, its history and the formula (decision D-26)

The owner (2026-12-14): "a trained model also needs a model history and a model registry, and the
complete formula, model to feature coefficients, that can be copied directly (if it is Ridge)."

An experiment is a run and there are many; a **registered model** is the one the user chose to keep
and use, under a name, with versions. The registry does not copy a fit: a version points at the
experiment it came from and carries what is needed to apply it when that experiment is gone.

```python
STAGES = ("candidate", "in_use", "archived")

@dataclass
class ModelVersion:
    model_id: int
    name: str                       # the registered model's name, unique in the project
    version: int                    # 1, 2, 3 ... per name
    stage: str                      # one of STAGES; at most one 'in_use' per name
    created_at: str
    experiment_id: Optional[int]    # None once that experiment was deleted
    level: str                      # 'STR' | 'DIE'
    scheme: str                     # the validation the scores come from
    model: Dict[str, Any]           # FinalModel.to_dict(), with train_wafers and train_dies
    metrics: Dict[str, float]       # the experiment's, copied (r2, rmse, mae, rmse_fold_mean, rmse_fold_max ...)
    data: Dict[str, Any]            # the experiment's `data`, copied (members, TEM dataset, alignments)
    note: str

class ModelRegistry:                # same database and root as ExperimentStore
    def __init__(self, db_path: str, artifacts_dir: str) -> None
    def register(self, exp_id: int, name: str, note: str = "", stage: str = "candidate") -> ModelVersion
        # a new name makes version 1; an existing name makes its next version
    def models(self) -> pd.DataFrame
        # name, n_versions, in_use (version or None), latest, level, updated_at, rmse (of in_use, else latest)
    def versions(self, name: str) -> pd.DataFrame
        # version, stage, created_at, experiment_id, level, scheme, n_features, n_wafers, n_dies, r2, rmse, note
    def get(self, name: str, version: Optional[int] = None) -> ModelVersion      # None: in_use, else latest
    def final_model(self, name: str, version: Optional[int] = None) -> FinalModel
    def set_stage(self, name: str, version: int, stage: str) -> None
        # 'in_use' moves the name's previous in_use version to 'archived' in the same transaction
    def update(self, name: str, version: int, note: Optional[str] = None) -> None
    def rename(self, name: str, new_name: str) -> None
    def delete(self, name: str, version: Optional[int] = None) -> None           # None: the whole model
    def history(self, name: Optional[str] = None) -> pd.DataFrame
        # at, name, version, event ('registered' | 'stage' | 'note' | 'renamed' | 'deleted' | 'exported'),
        # detail (e.g. "candidate -> in_use"), experiment_id: append-only, newest first
    def diff(self, name: str, version: int, against: Optional[int] = None) -> Dict[str, Any]
        # against None: the version before it. features_added, features_removed, coefficients (frame:
        # feature, before, after, change), wafers_added, wafers_removed, n_dies (before, after),
        # metrics (frame: metric, before, after), alpha (before, after), level and scheme when they differ
    def export(self, name: str, version: int, folder: str) -> List[str]
        # model.json (ModelVersion), formula.txt, coefficients.csv: enough to apply it without semlab

def formula(model: FinalModel, style: str = "text", digits: Optional[int] = None,
            target: str = "TEM", names: Optional[Dict[str, str]] = None) -> str
def coefficient_table(model: FinalModel) -> pd.DataFrame
    # feature, coefficient, coefficient_standardised, impute, train_min, train_max, in the model's order
def evaluate_formula(text: str, df: pd.DataFrame) -> np.ndarray       # for the tests and "Check"
```
- **The formula is the model, not a rounding of it.** `FinalModel.coef` and `intercept` are already
  in the features' own units, so the formula is `TEM = intercept + sum(coef_i * feature_i)`.
  `digits=None` writes each number with the shortest text that reads back to the same float
  (`repr`), so a formula pasted elsewhere gives `predict(model, df)` to `1e-9` on rows with no
  missing value; `digits=6` is for reading. A negative coefficient is written `- 0.0456 * NAME`,
  never `+ -0.0456`. Styles:
  - `text`: `TEM = 12.3456 + 0.123456 * GLR_FSW_L0 - 0.0456 * GLR_BSW_L0`, one term per line when
    there are more than four.
  - `excel`: `=12.3456 + 0.123456*[@[GLR_FSW_L0]] - 0.0456*[@[GLR_BSW_L0]]` (structured references of
    a table whose headers are the feature names).
  - `python`: `tem = 12.3456 + 0.123456 * df["GLR_FSW_L0"] - 0.0456 * df["GLR_BSW_L0"]`.
  - `standardised`: `TEM = b0 + b1 * (NAME - mean) / scale ...`, the form in which the sizes of the
    coefficients compare.
  - Under every style except `excel`, comment lines (`#`) say what a formula alone does not: the
    model's name, version and level; alpha; the value a missing feature is replaced by (`impute`);
    the range each feature was trained on; the number of training wafers and dies. `names` maps a
    project feature name to another (the csv's source name), for a formula that is pasted next to
    the original file.
  - The care area the model was trained on (decision D-27) is in `ModelVersion.data["carearea"]`,
    in the columns of `models()` and `versions()` (`carearea`), and in the notes of the formula
    ("valid for CAREAREA = LE500 only").
  - A model that is not linear in its features has no formula: `formula` raises `MlError` saying so.
    Every version-1 model is a ridge, so this is for the future, and the UI greys the button with
    that reason instead of failing.
- `register` on an experiment without a final model, or one already registered under that name,
  raises `MlError` saying which. Deleting an experiment leaves its registered versions whole
  (`experiment_id` becomes `None`); deleting a version in use asks in the UI, not here.
- Every change writes one `history` row in the same transaction as the change. The history is never
  edited; a deleted model's rows stay, so the project can always say which model was in use when.
- All methods `[thread]`. Tables `model`, `model_version`, `model_history`; files
  `<root>/models/<name>/v<version>/` written by `export` only.

Accepted as built (2026-12-15, builder-ml W3-ml-registry, decisions D-26, D-30, D-32):

- `formula(..., info=None)` takes the facts for the comment lines that the model does not hold
  (name, version, care area, scheme, `alpha_by`, RMSE, R2, main feature and its RMSE);
  `ModelRegistry.formula(name, version=None, style="text", digits=None, target="TEM", names=None)`
  fills them and is what the UI calls.
- How a feature name is written: text and standardised, a plain ASCII name as it is, any other
  between backticks with `` \` ``, `\\` and `\xNN` escaped; Excel, `[@[name]]` with `'` before each of
  `[ ] # '`; Python, `df["..."]` with backslash, double quote and control characters escaped, the
  target `target.lower()` made an identifier. `evaluate_formula` reads the text, it never
  evaluates it as code. Measured on 12 awkward names (spaces, `@`, `-`, brackets, a leading digit,
  non-ASCII, quotes, a backslash, a backtick, `#`, a line break): every style equals `predict` to
  3.6e-14 (standardised 4.6e-14); with `digits=6` the difference is 1.7e-05.
  **Not tested in Excel itself**: the escaping of a header holding `@` or a line break, and Excel
  keeps 15 significant digits of a typed number, so the pasted Excel formula is exact to about
  1e-15 per term and not bit for bit.
- `export(name, version, folder=None)`: default `<root>/models/<name>/v<version>/` with the name
  made safe for a folder; writes `model.json`, `formula.txt`, `formula_excel.txt`,
  `formula_python.py` and `coefficients.csv` (an `(intercept)` row first).
- `ModelVersion` gains `config` (the experiment's `ValidationConfig`), `worst_group` and a
  `carearea` property; `versions()` gains `carearea`, `rmse_fold_mean`, `rmse_fold_max`, `alpha`;
  `history()` gains `model_id`, follows a model through its renames, and has the event
  `experiment_deleted`. Version numbers are never used twice within a model; a model whose last
  version is deleted is removed and its name is free. `in_use_at(name, at) -> Optional[int]` says
  which version was in use at a time. `diff` also gives `intercept`, and `carearea`,
  `main_feature`, `alpha_by` when they differ; it raises `MlError` for a version with none before.
- **`alpha_by` (D-30)**: `"scheme"` is the default. A record stored without it reads back as
  `"rows"`, which is how it was computed. The combination table, the permutation test, the wafer
  curve and both one-feature baselines follow the run's rule (so `best_single` numbers under the
  default differ from before). Ties: the first alpha within 1e-10 of the lowest error.
  - Measured on 30,000 rows, 8 wafers of 1 to 12 dies with a TEM offset each, no selection: `rows`
    R2 -3.18, per-wafer RMSE mean 2.19 and worst 8.35; `scheme` R2 0.56, 1.16 and 1.91. With Auto
    selection both give R2 0.81. **Main computed the `scheme` case again with plain sklearn (a
    standardised `Ridge`, alpha by leaving each training wafer out): R2 0.562 and the same alpha in
    each of the 8 folds.**
  - Where it is not better (20 seeds each): small frames without a wafer offset, per-wafer RMSE
    0.313 against 0.319; the DIE level with 4 wafers of 3 dies, 0.993 against 1.025. Within the
    noise of those cases.
  - Time on 30,000 x 12, three schemes: 2.3 s (`rows` 3.5 s); the combination table of 298 subsets
    under LODO 33.9 s (`rows` 59.8 s).
  - **Alpha at an end of the grid (built, W3-ml-edge).** In main's recomputation the chosen alpha
    was the lowest of the grid (0.001) in 5 folds and the highest (1000) in 3, and nothing said so.
    Now: an end is the lowest or highest value of a grid of 3 or more; the inner error there is
    compared with the next value inwards: within 1e-3 (relative MSE) it is `flat` (alpha does not
    matter at that end), else `falling` (the search stopped while the error was still dropping).
    `folds` gains `alpha_end` (`lower` / `upper` / empty) and `alpha_trend` (`flat` / `falling`)
    after `alpha`, with a fold note; the result has one warning per end with the counts and one for
    the final model; `FinalModel` gains `alpha_end`, `alpha_trend`, `alpha_note`, and the formula's
    notes carry the note under the alpha line. Under `scheme` it costs nothing; under `rows` about
    12 ms per fold that is at an end.
  - The Wide grid (25 values from 1e-5 to 1e5) brings those three folds inside the grid, and the
    validation is slightly worse, not better (R2 0.533 against 0.562; per-wafer RMSE mean 1.227
    against 1.158): so the warning says a wider grid "may fit better" and does not tell the user to
    switch. With Auto selection Wide changes nothing.
  - `metrics["main_feature_rmse"]` and `metrics["main_feature_r2"]` are on the `ValidationResult`
    itself whenever a main feature is set (NaN when the feature is not among the run's), not only
    in the store, so a result can be drawn before it is saved.
- **Main feature (D-32)**: the baseline is named `main_feature:<name>`; metrics gain
  `main_feature_r2` and `main_feature_rmse`; a warning says when the model does not beat it (a
  "not below" comparison tolerates 1e-9 relative). `SelectionConfig.keep`: None puts the kept
  features first under the cap; Auto ranks them first and never prunes them; Forward starts from
  them; Best subset scores them with each subset of the rest; more kept names than `n_features`
  keeps them all with a note.
- `artifacts_dir` is the **workspace root** (`Workspace.root`); the store writes
  `<root>/experiments/<id>/` and `<root>/imgfeat/<id>.csv` under it. `db_path` is `Workspace.db_path`.
- Accepted as built (2026-12-14): `ExperimentRecord.metrics` also holds `n_rows`, `n_groups` and
  `n_features_in`; in `list()`, `n_features` is the final model's feature count and `tags` one
  `", "`-joined string; `ExperimentStore.close()` closes the calling thread's connection;
  `ExperimentStore.extras(exp_id) -> Dict[str, Any]` returns the stored warnings and dropped features.

---

## 3. `semlab.plot`

Importable from `semlab.plot`. All widgets are **[tk]**. No widget imports pandas, `data`, `ml` or
`runtime`; they take numpy arrays, sequences and builtins.

### 3.1 The base

```python
class Chart(tk.Canvas):
    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None
    def set_title(self, text: str) -> None
    def set_axis_labels(self, x: str = "", y: str = "") -> None
    def clear(self) -> None                         # no data; shows the empty message
    def set_empty_message(self, text: str) -> None  # what an empty chart says, e.g. "Pick a feature"
    def show_message(self, text: str, kind: str = "info") -> None    # 'info' | 'error', replaces the content
    def set_busy(self, busy: bool, text: str = "Updating...") -> None
        # keeps the current drawing and lays a small note over it; the old chart stays readable
    def on_select(self, callback: Optional[Callable[[Any], None]]) -> None
    def on_hover(self, callback: Optional[Callable[[Any], None]]) -> None
    def reset_view(self) -> None
    def export_png(self, path: str, scale: int = 2) -> None
    def redraw(self) -> None
```
- A chart redraws itself on `<Configure>`, debounced by 30 ms, and never draws while its width or
  height is under 40 pixels.
- Where zoom makes sense (scatter, line, wafer map, die map, image view): mouse wheel zooms about the
  pointer, dragging with the left button pans, a double click resets. A click without a drag selects.
- Hover shows a tooltip built by the widget (the point's label and values) and calls the hover
  callback with the same payload as select, or `None` when the pointer leaves every mark.
- `export_png` renders the same marks with Pillow (`ImageDraw`) at `scale` times the size; it does not
  screenshot the screen.
- Drawing must hold the budget in `ui.md`: a widget that would create more than 4,000 canvas items
  for its marks draws them into one Pillow image instead and shows that (see `ScatterChart`).
- Every `set_*` call with empty arrays shows the empty message.

**The size of what is drawn (decision D-17; the owner, 2026-12-14: "when the GUI is enlarged, the
text, the dots and the legends of a plot are too small").** Everything a chart draws that is not data
geometry has one size factor: fonts (title, axis labels, tick labels, legend, annotations, tooltips,
cell values), marker radius, line and outline widths, legend swatches, tick lengths, colour-bar width,
rings and arrows, and the margins that hold them.

```python
REFERENCE_SIZE = (480, 320)            # the chart size at which the factor is 1.0
SCALE_STEPS = (0.8, 0.9, 1.0, 1.15, 1.3, 1.5, 1.75, 2.0, 2.5)

def set_plot_scale(factor: float) -> None      # the user's factor, for every chart of the process
def get_plot_scale() -> float
def set_auto_scale(enabled: bool) -> None      # charts grow their marks with their own size; default True
def get_auto_scale() -> bool
def auto_factor(width: int, height: int) -> float

class Chart(tk.Canvas):
    def set_scale(self, factor: Optional[float]) -> None   # this chart only; None: follow the process setting
    def effective_scale(self) -> float                     # what the next redraw uses
```
- `effective_scale = user factor x auto factor x the display's factor`.
  - **Auto**: `auto_factor(w, h) = clamp(sqrt(min(w / 480, h / 320)), 1.0, 1.8)`: a chart at its
    reference size draws as before; at 1,440 by 960 everything is 1.73 times larger. The square root
    keeps a large chart from becoming a poster of a small one: there is more room for data and larger
    marks, both. With auto off the factor is 1.0.
  - **User**: `set_plot_scale`, one of `SCALE_STEPS` or any value in 0.5 to 3.0.
  - **Display**: on a display scaled by the system (150 %, 200 %), pixel sizes such as radius and
    line width follow the same factor Tk gives fonts (`tk scaling` against 96 dpi), so dots do not
    shrink beside the text.
- The factor is rounded to steps of 0.05 and a chart redraws for it only when the rounded value
  changes, so dragging a window edge does not redraw on every pixel. Changing the process setting
  redraws every mapped chart through the debounce; an unmapped chart picks it up when shown.
- Layout follows the factor: margins are measured from the scaled text, tick and label thinning uses
  the scaled widths (larger text means fewer labels, never overlapping ones), the legend wraps or is
  capped ("+38 more") by what fits, and a marker never grows past half the typical distance between
  neighbouring points (the die map of 600 positions keeps its points apart).
- The raster paths scale with it: a rastered point covers `round(effective_scale)` pixels squared or
  more, so 30,000 points do not thin out on a large chart.
- Hit testing (hover, select) uses the scaled radius. `export_png(path, scale=2)` renders at the
  chart's effective scale times `scale`, so the file shows what the screen shows.
- Budgets are unchanged and are measured also at a 1,600 by 1,000 chart with factor 1.8 and with
  user factor 2.0.

Accepted as built (2026-12-14, builder-plot W2g-plot-scale), with one change still to make:

- **Every chart text is the interface family** (`core.ui_family()`: the first installed of Segoe UI,
  Arial, DejaVu Sans, Liberation Sans, Helvetica). Before, a named font passed as a family fell back
  to a serif face; main saw it in the real application. A test reads the actual family of every text
  of every chart kind, at factor 1.0 and at the largest.
- Two exceptions to "line widths grow", both for paint time: the crowded context lines of a line
  chart (more than 2,000 points across the series that are not emphasised) stay one screen pixel wide
  at every factor (Tk paints 50 lines of 600 points in 15 ms at 1 px and in up to 475 ms at 3.5 px);
  the emphasised lines grow. A raster's disc area is capped (`STAMP_BUDGET`).
- Two pixel sizes are not scaled on purpose: the 4 px drag threshold and the heat map's small-cell
  limit.
- A map whose values are all one number, with no `vmin`/`vmax` given, draws no colour bar.
- Measured effective factor: plain process 1.70 at about 1,900 by 900 and 1.20 at 950 by 450;
  DPI-aware process on the owner's 125 % display 2.10 and 1.50.
- The gallery: `--scale` is the user plot factor, `--size WxH` the chart size, `--resolution` (default
  2) the PNG pixel multiplier. Ctrl+=, Ctrl+-, Ctrl+0 and Ctrl+wheel step the user factor; a chart's
  own wheel zoom ignores Ctrl+wheel so that the application can bind it.
- **The cap (built in W3-plot-cap; main had looked at the exports at user 2.0 and 1,440 by 960,
  factor 3.5: the title, labels and colour bar left the data half of the figure):** the user factor
  and the auto factor together are capped, `effective_scale = min(user x auto, max(user, 2.5)) x
  display` (`core.combined_factor`, `COMBINED_MAX = 2.5`). A user who sets 2.5 or 3.0 gets exactly
  that; auto never pushes a chart past 2.5 on its own. Measured at 1,440 by 960 with auto on: user
  1.0 gives 1.75, 1.3 gives 2.25, 2.0 and 2.5 give 2.5, 3.0 gives 3.0. The display's factor stays
  outside the cap on purpose: it is what Tk already applies to every font of the interface, so a
  chart on a 125 % display is larger by the same 1.25 as the text around it.
- The budgets' large case is now a 1,600 by 1,000 chart at **user 3.0** (factor 3.0, the largest the
  settings allow), in place of "user factor 2.0" above.
- **A size that draws instead of "Too small" (W3-plot-fit; seen in the window: the Model tab's DIE
  parity plot at 1280x775 with plots at 150 % read "Too small").** `Chart.drawn_scale() -> float` is
  the factor of the drawing on screen. It is `effective_scale()` unless the plot would be smaller
  than the chart's minimum at it (40 px times the factor); the chart then draws at the largest
  factor, in steps of 0.05 and no lower than the display's factor (100 % unscaled), at which the
  plot fits, and says "Too small" only when it does not fit even there. `Chart.shown_scale() ->
  float` is that drawing as a user plot-size factor (the user's factor when nothing was reduced);
  the window says "shown at 115 %" from it, the chart draws no note of its own. `export_png` finds
  its factor the same way, with Pillow's text widths. Finding it costs 3 to 5 layout passes and no
  extra render (1.7 to 4.3 ms the first time, 0.2 to 0.3 ms after; nothing when the user's size
  fits). Tested on the parity square, the die map with its colour bar, a bar chart with long names
  and a line chart with a legend at 320x260, 480x360 and 640x480, at 100, 150 and 250 %, on
  displays at 100 % and 125 %: 72 cases draw a plot with no text leaving the canvas or overlapping
  (before: 11 of 72 read "Too small").
- `Chart.batch()` is a context manager: setters called inside it render the chart once, when the
  outermost block ends, and only if one of them asked for a redraw (every widget; the window uses
  it where title, labels and data change together). `set_selected` of WaferMap, HeatMap and
  BarChart repaints only the selection frame (no render) unless the selected row must scroll into
  view; the same selection again does nothing (WaferMap). Measured: 8 maps of 50 dies, 0.42 ms
  median for a move of the selection on all eight.
- Die-map hover, a far jump of the tip: 7.4 to 7.6 ms at 900 by 600 and 10.5 to 11.8 ms at 1,600 by
  1,000 with factor 3.0, on a quiet machine (the old tip's area is repainted on its own first).
- A window cloaked inside the screen draws no slower than one outside it: the timing suite run both
  ways, alternating, gave a median ratio of 0.94 over 66 cases (0.70 to 1.17).

### 3.2 Colours and ticks

```python
def categorical(n: int) -> List[str]                 # n distinct "#rrggbb", colour-blind safe for n <= 8
def sequential(values, vmin: Optional[float] = None, vmax: Optional[float] = None) -> List[str]
def diverging(values, center: float = 0.0, vmax: Optional[float] = None) -> List[str]
def sequential_rgb(values, vmin=None, vmax=None) -> np.ndarray     # (n, 3) uint8, for raster drawing
MISSING_COLOR: str                                   # the colour of a NaN
def nice_ticks(lo: float, hi: float, n: int = 6) -> List[float]
def format_tick(value: float, step: float) -> str
```

### 3.3 Widgets

```python
class ScatterChart(Chart):
    def set_data(self, x, y, color: Optional[Sequence[str]] = None,
                 groups: Optional[Sequence[str]] = None, labels: Optional[Sequence[str]] = None,
                 fit: bool = False, identity: bool = False,
                 annotation: Optional[str] = None) -> None
    def set_selected(self, indices: Sequence[int]) -> None
```
`groups` colours the points by label and draws a legend (at most 12 entries, then "+N more"); `color`
gives each point its colour directly and wins over `groups`. `fit=True` draws the least-squares line;
`identity=True` draws `y = x` and uses equal ranges on both axes (the parity plot). Its plot is
square; in a canvas of another shape the plot is centred across with its legend beside it and stays
at the top under the chart title, and both axis titles sit at their own axis, not at the canvas
edge (`Chart.SQUARE_ALIGN = (0.5, 0.0)`; W3-plot-band, accepted as built).

**Text and ticks of every chart (W3-plot-ticks, accepted as built).** A text drawn beside a mark is
whole or absent, never clipped: a bar chart gives way in the order share column, value labels (the
hover keeps both), the category labels stay; a chart's title, its axis titles and its colour bar's title are drawn whole,
else cut after a whole word with "...", else left out: never cut inside a word or a parenthesis,
never in the middle (W3-plot-fit-b: one function, `core.truncate_words`, for all of them; a one-word
axis title that does not fit is left out). Legend entries and category names are cut at their end,
never inside a parenthesis; only a heat map's column names are cut in the middle (their ends tell
them apart). A bar chart counts as drawn when min(n, 3) bars stand in view; below that it draws at a
smaller factor (`drawn_scale`, `shown_scale`) and says "Too small" only when three bars do not fit
at 100 %; an annotation drops its last fields until it fits (fields are separated by
three spaces: a line with single spaces is one field); below about 40 px of plot (32 px of bar
length) the chart says "Too small". An axis whose values are all whole numbers ticks whole numbers
without a decimal: each value once up to 12 distinct values, else steps of 1, 2, 5, 10, 20, 25...,
never a half. `annotation` is a
short text placed in the top-left corner, for example `"R2 = 0.91   n = 48"`. Pairs with a `NaN` are
left out. Select and hover give the point's index into the arrays as passed. Above a threshold of
visible points the marks are rasterised with numpy into one opaque RGB image, and the nearest point is
still found for hover and select on the drawn pixel positions (a numpy scan: 1 to 2 ms at 200,000
points, and it keeps scipy off the Tk thread and out of the import of `semlab.plot`).

Accepted as built (2026-12-14, builder-plot W2b-plot-600): the raster threshold is now **1,000**
visible points and ovals carry no outline above 300 visible; the raster of `ScatterChart` shades
density (darker where points overlap) when colours come from groups or the default, never when a
colour encodes a value (`color=` given), so a value always matches its colour bar; `DieMap` and
category axes thin their labels to a round stride, first and last always shown.

Accepted as built (2026-12-14, builder-plot W2-plot): the raster threshold was 1,500 visible points, not
4,000, because painting canvas ovals costs far more on screen than creating them (the threshold is the
widget's to tune so that the budget of `ui.md` section 9 holds; it never creates more than 4,000
items); `identity=True` also makes the plot area square; a click on empty space calls no select
callback; `ImageView` hover gives the `(x, y)` image pixel; a `LineChart` whose only series are on the
right axis draws them on the left; `DieMap` `row` or `col` values below 0 get no guide.

```python
@dataclass
class LineSeries:
    name: str
    y: Sequence[float]                      # one value per category or per x; NaN breaks the line
    x: Optional[Sequence[float]] = None     # None: positions 0..len(y)-1
    color: Optional[str] = None
    width: float = 1.0
    emphasis: bool = False                  # drawn on top, thicker, with markers
    dashed: bool = False                    # its legend swatch is dashed too (W3-plot-cap)
    axis: str = "left"                      # 'left' | 'right' (a second y axis, used for TEM over SEM)
    keep_in_legend: bool = False            # stays when the legend is cut to "+N more" (W3-plot-cap)

class LineChart(Chart):
    def set_series(self, series: Sequence[LineSeries], categories: Optional[Sequence[str]] = None,
                   band: Optional[Tuple[Sequence[float], Sequence[float]]] = None) -> None
    def set_emphasis(self, names: Sequence[str]) -> None
```
`categories` labels the x positions (structure or position names). `band` is a lower and an upper
sequence drawn as a filled band behind the lines (mean plus and minus one standard deviation). The
band is tied to a series by its x (W3-plot-band, as built): `(lo, hi)` takes the x of the first
emphasised series of the same length, else of the first series of that length, else the positions
0..n-1; `(x, lo, hi)` gives the x itself and is the form to use when series of one chart have
different x. A NaN in the band's x or bounds breaks the band. Series
without emphasis are drawn thin and pale so that hundreds of dies stay readable; the legend lists only
the emphasised ones. Select and hover give `(series name, position index)`.

```python
class BoxChart(Chart):
    def set_data(self, categories: Sequence[str], samples: Sequence[Sequence[float]],
                 colors: Optional[Sequence[str]] = None) -> None
```
Quartiles, whiskers at 1.5 times the interquartile range, the points beyond them, and the count under
each label. More categories than fit are scrolled horizontally by dragging. Select gives the category
index.

```python
class BarChart(Chart):
    def set_data(self, labels: Sequence[str], values: Sequence[float],
                 colors: Optional[Sequence[str]] = None, horizontal: bool = True,
                 secondary: Optional[Sequence[float]] = None, value_format: str = "{:.3g}") -> None
    def set_selected(self, index: Optional[int]) -> None
```
`secondary` is a second value per bar in 0..1 drawn as a thin marker bar (the selection frequency
beside a coefficient). Negative values grow the other way from a zero line. More bars than fit scroll.
Select gives the index.

```python
class HeatMap(Chart):
    def set_data(self, values, row_labels: Sequence[str], col_labels: Sequence[str],
                 diverging_scale: bool = True, vmin: Optional[float] = None,
                 vmax: Optional[float] = None, unit: str = "", value_format: str = "{:.3g}") -> None
    def set_selected(self, cell: Optional[Tuple[int, int]]) -> None

class Histogram(Chart):
    def set_data(self, values, bins: int = 30, marker: Optional[float] = None,
                 marker_label: str = "", unit: str = "") -> None
```
`HeatMap` (decision D-14: folds down, features across) draws a matrix of `values[row][col]` as coloured
cells with a colour bar; `NaN` is white with a thin outline (the fold did not select the feature), so
it never reads as a value. Labels are thinned like the other axes, column labels are drawn slanted
when they would overlap, and rows scroll when there are more than fit (72 folds by 40 features must
read; 600 rows must not freeze: cells are a raster above 4,000; accepted as built in W2g: above
1,500 visible cells, because 4,000 vector cells took 100 to 130 ms at factor 1.35). Select and hover give `(row, col)`
and the hover text is "row label, column label: value". `Histogram` draws the counts of `values` in
`bins` equal bins and one vertical `marker` line with its label (the observed R2 against the shuffled
ones). Budgets as for a chart of 5,000 points.

Accepted as built (2026-12-14, builder-plot W2e-plot-heatmap): a small matrix prints the value in
each cell; a key "none" under the colour bar says what a white cell means; above 120 rows the map is
an overview at 3 px a row and hover names the row; rows scroll by drag and wheel with "1-13 of 24"
shown; a long label is cut in its middle, so the end that tells two names apart stays
(`IMG_To...m_homogeneity`); column labels lie flat, then slant at 45 and at 90 degrees, and are
thinned only when upright labels would still overlap (the UI gives a 40-feature map enough width to
label every column); `Histogram` keeps its marker inside the plot whatever its value, and its select
and hover give the bin index.

```python
class WaferMap(Chart):
    def set_dies(self, xindex, yindex, values, labels: Optional[Sequence[str]] = None,
                 marked: Optional[Sequence[bool]] = None, diverging_scale: bool = False,
                 vmin: Optional[float] = None, vmax: Optional[float] = None, unit: str = "") -> None
    def set_points(self, x, y, values, radius: Optional[float] = None, unit: str = "") -> None
    def set_selected(self, die: Optional[Tuple[int, int]]) -> None
```
`set_dies` draws one square per die on the index grid, coloured by value (`NaN`: `MISSING_COLOR`), with
a colour bar; `marked` puts a small corner mark on dies (the ones that have TEM). Select and hover give
`(xindex, yindex)`. The arrow keys move the selection to the neighbouring die when the widget has
focus. `set_points` draws measured points at their wafer coordinates instead, with the wafer outline
when `radius` is given; it gives the point index.

```python
class DieMap(Chart):
    def set_points(self, x, y, row: Optional[Sequence[int]] = None, col: Optional[Sequence[int]] = None,
                   values: Optional[Sequence[float]] = None, unit: str = "") -> None
    def set_alignment(self, x: Sequence[float], y: Sequence[float], labels: Sequence[str],
                      direction: bool = True) -> None
    def clear_alignment(self) -> None
```
The position diagram: the feature's points inside one die, drawn at `XLOCAL`, `YLOCAL` with equal
scales on both axes. With `row` and `col`, points of one row are joined by a faint horizontal guide
and points of one column by a faint vertical guide, and each guide carries its label (`Row 0`,
`Col 2`) at its end. `values` colours the points. `set_alignment` emphasises the points of the aligned
series (their positions are passed in TEM order), writes the structure name beside each, and with
`direction=True` draws an arrow from the first to the last, so a reversed alignment is visible at a
glance. Select and hover give the point index of `set_points`.

```python
class ImageView(Chart):
    def set_image(self, image) -> None          # a PIL.Image.Image, or None to clear
    def fit(self) -> None
    def actual_size(self) -> None
```
Zoom and pan over an image; only the visible part is resampled at the current zoom, so a large image
stays quick. The title shows the zoom.

---

## 4. `semlab.runtime`

Importable from `semlab.runtime`. No tkinter.

```python
class Cancelled(Exception): ...

class JobContext:
    def cancelled(self) -> bool
    def check(self) -> None                                     # raises Cancelled when cancelled
    def progress(self, fraction: Optional[float], message: str = "") -> None   # None: indeterminate

class JobHandle:
    id: int
    name: str                    # what the status bar shows, e.g. "Loading lotA.csv"
    key: Optional[str]
    state: str                   # 'queued' | 'running' | 'done' | 'error' | 'cancelled'
    fraction: Optional[float]
    message: str
    error: Optional[str]         # the traceback text of an error
    def cancel(self) -> None
    @property
    def active(self) -> bool     # queued or running

class JobManager:
    def __init__(self, io_threads: int = 4, cpu_processes: Optional[int] = None) -> None
    def submit(self, fn: Callable[..., Any], *args, name: str, key: Optional[str] = None,
               on_done: Optional[Callable[[Any], None]] = None,
               on_error: Optional[Callable[[BaseException, str], None]] = None,
               on_progress: Optional[Callable[[Optional[float], str], None]] = None,
               on_cancel: Optional[Callable[[], None]] = None, **kwargs) -> JobHandle
    def submit_process(self, fn: Callable[..., Any], *args, name: str, key: Optional[str] = None,
                       on_done=None, on_error=None, on_cancel=None, **kwargs) -> JobHandle
    def submit_map(self, fn: Callable[[Any], Any], items: Sequence[Any], *, name: str,
                   key: Optional[str] = None,
                   on_item: Optional[Callable[[int, Any], None]] = None,
                   on_done: Optional[Callable[[List[Any]], None]] = None,
                   on_error=None, on_progress=None, on_cancel=None,
                   tolerate_errors: bool = False) -> JobHandle
    def poll(self, budget_ms: float = 8.0) -> int
    def jobs(self) -> List[JobHandle]
    def subscribe(self, listener: Callable[[JobHandle], None]) -> Callable[[], None]
    on_unhandled_error: Optional[Callable[[JobHandle, BaseException, str], None]]
    def warm_up(self) -> None
    def shutdown(self, wait: bool = False) -> None
```
- `submit`: a thread job. The function is called as `fn(ctx, *args, **kwargs)` with a `JobContext`.
- `submit_process`: one call `fn(*args, **kwargs)` in the process pool; no context.
- `submit_map`: `fn(item)` for every item in the process pool. `on_item(index, result)` is called as
  each finishes (in completion order), `on_done(results)` once with the results in item order.
  Progress is finished over total. With `tolerate_errors=True` a failing item gives `None` in the
  results and the job still ends `done`; its error text is appended to `handle.message`. Otherwise the
  first failure ends the job as `error` and no further item is handed out.
- Every callback runs inside `poll`, on the thread that calls it. `poll` returns the number of
  callbacks it ran, stops taking new events once `budget_ms` is spent, and delivers only the newest
  progress of each job per call.
- `key`: see `architecture.md` section 2. A superseded or cancelled job never calls `on_done`,
  `on_error` or `on_progress`; `on_cancel` is called once for a job cancelled through its handle, and
  not for a superseded one.
- `subscribe`: the listener is called from `poll` whenever a job is added, changes state or reports
  progress; it returns a function that unsubscribes. `jobs()` lists the active jobs and those that
  ended in the last 30 seconds, oldest first.
- `warm_up` starts the process pool and has each worker import numpy, pandas and sklearn; it returns
  at once. The process pool is created on first use otherwise.
- `shutdown` cancels everything; with `wait=False` it does not block on workers.
- An exception raised by a callback is caught by `poll`, passed to `on_unhandled_error`, and does not
  stop the loop.

```python
class StallMonitor:
    def __init__(self, schedule: Callable[[int, Callable[[], None]], Any], interval_ms: int = 10) -> None
    def start(self) -> None
    def stop(self) -> None
    def reset(self) -> None
    def report(self) -> Dict[str, float]     # n, max_ms, p50_ms, p95_ms, p99_ms, over_50ms, over_100ms
```
`schedule` is `widget.after`. The monitor reschedules itself every `interval_ms` and records how late
each tick arrived: that lateness is how long the Tk thread was busy. `report` is over the ticks since
`start` or `reset`. The application starts one when run with `--stall-report`, and prints the report on
exit; qa's latency bench uses it.

**Accepted as built (2026-12-14, builder-ui W2-ui-shell).** Additions, public, call shapes above
unchanged:

- `StallMonitor(schedule, interval_ms=10, cancel=None)`: `cancel` is `widget.after_cancel`; with it
  `stop()` drops the pending tick.
- `JobManager.cancel_key(key) -> int` (cancels the jobs of that key, returns how many),
  `active_jobs() -> List[JobHandle]`, `pending_events() -> int`, `closed: bool`.
- `JobHandle.kind` (`'thread' | 'process' | 'map'`), `superseded: bool`, `started_at`, `ended_at`
  (`time.monotonic()` values, `None` until known).
- Thread jobs run on 4 daemon threads; the process pool is owned by a dispatcher thread, so the Tk
  thread never creates or feeds it; workers run at below-normal priority; a map hands out at most two
  items per worker.
- **The application sets `sys.setswitchinterval(0.0005)`** while it runs and restores it on close:
  with the default 5 ms a thread job running Python code made 10 ms Tk timers 100 to 200 ms late; with
  0.5 ms they are 7 to 12 ms late and the job runs about 8 % slower. Worker loops never yield the GIL
  by hand (`time.sleep(0)` made it worse).
- **A test drives the application through one hook** (asked for by qa, W2-fixtures; built by
  builder-ui in wave 3). Nothing else of `semlab.ui` is a contract.
  ```python
  app = semlab.ui.app.App(workspace: Optional[str] = None, test_mode: bool = False)
  app.select_tab(name: str) -> None            # 'registry' | 'features' | 'alignment' | 'model' | 'images' | 'experiments'
  app.set_context(**fields) -> None            # sem_dataset=, wafer=, carearea=, tem_dataset= (ids or names)
  app.wait_idle(timeout_s: float = 30.0) -> bool   # pumps the Tk loop until no job is active and nothing is
                                                   # pending; False on timeout. Never called from a callback.
  app.tab(name: str).test_state() -> Dict[str, Any]       # plain data of what the tab shows now
  app.tab(name: str).test_action(action: str, **kw) -> Any  # a named user action of the tab
  app.close() -> None
  ```
  `test_mode=True` shows no dialog (a file or confirm dialog returns the value given to the action) and
  keeps settings under `SEMLAB_HOME`. Each tab documents its `test_state` keys and its actions in its
  module docstring; they name what a user sees and does ("candidates", "best", "use_alignment",
  "run", "cancel"), not widgets.
- **Tests run in the background (decision D-18; the owner: "the tests keep jumping to the foreground
  and disturb my work").** No window of a test, a probe, a bench or a check is ever visible on the
  screen, and none ever becomes the foreground window or takes keyboard focus.
  - Every test root, `App(test_mode=True)` and every toplevel they open (dialogs, popovers, toasts,
    tooltips, menus) is **cloaked**, has no taskbar button and cannot activate (on Windows:
    `DwmSetWindowAttribute(DWMWA_CLOAK)`, `WS_EX_NOACTIVATE` and `WS_EX_TOOLWINDOW`, all set on the
    withdrawn frame before the first show). It stays mapped and lies inside the screen, because
    Windows paints only the part of a window that is on a screen: a window outside the virtual screen
    (the first build, at -32000) ran its timers but gave black pixels (main's probe, 2026-12-14:
    off screen 0.000 of the pixels drawn, cloaked 0.998). A cloaked window is composed and painted,
    is never seen and takes no click. No `focus_force`, `lift`, `-topmost` or `grab_set` in a test.
    Where cloaking fails (its call returns an error, or no desktop composition), the window goes
    outside the virtual screen as before and screenshots are not taken.
  - `semlab.ui.background` holds it: `make_background(win, size)`, `follow(top, master, size)`,
    `is_background(win)`, `foreground_is(win)`, `capture(win) -> PIL.Image` (the window's own pixels,
    by PrintWindow), `requested()`. It is the one public piece of `semlab.ui` besides the test hook:
    qa's tests and bench use it.
  - Tk makes a new frame window when some window attributes change (`overrideredirect`, a menu bar,
    `-toolwindow`): whatever does that to a background window must apply the treatment again before
    the window is shown; `is_background` reads the real state (styles and `DWMWA_CLOAKED`).
  - `python -m semlab` with `SEMLAB_BACKGROUND=1` in its environment gives its own windows the same
    treatment; whatever starts it for a test sets that variable and asks for `SW_SHOWNOACTIVATE`.
  - A screenshot is taken from the window's own pixels without showing it; when that cannot be done,
    the test says so and takes none.
  - `checks/_watch.py` enforces it: beside every role's check it polls the foreground window and the
    visible top-level windows of the check's process tree; one that is seen (visible, on the screen
    and not cloaked) or takes the foreground fails the check and is named. Every check runs its tests with `SEMLAB_BACKGROUND=1`, the three
    BLAS thread variables at 1 and no console window.
- **Timing tests take an idle baseline first** (`tests/ui/helpers.idle_lateness`, `check_budget`): a
  missed budget fails on a quiet machine and is skipped, naming the load, on a loaded one. A skipped
  run proves nothing; a budget is claimed only from a run with a quiet baseline (idle Tk p95 under
  15 ms). qa's latency bench follows the same rule.
  - Accepted (2026-12-14, builder-ui W3-ui-tabs-a): the baseline also reads the machine's CPU use
    (`cpu_pct`, from GetSystemTimes) and a missed budget is skipped when it is over 30 %, because the
    idle Tk baseline does not see other programs' load on spare cores (measured: idle p95 6 ms at
    47 % CPU, with repaints three times slower than on a quiet machine).
  - The condition that goes with it: the acceptance run (section G of acceptance.md) is made on a
    quiet machine, with no role working, and **a skipped timing test there is a budget not shown**,
    not a pass. A role's own check may skip.
