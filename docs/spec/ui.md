# The application: what the user sees and how fast

All text is English. Names of controls below are the labels to use. `contracts.md` holds the calls
behind them; `architecture.md` section 2 the job rules every line here relies on.

## 1. Principles

1. **The window never waits.** Every control answers within a frame: it changes its own look (pressed,
   busy, disabled) at once and hands the work to a job. Nothing that reads a file, the database, or
   runs pandas, numpy or sklearn is called from a Tk callback.
2. **Old content stays until new content is ready.** A chart being recomputed keeps its drawing under
   a small "Updating..." note (`Chart.set_busy`). A table keeps its rows. Nothing blanks and flashes.
3. **Only the latest question is answered.** Each view submits with its own job key, so a fast series
   of changes costs one result, not ten.
4. **A tab that is not shown does no drawing.** It marks itself stale when the context changes and
   refreshes when it is shown. Its running jobs keep running and their results are kept for it.
   Switching tabs never cancels, restarts or slows a job.
5. **One context for all tabs.** The SEM dataset, wafer, care area and TEM dataset are picked once in
   the context bar; the die and the feature picked in one tab are the die and feature in the others.
6. **Every state has a face.** Empty (what to do next, with the button that does it), loading (what is
   loading, how far, a way to cancel), error (what went wrong in words, the detail on request), and
   cancelled (said once, quietly).
7. **Keyboard first where it is cheap.** Every tab has its shortcuts, filters take focus with Ctrl+F,
   lists move with the arrows.

## 2. The window

```
+----------------------------------------------------------------------------------------------+
| SEM/TEM Lab - <workspace name>                                                    [_][o][x]  |
+----------------------------------------------------------------------------------------------+
| SEM dataset [ LOT01        v]  Wafer [ LOT01 / W03 v]  Care area [ LE500 v]  TEM [ tem_fwd v] |  context bar
+----------------------------------------------------------------------------------------------+
| Registry | Features | Alignment | Model | Images | Experiments |                              |  tabs
+----------------------------------------------------------------------------------------------+
|                                                                                              |
|                                      the tab                                                 |
|                                                                                              |
+----------------------------------------------------------------------------------------------+
| Loaded LOT01.csv: 42,318 rows, 6 wafers                        [ 2 jobs  ======--  v ]       |  status bar
+----------------------------------------------------------------------------------------------+
```

- **Menu**: File (Open workspace..., New workspace..., Add folder... Ctrl+O, Add files..., Exit),
  View (the six tabs, Ctrl+1..6; Jobs, Ctrl+J), Help (Shortcuts F1, About).
- **Context bar**: four comboboxes. Wafer lists the wafers of the SEM dataset plus "All wafers". Care
  area lists the dataset's care areas plus "All (pivot)" when there is more than one. TEM lists the TEM
  datasets plus "(none)". A change publishes one context event; the visible tab refreshes, the others
  go stale. With no SEM dataset registered the bar shows "No data yet - add a folder in Registry".
- **Status bar**: left, the last message (what finished, what failed); it fades to a neutral colour
  after 6 seconds. Right, the job indicator: a count, a combined progress bar, and a button that opens
  the **job popover**: one line per job with its name, progress bar, message and a cancel button;
  finished and failed jobs stay listed for 30 seconds, a failed one with "Details" (the traceback in a
  copyable text box).
