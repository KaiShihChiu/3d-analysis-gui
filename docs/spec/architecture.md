# Architecture

Read `docs/requirements.md` first. This file says how the product is cut into packages, how work gets
off the Tk thread, what is stored where, and how data flows. The exact signatures are in
`contracts.md`; this file explains them.

## 1. Packages

```
semlab/
  __init__.py, __main__.py      main session; `python -m semlab` calls semlab.ui.app.main(argv)
  data/      builder-data       registry, loaders, alignment            no tkinter
  ml/        builder-ml         validation, selection, image features   no tkinter
  plot/      builder-plot       charts on tkinter.Canvas
  runtime/   builder-ui         background jobs, stall monitor          no tkinter
  ui/        builder-ui         the application
tests/<area>/                   unittest packages, one per builder; tests/e2e/ is qa's
tools/                          qa: synthetic fixtures, latency bench
checks/                         main session: the role checks
```

**Dependency rule.** `ui` imports `data`, `ml`, `plot`, `runtime`. `data`, `ml`, `plot`, `runtime` import
neither each other nor `ui`. What crosses a package border is a pandas DataFrame, a numpy array, a
builtin, or a dataclass defined by the package that returns it. The check of each role fails on an
import that breaks this for tkinter (`data`, `ml`, `runtime`), and review catches the rest.

**Shared column names.** `data` and `ml` do not import each other, so they agree by convention on the
canonical column names below. Both hardcode them; neither invents others.

| name | meaning |
|---|---|
| `LOTID`, `WAFERID` | strings; a wafer is the pair |
| `XINDEX`, `YINDEX` | int64; a die is (`LOTID`, `WAFERID`, `XINDEX`, `YINDEX`) |
| `SITE` | int64, `-1` when the csv has none; a site (field of view) is (`LOTID`, `WAFERID`, `SITE`) |
| `CAREAREA` | string, `""` when the csv has none |
| `RELATIVEID` | kept as read, optional |
| `WAFERXREL`, `WAFERYREL`, `WAFERRADIUS` | float64 as read |
| `XLOCAL`, `YLOCAL` | float64, position inside the die (derived) |
| `ROW`, `COL` | int64, index into the position grid (derived) |
| `STRUCTURE`, `ORD` | TEM structure name and its 0-based place in the dataset's structure order |
| `TEM` | float64, the reference value and the model's target |

### Modules

`semlab/data/`
- `errors.py`: `DataError` and its subclasses, `Cancelled`.
- `schema.py`: the canonical names, `ColumnRoles`, `detect_roles`.
- `semcsv.py`: `sniff_csv`, `load_sem_csv`, `SemTable`.
- `features.py`: `expand_careareas`, `location_groups`, `add_local_coords`, `position_grid`,
  `feature_points`, `die_aggregate`, `series_table`.
- `tem.py`: `sniff_tem_csv`, `load_tem_csv`, `TemMapping`, grid and long conversions, `parse_die_label`.
- `align.py`: `search_alignment`, `alignment_pairs`, `AlignmentSpec`, `Candidate`, `AlignmentResult`.
- `dataset.py`: `build_model_table`, `join_site_features`, `ModelTable`.
- `images.py`: `parse_image_name`, `guess_wafer_from_path`, `load_image_array`, `to_display_image`,
  `make_thumbnail`.
- `cache.py`: the table cache (see 4).
- `store.py`: `Workspace`, the sqlite registry.

`semlab/ml/`
- `errors.py`: `MlError`, `Cancelled`.
- `validate.py`: `group_labels`, `prepare_xy`, `make_fold_batches`, `run_fold_batch`, `fit_final_model`,
  `combine`, `run_validation`, `predict`, the dataclasses.
- `select.py`: `select_features`.
- `imgfeat.py`: `image_stats`, `image_vector`, `fit_pca`, `extract_image_features`, `site_feature_table`.
- `experiments.py`: `ExperimentStore`, `ExperimentRecord`.

`semlab/plot/`
- `core.py`: `Chart` (the base canvas: margins, axes, ticks, zoom and pan, hover, messages, export).
- `palette.py`, `ticks.py`: colours and tick placement, pure functions.
- `scatter.py`, `line.py`, `box.py`, `bar.py`, `wafermap.py`, `diemap.py`, `imageview.py`: one widget each.

`semlab/runtime/`
- `jobs.py`: `JobManager`, `JobHandle`, `JobContext`, `Cancelled`.
- `stall.py`: `StallMonitor`.

`semlab/ui/`
- `app.py`: `main(argv)`, `App`. `state.py`: the shared selection and an event bus. `theme.py`.
  `settings.py`. `widgets/` (virtual table, job popover, context bar, dialogs, toasts).
  `tabs/` (`registry.py`, `features.py`, `alignment.py`, `model.py`, `images.py`, `experiments.py`).
  How these are cut further is builder-ui's choice; `ui.md` fixes what the user sees.

