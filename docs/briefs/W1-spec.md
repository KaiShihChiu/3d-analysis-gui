# designer W1-spec: Write the version 1 specification the four builders and qa work from

Read `docs/requirements.md` first: it holds the owner's request, the owner's answers, the hard limits,
and the main session's reading with its marked assumptions. This brief does not repeat it.

## Why this run matters

Four builders start in parallel as soon as you hand back, each in its own folder, and they cannot see
each other's work. `builder-ui` codes against the other three packages before they exist. So the value of
your run is exactness: a signature in `contracts.md` is what gets written on both sides, and a vague one
costs a round of rework. Prefer a small API that is completely pinned down to a broad one that is
sketched. Where the request is ambiguous, choose, say what you chose and why in one line, and make the
choice a setting or a mapping the user can change (see the assumptions in the requirements).

## Fixed by the main session (design inside these, do not reopen them)

- Package `semlab`, started with `python -m semlab` (the entry calls `semlab.ui.app.main(argv)`).
- Layers and who builds them:
  - `semlab/data/` (builder-data): registry with sqlite, SEM csv loader, TEM loader and the model behind
    manual TEM entry, image file registry, SEM to TEM alignment. No tkinter.
  - `semlab/ml/` (builder-ml): RidgeCV under LOFO (by SITE), LODO (by die), LOWO (by wafer), automatic
    feature selection, unsupervised image features, the experiment record. No tkinter.
  - `semlab/plot/` (builder-plot): chart widgets drawn on `tkinter.Canvas` only (there is no matplotlib).
  - `semlab/runtime/` and `semlab/ui/` (builder-ui): the background job system and the application.
- Dependency rule: `ui` imports `data`, `ml`, `plot` and `runtime`. `data`, `ml`, `plot` and `runtime` do
  not import each other and never import `ui`. `ml` takes pandas DataFrames, numpy arrays and plain
  column-name lists, not objects of `data`; `plot` takes numpy arrays, sequences and plain parameters.
  This is what lets three builders work without waiting for each other, so keep every type that crosses
  a package border a DataFrame, an array, a builtin, or a dataclass defined by the package that returns it.
- Threading: the Tk thread only draws and dispatches. File reads, sqlite, pandas, numpy and sklearn work
  run as jobs: worker threads for I/O and for numpy work that releases the GIL, a process pool for
  CPU-bound work that does not (so everything a process-pool job receives and returns must pickle, and
  the job functions must be importable top-level functions: Windows starts workers with spawn). Jobs
  report progress and results through a queue the Tk thread drains with `after()`; they can be
  cancelled; a result that arrives for a view that has since asked for something newer is dropped.
- sqlite: one database file per workspace, opened with WAL so a reader never blocks behind a writer;
  one connection per thread. Large tables (loaded csv contents, image features) are cached as files
  beside the database (for example `.npy` or pickled DataFrames keyed by file path, size and mtime),
  not as sqlite rows.
- Tests are `unittest` and run with `.venv/Scripts/python.exe -m unittest discover -s tests/<area> -t .`,
  so every test folder is a package (`__init__.py`).

## Items

1. `docs/spec/architecture.md`: the packages and the dependency rule above made concrete (module list per
   package with one line each), the job model (job kinds, which run in threads and which in processes,
   priorities, cancellation, progress, how a stale result is recognised and dropped, error reporting),
   the data flow from a registered path to a plotted chart and to a stored experiment, the sqlite schema
   as `CREATE TABLE` statements, and the cache layout on disk.
2. `docs/spec/contracts.md`: the complete public API of `semlab.data`, `semlab.ml`, `semlab.plot` and
   `semlab.runtime`, one section per package, as Python signatures with types, dataclass definitions
   with every field, the exceptions each call raises, what is returned for empty input, and which calls
   are safe to run in a worker thread or a worker process. Include the alignment search exactly as the
   requirements describe it (group a feature's positions in a die into rows and columns with a
   tolerance; try every row and column, TEM forward and reversed, every offset when the lengths differ;
   score by R2 with the pair count; pooled scoring over dies and features; the one-value-per-die case;
   what is returned so the UI can draw the position diagram, the ranked candidates and the paired
   scatter; how ties, too few pairs and a die that disagrees with the pooled result are reported), how
   `-999` rows from different locations are merged into one feature vector per die or per structure
   position, how `CAREAREA` is handled, the exact validation procedure (scaling inside each fold, the
   RidgeCV alpha grid, the metrics, what a fold with one sample does) and the feature selection
   procedure (it must not leak the held-out group: selection happens inside the training folds).
3. `docs/spec/data-formats.md`: the SEM csv, every TEM csv variant the importer accepts with a small
   literal example of each, the image naming rules, and a specification of the synthetic fixtures qa
   will generate (how many lots, wafers, dies, sites, features, which features share a location, what
   known relation links TEM to the features so that a correct pipeline recovers it, plus the awkward
   cases: missing dies, a wafer with no TEM, mixed-case column names, a csv with 200,000 rows).
4. `docs/spec/ui.md`: the window layout and every tab (Registry, Features, Alignment, Model, Images,
   Experiments, or a better set if you can justify it): for each one its purpose, a text wireframe, each
   control and what it does, the empty, loading, error and cancelled states, keyboard shortcuts, what
   stays remembered between sessions, and its latency budget (for example: tab switch under 50 ms,
   a chart redraw of 5,000 points under 100 ms, no Tk-thread stall over 50 ms while any job runs).
   Say how a long list stays fast (a virtualised table), how a chart with many points stays fast, and
   how the status bar shows running jobs wherever the user is. The text is English.
5. `docs/spec/acceptance.md`: a numbered checklist of what version 1 must do, each line something qa can
   verify by a test or a measurement, with the measurement method for the latency lines.

## Done when

- `checks/designer.py` passes (the five files exist).
- A builder reading only `docs/requirements.md` and your files could write its package without asking
  what a function is called, what it takes, or what it returns.
- Your handoff lists every assumption you added and every question that only real data can settle.