- **Toasts**: a small note at the bottom right for things that finished elsewhere ("Experiment #12
  saved", with a "Show" link), gone after 5 seconds, never taking focus.
- **Theme**: ttk `clam` restyled: one sans font (Segoe UI on Windows, the Tk default elsewhere) at 10
  points, 8 pixel spacing unit, a light neutral background, one accent colour for the primary button
  and selection. Scaling follows the system DPI (`tk scaling`). Minimum window 1100 by 700.
- **Startup**: the window is on screen before pandas, scipy or sklearn are imported. The tabs are built
  lazily, the first one at once and each other one when first shown (or when the window has been idle
  for a moment, one per idle slot, so the first visit is instant too).

### Shared widgets (built once, in `semlab/ui/widgets/`)

- **VirtualTable**: a table that draws only the rows on screen (a canvas, or a Treeview fed a window of
  rows), over a row source of any length. Sorting by a header click, a filter box, column resize,
  single and multiple selection, keyboard movement, copy as tab-separated text (Ctrl+C). A million rows
  scroll as smoothly as a hundred. Sorting and filtering a large source run as a thread job.
- **SearchList**: a filter box over a list with optional checkboxes; typing filters as you type
  (debounced 120 ms); used for features.
- **Segmented**: a row of mutually exclusive buttons, for view modes.
- **Collapsible panel** and a **Splitter** whose position is remembered.

## 3. Registry

Purpose: say where the data is, see what was found, fix what was guessed.

```
+-- Sources ------------------+-- Files  [ filter...        ] [All|SEM csv|TEM csv|Images|Other] --+
| D:\data\lotA          1,204 | Kind     Name                Folder          Rows  Wafers  Status  |
| \\share\tem             12  | SEM csv  LOT01.csv           sem             42k   6       ok      |
|                             | TEM csv  tem_forward.csv     tem             -     -       ok      |
| [Add folder] [Add files]    | Image    Internal_Site_12_   images/LOT01/W03              ok      |
| [Rescan F5]  [Remove]       | ...                                                                |
+-----------------------------+--------------------------------------------------------------------+
| Details of the selected file                                                                     |
|  SEM csv:  columns and their roles (editable) | summary | first 100 rows                          |
|  TEM csv:  [Create TEM dataset...]  mapping guess | preview                                        |
|  Images:   folder -> Lot [ v] Wafer [ v]  (guessed from path / set by you) | counts per channel   |
+--------------------------------------------------------------------------------------------------+
| TEM datasets:  tem_fwd (file, 72 values, 12 dies)  [New from file...] [New by hand...] [Edit...]   |
+--------------------------------------------------------------------------------------------------+
```

- **Add folder** opens a folder chooser, adds the source and starts a scan job at once. Rows appear in
  the table while the scan runs; the source line shows a running count. The scan is recursive. The same
  folder added twice is one source. Several sources scan at the same time.
- **Rescan** (F5) rescans the selected source, or all with nothing selected. Files that vanished are
  shown as `missing` in a muted colour, not removed.
- **Details, SEM csv**: a two-column list "column -> role" (X position, Y position, Die X, Die Y, Lot,
  Wafer, Site, Radius, Relative id, Care area, Feature, Metadata, Ignore) with the detected role
  selected; changing one and pressing **Apply roles** stores it and reloads the dataset. The summary
  (rows, wafers, dies, sites, features, care areas, location groups with their feature counts) fills in
  when the background summary job finishes.
- **Create TEM dataset from file**: a dialog with the file preview on top and the mapping below: Layout
  (Wide / Long), Die column or Die X and Die Y columns, Lot column or a fixed lot, Wafer column or a
  fixed wafer, the structure columns in order (checkboxes, reorder with Alt+Up/Down). Everything is
  filled from the guess. Under it a live count: "72 values, 12 dies, 6 structures" or, in red, what is
  wrong. **Create** is enabled only when the mapping loads.
- **New by hand / Edit**: the TEM editor, a grid with one row per die and one column per structure.
  Cells are edited in place; Tab and Enter move; a block copied from a spreadsheet pastes at the
  current cell (Ctrl+V), and a selection copies (Ctrl+C). Add die (X, Y), Add structure, Rename,
  Delete. Dies can be seeded from the current wafer's die list. Save writes the dataset in a thread
  job; closing with unsaved edits asks.
- Empty state: "No data registered yet. Add a folder that holds SEM feature csv files, TEM csv files
  or SEM images." with the **Add folder** button.
- Remembered: the sources (in the database), the filter, the sort, the splitter positions.

## 4. Features

Purpose: look at SEM features across structures, per die and per wafer.

```
+-- Features [ filter...    ] --+-- [Wafer map | Across structures | Distribution | Scatter] ------+
| [x] GLR_FSW_L0        G1      |                                                                  |
| [ ] GLR_BSW_L0        G1      |                          the chart                               |
| [ ] EDGE_RGH_L1       G2      |                                                                  |
| ...                           |                                                                  |
| Group by location [x]         +-- options of the view -------------------------------------------+
+-------------------------------+ Statistic [Mean v]   Series [Row 0 v]   Colour by [Wafer v]  ...  |
| Die (3, -1)   12 points       +------------------------------------------------------------------+
|  small position diagram       | Selection: die (3,-1)  GLR_FSW_L0 = 41.27 at P2 ...               |
+-------------------------------+------------------------------------------------------------------+
```

- The feature list shows every feature of the dataset with its location group. One feature is
  *current* (click); several can be *checked* for the views that take more than one.
- **Wafer map**: one square per die of the current wafer, coloured by the statistic (Mean, Median, Std,
  Min, Max, Count) of the current feature over the die's valid points. Dies with TEM carry a corner
  mark. Click a die to make it the current die everywhere; the arrow keys move it. With "All wafers" in
  the context, a row of small maps, one per wafer, sharing one colour scale.
- **Across structures**: the feature's values along a series of positions (Series: any row or column
  of the feature's position grid, default the longest). One thin line per die, the current die
  emphasised, the wafer mean as a bold line with a one-standard-deviation band. Options: Scope (Current
  die / Current wafer / All wafers), "Show TEM" (when a TEM dataset is aligned for this group: TEM on a
  right-hand axis), "One line per wafer" (the means only). Several checked features of the same group
  draw as small multiples sharing the x axis, at most 6.
- **Distribution**: box plots of the current feature by Wafer, Die, Position or Care area.
- **Scatter**: checked feature against checked feature (or against TEM when aligned), coloured by
  Wafer, Die or Position; the fit line and R2 on request. Above 4,000 points it is drawn as a raster.
- The small **position diagram** at the lower left always shows the current feature's points in the
  current die.
- Every view: hover for the values; a click selects and is reflected in the other views; "Export PNG"
  and "Copy data" (the plotted values as tab-separated text) in the view's menu button.
- Empty states: no dataset ("Pick a SEM dataset above"); no feature ("Pick a feature on the left").
  Loading: the chart keeps its drawing under "Updating...". Error: the message in the chart area.
- Remembered: the view, its options, the checked features, per SEM dataset.
- Shortcuts: Ctrl+F the filter; Up/Down the current feature; 1..4 the view; arrows on the map.

## 5. Alignment

Purpose: find how the TEM structures map onto the SEM positions, see why, and fix it by hand when the
search is wrong. The tab follows the owner's order: csv, die, feature, rows and columns, alignment.

```
+-- 1 Die -----------------+-- 3 Positions in die (3,-1) ------------+-- 4 Candidates --------------+
|  small wafer map         |                                         | Series  Dir   Off  Pairs  R2  |
|  (dies with TEM marked)  |   position diagram: rows, columns,      | Row 0   fwd   0    66    0.93 |
|  Scope (o) This die      |   aligned points labelled T1..T6,       | Row 0   rev   0    66    0.21 |
|        ( ) All dies      |   arrow showing the TEM direction       | Col 2   fwd   0    24    0.18 |
+-- 2 Feature -------------+                                         | ...                           |
| [ filter...  ]           +-- 5 Fit ---------------------------------+ [Use this alignment]         |
| GLR_FSW_L0     G1  *     |   SEM against TEM, the pairs of the     | Applies to group G1 (6 feat.) |
| GLR_BSW_L0     G1        |   selected candidate, fit line,         | Scope: all wafers [ v]        |
| Pool over group [x]      |   "R2 = 0.93   n = 66   slope +0.98"    +-------------------------------+
| Row/col tolerance [auto] |                                         | Dies that disagree: (5,2) ... |
| Min pairs [3]  Slope [any]|                                        | Messages                      |
+--------------------------+-----------------------------------------+-------------------------------+
| Stored: G1 Row 0, forward, offset 0 (auto)   G2 not aligned   G3 one value per die   Rows: 66     |
+---------------------------------------------------------------------------------------------------+
```

- **Die**: the small wafer map marks the dies that have TEM; only those can be picked. **Scope** is
  "This die" (the search uses the one die, as the owner described it) or "All dies with TEM" (pooled:
  the score judges the same alignment on every die at once; see `contracts.md` 1.5). The default is
  "All dies with TEM" when more than one die has TEM, because one die's few points give a high R2 by
  chance; the die picked still drives the position diagram and is highlighted in the fit.
- **Feature**: the current feature. "Pool over group" scores every feature of its location group and
  ranks candidates by the mean R2; a star marks the features of the group. Tolerance: "auto" or a
  number, for how close two positions must be to count as the same row or column; the diagram shows
  the grouping live so a wrong tolerance is seen at once. **Min pairs** (default 3). **Slope**: Any,
  Positive, Negative (`slope_sign`).
- **Positions**: `DieMap` with the feature's points in the picked die, rows and columns marked, and
  the selected candidate's points labelled with the structure names in TEM order, with the direction
  arrow.
- **Candidates**: a table, best first: Series (Row r / Col c), Direction (forward / reversed), Offset,
  Pairs, R2, R2 raw, Slope. Selecting a row previews that candidate in the diagram and the fit; the
  best is selected after each search. Under 5 pairs the R2 cell is shown muted with a small warning
  mark. **Use this alignment** stores the selected candidate for the location group, for all wafers or
  for the current wafer only. The stored alignment is marked in the table.
- **Fit**: `ScatterChart` of SEM against TEM for the selected candidate, the line, and the annotation
  with R2, the pair count and the slope. In pooled scope the current die's pairs are emphasised.
- **Dies that disagree**: the dies whose own best differs from the pooled best; clicking one picks it.
- **Stored** (the bottom line): the alignment of every location group for the current SEM and TEM
  dataset, and how many rows the modelling table would have. **Align all groups** runs the pooled
  search for every group and stores each group's best as `auto`; a user choice is never overwritten by
  it.
- The search reruns 150 ms after any change, as a thread job with the tab's key. Typical time is under
  200 ms, so it feels live.
- Empty states, each with the button that fixes it: no TEM dataset ("Create or load TEM data in
  Registry"); the die has no TEM; the feature has one position per die ("This feature has one value per
  die: it is aligned per die", with the single candidate shown); no candidate reaches the minimum
  pairs.
- Remembered: scope, pooling, tolerance, min pairs, slope sign.

## 6. Model

Purpose: fit TEM from SEM features under the three validation schemes and keep the result.

```
+-- Setup -------------------------+-- Results ------------------------------------------------------+
| Target   TEM: tem_fwd  (66 rows) | [LOFO] [LODO] [LOWO]      R2 0.87   RMSE 0.41   MAE 0.33  n 66   |
| Features (o) All aligned (12)    +------------------------------+----------------------------------+
|          ( ) Checked in Features |  Predicted against TEM       |  Selected features               |
| [ ] Image features [set v]       |  (parity, coloured by group) |  coefficient bars + how often    |
| Validation                       |                              |  each was selected               |
|  [x] LOFO  leave one site out    +------------------------------+----------------------------------+
|  [x] LODO  leave one die out     |  Residuals [by group v]      |  Folds (table)                   |
|  [x] LOWO  leave one wafer out   |                              |                                  |
| Selection [Auto v]  Max [  ]     +------------------------------+----------------------------------+
| Alphas [Default v]               | Warnings: LOWO has only 2 wafers ...                            |
| Name [ ridge-2026-12-14-01 ]     |                                                                 |
| Notes [                        ] |                                                                 |
| [ Run  Ctrl+R ]   [ Cancel ]     |                                                                 |
+----------------------------------+-----------------------------------------------------------------+
```

- **Readiness**: above the Run button a checklist: SEM dataset picked, TEM dataset picked, at least one
  location group aligned, at least 2 groups for each ticked scheme. A missing line carries a link that
  opens the tab where it is fixed. Run is disabled until the list is complete.
- **Features**: every feature of the aligned groups, or the ones checked in the Features tab. The count
  and the names dropped for missing values are shown after the table is built.
- **Validation**: any of the three schemes; each ticked scheme is one experiment. Under LOFO a small
  choice "Site is unique: per wafer / by number" (`site_scope`).
- **Selection**: None, Auto, Forward; Max features (empty for none). **Alphas**: Default (13 values from
  0.001 to 1000), Wide (25 values from 1e-5 to 1e5), or a typed list.
- **Run** builds the modelling table, then runs the ticked schemes one after another, the folds of each
  in the process pool. The progress bar on the button shows folds done. **Cancel** (Esc) stops after the
  folds in flight. Each finished scheme is saved as an experiment at once, its results appear under its
  button in the Results header, and a toast says "Experiment #n saved". Leaving the tab does not stop
  the run; the status bar shows it.
- **Results**, for the scheme selected in the header: the summary line; the **parity plot** (predicted
  against TEM, `identity=True`, coloured by held-out group, hover names the die and structure); the
  **selected features** (bars of the standardised coefficients of the final model, with the share of
  folds that selected each as the thin marker bar; clicking a bar shows that feature against TEM in a
  small scatter); **residuals** as a box plot by wafer or die, or as a wafer map of the mean residual
  per die; the **fold table**; the warnings.
- Empty state: the checklist. Error: the message of `MlError` in the results area ("Only 1 wafer has
  TEM: LOWO needs at least 2").
- Remembered: every setup choice, per workspace.

## 7. Images

Purpose: see the SEM images by site and turn them into features.

```
+-- Folders ----------------+-- [All|Internal|Topo 1|Topo 2|Topo 3|Topo 4]   Size [---o--] ---------+
| LOT01 / W03          310  |  [thumb] [thumb] [thumb] [thumb] [thumb] [thumb]                      |
| LOT01 / W04          310  |  Site 12  Site 13  Site 14 ...                                        |
| (no wafer) scans\x    40  |  ...                                                                  |
| Lot [ v] Wafer [ v] [Set] +-- Viewer: Site 12  [Internal|T1|T2|T3|T4]  [Fit] [1:1]  contrast -----+
+-- Features ---------------+                                                                       |
| [x] Statistics and texture|            the image, zoom and pan                                    |
| [x] PCA  components [8]   |                                                                       |
| Channels [x]I [ ]T1..T4   |  Site 12: die (3,-1)  GLR_FSW_L0 41.27 ...  TEM T2 31.9               |
| Crop bottom [0] px        +----------------------------------------------------------------------+
| Name [ imgfeat-01 ]       |  Feature set imgfeat-01: 310 images, 27 columns   [PC1 vs PC2 plot]   |
| [ Extract ]  [ Cancel ]   |                                                                       |
+---------------------------+----------------------------------------------------------------------+
```

- **Folders**: the image folders with their lot and wafer (guessed from the path, shown in italics, or
  set by the user with Lot, Wafer, **Set**). The context's wafer is selected when it has a folder.
- **Thumbnails**: a virtualised grid. Thumbnails are made in the process pool, the visible ones first;
  a cell shows a neutral placeholder until its thumbnail arrives. Scrolling never waits for them. A
  site with several channels shows the channel picked by the filter.
- **Viewer**: the selected site at full resolution (`ImageView`), loaded in a thread job, contrast
  stretched between two percentiles (a two-ended slider), the channel switch, and a line with what the
  csv knows about that site (die, the current feature's value, TEM when aligned). Left and Right move
  to the previous and next site.
- **Extract** runs the feature extraction over the selected folders and channels as a process map with
  progress and cancel, then saves a named feature set. The result line shows the count, the columns and
  the images that failed, and a scatter of PC1 against PC2 whose hover shows the thumbnail and whose
  click opens the image. A saved set can then be ticked in the Model tab.
- Empty state: "No images registered. Add a folder that holds Internal_Site_<N>_.tiff or
  Topography<k>_Site_<N>.tiff files."
- Remembered: the channel filter, the thumbnail size, the extraction settings.

## 8. Experiments

Purpose: the record. Every model run is here and can be reopened, compared and annotated.

```
+-- [ filter...            ]  Scheme [All v]                                 [Compare] [Export] [Delete]
| #   Name                 Date        Scheme  R2    RMSE  Feat.  Selection  SEM      TEM      Tags   |
| 12  ridge-...-01 LOWO    12-14 21:03 LOWO    0.81  0.47  3      auto       LOT01    tem_fwd  base   |
| 11  ridge-...-01 LODO    12-14 21:03 LODO    0.87  0.41  3      auto       LOT01    tem_fwd  base   |
+-----------------------------------------------------------------------------------------------------+
| Detail of #12:  [Summary | Parity | Features | Folds | Settings | Data]                             |
|  Notes [ editable, saved as you type ]            Tags [ base, energy500 ]                          |
|  [Load settings into Model]                                                                         |
+-----------------------------------------------------------------------------------------------------+
```

- The table is a `VirtualTable`, sortable by every column, newest first by default; the filter matches
  the name, tags, notes, dataset names and feature names.
- **Detail**: Summary (the metrics, counts, alpha, duration, package versions); Parity (from the stored
  predictions); Features (the selection table and the coefficient bars); Folds; Settings (the stored
  configuration, readable); Data (what the run was fed: datasets with their file size and date, care
  area mode, the alignments, the features offered). Notes and tags are edited in place and saved 500 ms
  after the last keystroke.
- **Compare** with two or more rows selected: a table with one column per experiment and one row per
  metric and setting, differences highlighted; the parity plots overlaid in one chart, one colour per
  experiment; the selected features side by side.
- **Load settings into Model** fills the Model tab from the record and switches to it.
- **Export**: the selected experiments as one JSON file per experiment plus its predictions csv, into a
  folder the user picks. **Delete** asks once, naming the experiments.
- Empty state: "No experiments yet. Run a model in the Model tab; every run is recorded here."

## 9. Latency budgets

Measured on the development machine with the `medium` fixtures unless a line says `large`. How each is
measured is in `acceptance.md`.

| what | budget |
|---|---|
| Window on screen after `python -m semlab` | under 1.5 s (heavy imports happen after it) |
| Any single Tk-thread stall, at any time, with any jobs running | p99 under 50 ms, never over 100 ms |
| Switching to a tab already built | first paint under 50 ms |
| A control showing that it was pressed | under 50 ms |
| Typing in a filter over 10,000 rows | no keystroke delayed over 50 ms; result within 200 ms |
| VirtualTable scrolling 1,000,000 rows | each repaint under 16 ms |
| Chart with 5,000 points: draw, and redraw on resize | under 100 ms |
| Chart with 200,000 points (raster) | under 150 ms on the Tk thread |
| Hover tooltip over a chart | under 30 ms after the pointer stops |
| Alignment search, one feature, all dies with TEM | result on screen under 300 ms |
| Loading a 200,000-row csv (`large`) | first time under 5 s, from the cache under 1 s, window responsive throughout |
| Scanning a folder of 5,000 files | window responsive throughout, first rows listed within 1 s |
| Validation, `medium`, three schemes, auto selection | under 20 s, window responsive throughout |

The loop that keeps this true: `after(15)` calls `JobManager.poll(budget_ms=8)`. Anything a callback
must draw that would take longer than a frame is cut into slices over several `after` calls (rows of a
table, thumbnails of a grid, small multiples).

## 10. Command line

`python -m semlab [--workspace <folder>] [--stall-report]`. `--stall-report` runs a `StallMonitor` for
the whole session and prints its report on exit.