## 2. The job model

The Tk thread draws and dispatches. Everything else is a job of `semlab.runtime.jobs.JobManager`.

| kind | runs in | use it for | cancel |
|---|---|---|---|
| thread job (`submit`) | a pool of 4 worker threads | file reads, sqlite, pandas and numpy work that is vectorised (it releases the GIL or finishes in milliseconds) | cooperative: the function gets a `JobContext` and checks it |
| process job (`submit_process`) | a process pool, `min(4, cpu_count - 1)` workers, at least 1 | one CPU-bound call that holds the GIL | before it starts; after that its result is dropped |
| process map (`submit_map`) | the same process pool | many independent CPU-bound tasks: validation fold batches, per-image features, thumbnails | between tasks: no new task is handed out, results in flight are dropped |

Rules that follow from the GIL and from Windows:

- A pure-Python loop over many rows in a worker thread stalls the Tk thread through the GIL. Thread jobs
  hold vectorised work and I/O only. A loop that cannot be vectorised goes to the process pool.
- Windows starts workers with spawn. A process function is a module-level function of `semlab.data` or
  `semlab.ml`, its arguments and result pickle, and it never touches tkinter or a sqlite connection.
- The process pool is started lazily and warmed once after the window is shown (`JobManager.warm_up`):
  each worker imports numpy, pandas and sklearn, so the first model run does not pay for it.
- The application itself imports pandas, scipy and sklearn lazily: `semlab/ui/app.py` shows the window
  first and imports them in a thread job. No module of `ui` imports them at module level on the path
  that builds the window.

**Results come back through a queue.** A worker never touches a widget. It puts an event (progress,
done, error, cancelled) on a `queue.Queue`. The Tk thread calls `JobManager.poll(budget_ms=8)` from an
`after(15, ...)` loop; `poll` runs callbacks until the queue is empty or the budget is spent, and the
rest waits for the next tick. Progress events of one job are coalesced: `poll` delivers only the newest.

**Stale results are dropped by key.** A job may carry a `key` (for example `"features.chart"`). Submitting
a job with a key that a queued or running job already holds supersedes the older one: it is cancelled,
and none of its callbacks is ever called. A view therefore asks freely (every keystroke, debounced) and
only ever sees the answer to its latest question. A callback is also not called after `cancel()`.

**Errors.** An exception in a job reaches `on_error(exc, traceback_text)` on the Tk thread. With no
`on_error`, the manager's `on_unhandled_error` hook gets it; the application shows a toast and keeps the
text in the job popover. Nothing is swallowed. A job whose token is cancelled when its function returns
or raises ends as cancelled, whatever it returned or raised.

**Cancellation inside `data` and `ml`.** Long functions take `cancel: Optional[Callable[[], bool]]` and
`progress: Optional[Callable[[float, str], None]]` as plain callables (so they need no import of
`runtime`). They call `cancel()` between units of work and raise their package's `Cancelled` when it is
true. The UI passes `ctx.cancelled` and `ctx.progress`.

## 3. sqlite

One workspace is a folder holding `semlab.sqlite`, `cache/` and `experiments/`. The database is opened
with `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA foreign_keys=ON` and a busy timeout
of 5000 ms. A connection belongs to the thread that made it: `Workspace` and `ExperimentStore` keep one
connection per thread in a `threading.local`. Both open the same file; each creates only its own tables.
The Tk thread never calls a method of either; it submits a thread job.

Tables of `semlab.data.store` (schema version in `meta`):

```sql
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source (
  id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, recursive INTEGER NOT NULL DEFAULT 1,
  added_at TEXT NOT NULL, last_scan_at TEXT);
CREATE TABLE IF NOT EXISTS file (
  id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id) ON DELETE CASCADE,
  path TEXT NOT NULL UNIQUE, folder TEXT NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('sem_csv','tem_csv','image','other_csv')),
  size INTEGER NOT NULL, mtime REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','missing','error')), error TEXT);
CREATE INDEX IF NOT EXISTS file_kind ON file(kind);
CREATE TABLE IF NOT EXISTS wafer (
  id INTEGER PRIMARY KEY, lot TEXT NOT NULL, wafer TEXT NOT NULL, UNIQUE (lot, wafer));
CREATE TABLE IF NOT EXISTS sem_dataset (
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES file(id) ON DELETE CASCADE,
  name TEXT NOT NULL, roles_json TEXT, features_json TEXT, careareas_json TEXT,
  n_rows INTEGER, n_wafers INTEGER, n_dies INTEGER, n_sites INTEGER, summarised_at TEXT);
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
CREATE TABLE IF NOT EXISTS alignment (
  tem_dataset_id INTEGER NOT NULL REFERENCES tem_dataset(id) ON DELETE CASCADE,
  sem_dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE,
  group_key TEXT NOT NULL, wafer_key TEXT NOT NULL DEFAULT '',
  spec_json TEXT NOT NULL, score_json TEXT, source TEXT NOT NULL CHECK (source IN ('auto','user')),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (tem_dataset_id, sem_dataset_id, group_key, wafer_key));
CREATE TABLE IF NOT EXISTS project_alignment (
  group_key TEXT PRIMARY KEY, spec_json TEXT NOT NULL, features_json TEXT NOT NULL, score_json TEXT,
  source TEXT NOT NULL CHECK (source IN ('auto','user')), updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS image (
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES file(id) ON DELETE CASCADE,
  channel TEXT NOT NULL CHECK (channel IN ('internal','topo1','topo2','topo3','topo4')),
  site INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS image_folder (
  folder TEXT PRIMARY KEY, wafer_id INTEGER REFERENCES wafer(id),
  wafer_source TEXT NOT NULL DEFAULT 'none' CHECK (wafer_source IN ('none','path','user')));
```

