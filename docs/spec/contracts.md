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
is a feature when `sample` is given and the column is numeric there, or when no sample is given; a
non-numeric column goes to `meta`. Raises `SemCsvError` naming the missing ones when `x`, `y`, `xindex`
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

```python
@dataclass
class LocationGroup:
    key: str            # "G" + first 10 hex of sha1 of "\n".join(sorted(features)); stable across runs
    name: str           # "G1", "G2", ... ordered by the number of features, largest first
    features: List[str] # features measured on exactly the same rows
    n_rows: int         # rows where the group is measured
    positions_per_die: int   # median number of distinct positions of the group in a die
    kind: str           # 'series' when positions_per_die >= 2, else 'single'

def location_groups(df: pd.DataFrame, features: Sequence[str]) -> List[LocationGroup]   # [thread]
```
Two features are in one group when their not-`NaN` masks over the rows of `df` are identical. A feature
with no valid row is in no group. "Different features can have different physical locations" is exactly
this: one group is one set of locations, and it is aligned to TEM as a unit.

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
where the gap to the previous value exceeds the tolerance, and take the mean as the centre. Automatic
tolerance (`None`): 2 % of the axis span, and at least `1e-9`; with a zero span there is one cluster.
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

@dataclass
class AlignmentResult:
    feature: str
    candidates: List[Candidate]        # best first; empty when no candidate reaches min_pairs
    best: Optional[Candidate]
    by_die: pd.DataFrame               # LOTID, WAFERID, XINDEX, YINDEX, axis, index, reverse, offset,
                                       # r2, n_pairs, agrees (the die's own best equals `best`)
    grid: PositionGrid
    n_dies_with_tem: int
    messages: List[str]                # what the user should know (too few pairs, ties, disagreement)

def search_alignment(points: pd.DataFrame, tem: pd.DataFrame, grid: PositionGrid, feature: str = "",
                     min_pairs: int = 3, allow_partial: bool = False,
                     die: Optional[Tuple[str, str, int, int]] = None,
                     slope_sign: int = 0) -> AlignmentResult                             # [thread] [process]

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

**One value per die.** When `n == 1`, or the grid has a single occupied cell, there is nothing to search:
the single candidate is `AlignmentSpec(kind="die")`, each die's TEM value (mean over its structures)
pairs with the die's mean feature value, and `r2 = r2_raw` is the squared correlation over dies.

`alignment_pairs` returns the pairs of one candidate: `LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD,
ROW, COL, XLOCAL, YLOCAL, TEM, SEM`, one row per pair, ordered by die and `ORD`. The UI draws the paired
scatter from `TEM`/`SEM`, and labels the position diagram from `ROW`/`COL`/`STRUCTURE`.

Raises `AlignmentError` when a required column is missing. No die in common gives an empty result with
a message, not an exception.

### 1.6 The modelling table

```python
@dataclass
class ModelTable:
    df: pd.DataFrame        # LOTID, WAFERID, XINDEX, YINDEX, STRUCTURE, ORD, SITE, TEM, then the features
    features: List[str]
    target: str             # "TEM"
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
        # (defaults by group key, overrides by wafer) : the two arguments of build_model_table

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
- TEM csv files are only classified by the scan. A TEM dataset is made by the user through the mapping
  dialog (`create_tem_dataset` with `origin="file"`) or by hand (`origin="manual"`).
- `create_tem_dataset` and `replace_tem_values` take the long form, create missing `wafer` rows, and
  raise `WorkspaceError` on a duplicate name.
- Every method raises `WorkspaceError` for an id that does not exist.
- Writes use one transaction each. Methods may be called from any thread; never from the Tk thread.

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

Selection runs inside each training fold, so the held-out group never influences it. The share of folds
that selected a feature (`ValidationResult.selection.frequency`) is the stability the UI shows.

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
- Unknown id: `MlError`. A deleted experiment's folder is removed.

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
`identity=True` draws `y = x` and uses equal ranges on both axes (the parity plot). `annotation` is a
short text placed in the top-left corner, for example `"R2 = 0.91   n = 48"`. Pairs with a `NaN` are
left out. Select and hover give the point's index into the arrays as passed. Above 4,000 points the
marks are rasterised with numpy into one image, and the nearest point is still found for hover and
select (`scipy.spatial.cKDTree` on the pixel positions).

```python
@dataclass
class LineSeries:
    name: str
    y: Sequence[float]                      # one value per category or per x; NaN breaks the line
    x: Optional[Sequence[float]] = None     # None: positions 0..len(y)-1
    color: Optional[str] = None
    width: float = 1.0
    emphasis: bool = False                  # drawn on top, thicker, with markers
    dashed: bool = False
    axis: str = "left"                      # 'left' | 'right' (a second y axis, used for TEM over SEM)

class LineChart(Chart):
    def set_series(self, series: Sequence[LineSeries], categories: Optional[Sequence[str]] = None,
                   band: Optional[Tuple[Sequence[float], Sequence[float]]] = None) -> None
    def set_emphasis(self, names: Sequence[str]) -> None
```
`categories` labels the x positions (structure or position names). `band` is a lower and an upper
sequence drawn as a filled band behind the lines (mean plus and minus one standard deviation). Series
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