- `structures_json` is the ordered list of structure names of a TEM dataset; `ORD` is the index in it.
- **One workspace is one project.** `project_alignment` holds the alignment of each location group for
  the whole project: the owner's TEM cuts the same row or column throughout a project, so every csv
  and TEM dataset uses it. `alignment` holds the exceptions: one csv and TEM dataset, or one wafer.
  The most specific wins: wafer, then pair, then project.
- `alignment.wafer_key` is `''` for the default of all wafers, or `"<LOTID>|<WAFERID>"` for one wafer's
  override. A lookup takes the wafer's row when there is one, else the default.
- An image's wafer comes from its folder (`image_folder`), because the file name carries none.

Tables of `semlab.ml.experiments`:

```sql
CREATE TABLE IF NOT EXISTS experiment (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  scheme TEXT NOT NULL, config_json TEXT NOT NULL, data_json TEXT NOT NULL,
  metrics_json TEXT NOT NULL, features_json TEXT NOT NULL, model_json TEXT NOT NULL,
  versions_json TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
  duration_s REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS image_feature_set (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL,
  config_json TEXT NOT NULL, n_images INTEGER NOT NULL, columns_json TEXT NOT NULL,
  info_json TEXT NOT NULL);
```

## 4. Files beside the database

```
<workspace>/
  semlab.sqlite (+ -wal, -shm)
  settings.json                         UI state of this workspace (ui)
  cache/tables/<sha1>.pkl               a loaded SemTable (data.cache)
  cache/thumbs/<sha1>.png               image thumbnails (data.images)
  experiments/<id>/predictions.csv      out-of-fold predictions of an experiment (ml.experiments)
  experiments/<id>/folds.csv            the fold table
  imgfeat/<id>.csv                      one image feature set (ml.experiments)
```

- The table cache key is the sha1 of `abspath|size|mtime_ns|loader version|roles json`. A hit is read
  with `pickle` (protocol 4); a miss parses the csv and writes the pickle through a temporary file and
  `os.replace`, so a reader never sees half a file. The pickle is only ever one this program wrote.
- The thumbnail key is the sha1 of `abspath|size|mtime_ns|thumb size`.
- The last opened workspace and the window geometry are in `~/.semlab/app.json`. With no workspace
  chosen the application opens `~/.semlab/default`.

## 5. Data flow

**Register.** Add a folder: a `source` row, then a thread job `Workspace.scan_source` walks it (nested
folders too), classifies every `.csv`, `.tif`, `.tiff` by name and, for a csv, by its header line only,
and upserts `file` rows in batches of 500, reporting progress. A SEM csv gets a `sem_dataset` row with
its detected roles; its summary (rows, wafers, dies, sites) is filled by a second thread job per file
that loads it through the cache. Images get `image` and `image_folder` rows. The Registry tab shows rows
as they arrive.

**Explore.** Context (SEM dataset, wafer, care area) changes: a thread job `Workspace.load_sem` returns
the cached `SemTable`; the UI keeps the last few tables in memory (an LRU of 3). A chart request is a
thread job keyed by the view: it filters and aggregates with pandas and returns arrays, and the chart
widget draws them on the Tk thread.

**Align.** Die, feature, tolerance or scope changes: a thread job runs `expand_careareas`,
`add_local_coords`, `position_grid`, `search_alignment` and returns an `AlignmentResult`. The tab draws
the position diagram, the candidate table and the paired scatter. "Use this alignment" stores an
`alignment` row in a thread job.

**Model.** Run: a thread job builds the `ModelTable` (`build_model_table`, plus `join_site_features` when
image features are included) and `prepare_xy`; then `make_fold_batches` and a process map of
`run_fold_batch`, plus one process job `fit_final_model`; then `combine` in a thread job and
`ExperimentStore.save`. Progress is batches done over batches. Cancel stops handing out batches.

**Images.** Thumbnails: a process map of `make_thumbnail` over the visible range first, then the rest.
Features: a process map of `image_stats` and `image_vector`, then `fit_pca` in a thread job, then the
feature set is saved.
