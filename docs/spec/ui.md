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
| SEM data [ LOT01 v]  Wafer [ W03 v]  Care area [ LE500 v]  Rows [ all ]  TEM [ tem_fwd v]     |  context bar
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
  View (the six tabs, Ctrl+1..6; Jobs, Ctrl+J; Plot size; Interface size), Help (Shortcuts F1, About).
- **Every section of a tab is a card** (decision D-24; the owner: "some sections in the tabs have no
  clear card boundary"). One shared widget, `semlab.ui.widgets.card.Card(parent, title, actions=None)`:
  - a white surface on the window's grey background, a one-pixel border in the theme's border colour,
    the same inner padding on all four sides, and a title line at the top left in the section-title
    font, with the section's own buttons at the top right of the same line;
  - the same gap between two cards everywhere (one spacing constant), so the boundary of a section is
    seen at a glance: where one card ends, grey shows before the next begins;
  - a card's content never draws over its border, and a chart inside a card has the card's white as
    its background, so the chart does not look like a second box inside the box;
  - nothing floats outside a card: a control that belongs to a section is inside that section's card.
  Every tab uses it for every section: Registry (Sources, Files, Details of the selected file, TEM
  datasets), Features (Features, the chart with its view switch and options, Positions in die),
  Alignment (the five numbered sections and the stored alignment), and Model, Images and Experiments
  from their first build. Dialogs use it for their groups of fields.
- **Plot size** (decision D-17; the owner: enlarged, a plot's text, dots and legends are too small).
  - Charts grow what they draw with their own size (`set_auto_scale`, on by default): a maximised
    window gets larger text, dots, lines and legends, not only more empty room.
  - **View > Plot size**: Smaller (Ctrl+-), Larger (Ctrl+=), Reset (Ctrl+0), the steps as a list with
    the current one ticked (80 % to 250 %), and the tick box "Grow with the window". Ctrl + mouse
    wheel over a chart does the same. The status bar shows "Plots 130 %" for two seconds after a
    change. It applies to every chart of every tab at once, as a redraw through the debounce, and is
    remembered for the application (not per workspace: it is about the screen and the eyes).
  - **View > Interface size**: 90 %, 100 %, 115 %, 130 %, 150 % for the fonts and spacing of the
    widgets themselves (tables, lists, buttons), applied at once through the theme, remembered the
    same way. Tables recompute their row height from the font.
  - A chart's own menu button has "Plot size for this chart" for the one chart that needs it (a
    crowded heat map), which overrides the application's until reset.
  - PNG export and "Copy image" use the size on screen.
- **The SEM data at hand is a set of csv (decision D-25; the owner: one csv is one wafer, the
  training dies come from several csv, the model goes to other dies and to unseen wafers).**
  - The first combobox of the context bar, **SEM data**, lists the collections first, then the
    single files: "All SEM csv (6 wafers)", the user's named collections, a separator, each csv. A
    project with more than one SEM csv starts on "All SEM csv"; a project with one starts on it.
  - A collection is made in Registry: select SEM csv rows, **Group as collection...** (a name);
    a card **Collections** lists them (name, members, wafers, dies) with Rename, Edit members,
    Delete. "All SEM csv" is built in and cannot be deleted.
  - **What a wafer is, per collection (decision D-41; the owner, 2026-12-15).** The Group dialog
    and the Collections card carry one choice, "A wafer is": `Each csv` | `Lot + Wafer id`.
    `Each csv` is the default everywhere (decision D-45; the owner: one csv is always one wafer):
    the Wafer lists, the per-wafer alignment, LOWO, LODO and LOFO name the csv. The choice is a
    small one, on the second line of the dialog, since the owner never changes it; a csv that
    holds several wafer ids shows as "name:id" wafers and the collection's note says so. Changing
    it on a collection reloads it, as a job. "All SEM csv" has the choice too.
  - Every tab works on the collection as on one csv: Wafer lists its wafers (with the file each
    comes from in the tooltip), Features draws any of them and the distribution by wafer over all,
    Alignment and Model below. Loading it is a job; the status says "Loading 6 csv...".
  - What the collection could not take is said once, in a line under the context bar that opens a
    list: features left out because a csv lacks them, a csv that failed to load, a wafer found in
    two files.
- **One care area at a time (decision D-27; the owner: a care area is a landing energy, it measures
  other positions, and "they must not be mixed" in alignment or training).** The Care area combobox
  lists the care areas of the SEM data and one is always chosen: the first on a new project, then
  the one last used in the project. There is no "All": the choice "All (pivot)" is removed.
  - Everything is filtered by it before anything is computed: the features and positions shown,
    the alignment search and the alignments listed (an alignment belongs to its care area and is
    never offered for another), the training table, the prediction.
  - It is shown where a result is read later, not only in the bar: the Alignment tab's "In use"
    line and status card ("LE500"), the first line of the Model tab's readiness list, the name
    proposed for a run (`ridge-LE500-...`), a column of the Experiments and Models tables, the
    notes of a copied formula.
  - A model is applied only to rows of the care area it was trained on. Predict shows that care
    area as text, not as a choice; a target without it is refused: "this model was trained on
    LE500; LOT03_W02 has LE1000 only".
  - The one place two care areas are seen together is the Features tab's Distribution "by Care
    area", a comparison of the same feature's values; nothing is aligned or fitted from it.
  - Changing the care area marks the alignment and model panes stale like any context change; a
    pane never shows numbers of another care area.
  - A care area is usually a number (decision D-29). The box lists them by value (`500, 1000,
    2000`, not as text). A bare number is never left alone where it could be read as something
    else: outside the box it is written "Care area 500" in sentences and status lines, `CA500` in
    a proposed run name and in a file name, and the column header "Care area" stands over it in
    tables. A csv's blank care area reads "(blank)".
- **Context bar**: four comboboxes and the Rows field (decision D-48, the next point). Wafer lists the wafers of the SEM dataset plus "All wafers". Care
  area lists the dataset's care areas (see above). TEM lists the TEM
  datasets plus "(none)". A change publishes one context event; the visible tab refreshes, the others
  go stale. With no SEM dataset registered the bar shows "No data yet - add a folder in Registry".
- **Rows, in the context bar (decision D-48; as built, W6-ui-scope-rows).** The bar reads SEM data,
  Wafer, Care area, Rows, TEM. Rows is the condition on the metadata columns (section 6, D-44),
  moved from the Model tab to the data scope, beside the care area: one context field (`where`,
  which follows the SEM data), read by every tab through `semlab.ui.scope.rows(app)` and given to
  the data calls as `where=` (contracts 1.6).
  - The field reads "all"; or the condition ("RECIPE = A") in the accent colour; or "no row: ..."
    in red when the condition keeps nothing. Its tooltip holds the whole condition and the counts.
    A click opens the list "Rows kept in every tab": a column, its values with their row counts and
    "in n csv", and Apply / Every row / Close. A column that holds one value in each csv says so
    ("TOOL holds one value in each csv: picking a value picks whole csv").
  - Features, Alignment and Model build what they show from the kept rows. Features names the
    condition in its selection line ("Rows: RECIPE = A"). The Model tab keeps its line "Rows:
    RECIPE = A (19,860 of 63,552 rows)"; its "Change..." opens the bar's list.
  - Alignment: an alignment found under another condition is never searched again or dropped by
    itself. An amber notice says so ("The alignment in use (project) was found on every row; the
    rows now are the rows where RECIPE = A (top bar). Here it matches at R2 0.99 over 9 dies.
    Search again stores the best of these rows for the project.") with **Search again** and
    **Keep it**. The "In use" line ends with the scope ("Care area 500, the rows where RECIPE = A").
  - Predict applies the scope's condition to the rows it predicts and names a difference from the
    model's ("The model was trained on the rows where RECIPE = A; the rows predicted here are every
    row (Rows in the top bar)."). The job passes the condition to `inference_output(where=)`
    (contracts 1.6), which writes the kept rows only.
  - A condition that keeps no row puts a note in each tab ("No row of All SEM csv is kept by TOOL
    = NOPE. Change the rows in the top bar (Rows), or keep every row.") with **Change rows...** and
    **Every row**; nothing is searched or run.
  - Measured on qa's `by_dataset` preset, care area 500: the bar is one row at 1280x775 at 96 and
    at 120 dpi (1,263 of 1,280 px at 120) and at 2048x1152 at 120 dpi; a change of Rows holds the UI
    thread for p99 35.2 ms, max 57.9 ms; the first facts under a new condition are a job of about
    3.1 s (not measured on 20 csv of 238k rows). After W6-ui-after-scope: a change of Rows holds
    the UI thread for 21 to 30 ms at most inside the full suite (125 to 130 ms before: closed
    windows were not released, and Features and Model were laid out twice per change); the
    Alignment Positions chart draws data at 1280 wide for every content height from 720 to 775
    with the notice shown; the no-row note stays inside one card; the Model tab's readiness line
    and the Predict page's refusal offer "Every row" too; `inference_output(where=)` does the
    filtering.
- **The smallest window.** "1280x775" in this document and in the walks is the window's content
  as Tk's geometry gives it: the area under the menu bar. The frame with its menu bar is about 800
  tall at 120 dpi. A capture 775 tall that includes the menu bar shows a content of about 750,
  which is below the size asked; the layouts are tested down to a content height of 720 so that
  such a window still works. The owner's display is 2048x1152 at 125 % (120 dpi).
- **Status bar**: left, the last message (what finished, what failed); it fades to a neutral colour
  after 6 seconds. Right, the job indicator: a count, a combined progress bar, and a button that opens
  the **job popover**: one line per job with its name, progress bar, message and a cancel button;
  finished and failed jobs stay listed for 30 seconds, a failed one with "Details" (the traceback in a
  copyable text box).
- **Toasts**: a small note for things that finished elsewhere ("Experiment #12 saved", with a
  "Show" link), never taking focus. As built (W5-ui-meta-filter, decision D-47): the note sits
  **in the status bar**, left of the jobs area, one at a time, for 6 seconds (12 with an action),
  cut with a tooltip when long; it lies over no control and no plot.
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
- **The Files table has a Path column (decision D-44; the owner, 2026-12-15: "some datasets have
  the same name and a different path, and the user cannot tell them apart").** After Folder: the
  full path of the file's folder, cut in the middle when the column is narrow (the drive and the
  last folders stay), whole in the tooltip and in the details title. It sorts and filters as the
  other columns do. The members list of the Group dialog and of Edit members shows the same path
  beside each name.
- **Details, SEM csv**: a list "column -> role" (X position, Y position, Die X, Die Y, Lot,
  Wafer, Site, Radius, Relative id, Care area, Feature, Metadata, Ignore) with the detected role
  selected. **Every line has its role in a drop-down of its own (D-44)**: a click on the role (or
  F2, or a letter key on the selected line: F feature, M metadata, I ignore) opens the list in
  place; with several lines selected the role picked goes to all of them. A role that only one
  column may hold (the keys) moves: the column that held it becomes Metadata, and the line says
  so until Apply. Changed lines are marked; **Apply roles** stores them and reloads the dataset,
  **Revert** drops them; Apply is disabled, with the missing ones named, until the four required
  roles are set. A filter box over the list and a count per role ("42 features, 5 metadata, 2
  ignored") stand above it. The list is a virtual one: a csv of 400 columns scrolls as 20 do.
- **Layout by width (as built, W5-ui-meta-filter).** From 1,500 px at 100 % the tab is Sources |
  Files | Details side by side with Collections and TEM datasets below (at 2048 by 1152 at 125 %:
  Files 19 rows, role list 15 to 17 lines); under that width Details stands under Files (at 1280
  by 775: Files 5 rows and 6 role lines with a file selected, 10 rows with nothing selected). The
  sash refits after a resize unless the user placed it; places are remembered per layout.
- **Details, collection (D-44)**: selecting a collection in the Collections card shows the same
  list for all its members together: one line per column name (after the name map), with the
  number of members that have it ("18 of 20") and its role, or `mixed` where the members differ
  (the tooltip says which). A role picked there goes to every member that has the column, in one
  job, with one line of progress; a member where the change cannot hold (it would leave a
  required role empty) is left as it was and named. The summary
  (rows, wafers, dies, sites, features, care areas, location groups with their feature counts) fills in
  when the background summary job finishes.
- **Names that differ from the defaults** (decision D-15). Three places, one idea: tell the program
  once, for the project, and every file after that is read the same way.
  - **Treat as SEM csv...** on a file listed as "other csv" (its key columns have other headers):
    opens the same "column -> role" list with the program's best guess. **Apply roles** registers the
    file as a SEM dataset. "Remember these names for the project" (ticked by default) adds each
    header chosen for a key role to the project's names, so the next csv with those headers is
    recognised by the scan with no question asked. Until the four required roles are set, Apply is
    disabled and the missing ones are named.
  - **Project > Names...** (also a button in the SEM csv details): the project's name map. Page
    "Columns": one line per key role with its extra header names. Page "Features": the rules
    (pattern, replacement; for a prefix or suffix that a whole file carries, such as `^M1_` to
    nothing) and the exact aliases (name in the file -> name in the project); **Add from two
    files...** lists the features of two csv files side by side, pairs the ones that become equal
    under the rules, and lets the user pair the rest by hand. A live preview on a chosen csv shows
    every column, its role, the name it will carry, and in red a collision (two columns ending on one
    name), which blocks Save. Saving reloads the datasets it changes, as jobs.
  - Why it matters is said where it bites: when a csv inherits the project's alignment by "similar
    features", or a stored model cannot be applied because the csv lacks `GLR_FSW_L0`, the message
    offers "Open Names..." with the closest names of that csv listed.
  - **Image names...** (button above the file table, and in the Images tab): the project's patterns
    above the built-in ones. Unmatched image files are listed with their count ("40 image files
    match no pattern"). **Add from an example**: pick an unmatched file, mark its site number and,
    when it has one, its channel text; the program proposes a template (`*_S{site}_{channel}`), the
    user may edit it and name the channel, and the preview says at once "matches 310 of 320; 10
    unmatched" with the first unmatched names and, per channel, the count of sites. A template that
    cannot be used says why. Save re-reads the names of the registered files in a job; no folder is
    walked again.
- **Create TEM dataset from file**: a dialog with the file preview on top and the mapping below: Layout
  (Wide / Long), Die column or Die X and Die Y columns, Lot column or a fixed lot, Wafer column or a
  fixed wafer, **Csv: a Dataset column of the file, or one csv picked from the list of the
  registered SEM csv with its path beside the name, or none (decisions D-42 and D-46: the SEM csv
  each row belongs to; the owner: a TEM file that holds only the die and the T columns is assigned
  to a csv directly; the live count then also says "names 6 csv, 5 of them registered" and lists
  the names no csv has)**. When the context bar is on one csv, that csv is proposed. The TEM
  datasets card shows what each dataset is assigned to ("tem_w07 -> W07_LE500.csv", or "4 csv",
  or "not assigned") and has **Assign to csv...**: the dataset's rows grouped by what they say
  now (a csv name, a lot and wafer, or nothing), each group with a drop-down of the csv; **Add
  file...** appends another TEM file with its own csv. The structure columns in order (checkboxes, reorder with Alt+Up/Down). Everything is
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
| Series [Auto v]          |                                         |                               |
+--------------------------+-----------------------------------------+-------------------------------+
| In use: G1 Row 7, forward, offset +3 (project)  R2 here 0.91  [Re-align this csv]   Rows: 288     |
+---------------------------------------------------------------------------------------------------+
```

**The project's alignment is the default; aligning a csv again is a choice** (owner, 2026-12-14). TEM
cuts the same row or column of the grid throughout a project, so the alignment is stored once for the
project and every csv uses it without a new search. Nothing stops the user from aligning one csv on
its own: that is an ordinary action of this tab, never forced and never blocked.

- **Alignment comes before training, at both levels (decision D-25; the owner: "the alignment of TEM
  and SEM must be done, whether STR or DIE level").** A card **Alignment status** at the top of the
  tab, one row per wafer of the TEM dataset and of the SEM data at hand (`Workspace.tem_coverage`
  plus the alignment each wafer resolves to):

  ```
  Wafer        csv          TEM dies  matched  DIE level   STR level                         R2 here
  LOT01/W01    LOT01_W01    3         3        ready       G1 Row 7, fwd, +2 (project)       0.88
  LOT01/W02    LOT01_W02    2         2        ready       G1 Row 7, fwd, +2 (project)       0.31  check
  LOT02/W05    (no csv)     2         0        no csv has this wafer
  LOT02/W07    LOT02_W07    0         -        no TEM: prediction only
  ```
  - **DIE level** is ready when every TEM die of the wafer is matched to a die of a csv (lot, wafer,
    die index). What is not matched is named with its reason and a way out: "Assign this TEM file
    to a wafer..." when the TEM has no lot or wafer, the Registry when no csv has the wafer.
  - **STR level** is ready when, on top of that, the anchor group has an alignment for the wafer. The
    score of the inherited alignment is computed per wafer, so a wafer on which the project's series
    scores no better than chance is marked "check" and a click selects that wafer in the search
    below; nothing is changed for it without the user.
  - **Align all** runs the search over every wafer with TEM at once: the pooled best is offered as
    the project's alignment, and the table shows each wafer's own best beside it.
  - The Model tab's readiness list reads this status: only matched dies of wafers that are ready at
    the chosen level enter the training table, and the count per wafer is shown there.
  - Selecting a row makes that wafer the one the search, the candidates and the fit below work on.
- **Scope of "Use this alignment"**, a drop-down beside the button:
  **Project (default for every csv)** | **This csv and TEM dataset only** | **This wafer only**.
  The first choice in a project with no alignment yet is "Project"; once the project has one, the
  drop-down starts at "This csv and TEM dataset only", so that re-aligning one csv does not silently
  change every other csv. Replacing the project's alignment asks once: "Replace the project's
  alignment for group G1? N other csv files use it."
- **When the csv at hand has no alignment of its own**, the tab opens on the inherited one: the
  candidates table still lists every candidate of a fresh search on this csv (it takes under 200 ms),
  with the inherited candidate selected and marked "project". The bottom line reads
  "In use: G1 Row 7, forward, offset +3 (project)   R2 here 0.91".
  - When the fresh search's best is the same candidate, nothing more is said.
  - When it differs, an amber line under the table says so and offers the choice, without making it:
    "A search on this csv prefers Row 8, forward, offset +3 (R2 0.93 against 0.41).
    [Keep the project's] [Use Row 8 for this csv] [Use Row 8 for the project]".
  - When the inherited series does not exist in this csv (fewer rows), the line is red: "The project's
    Row 7 does not exist in this csv (rows 0..5). Align this csv." and the modelling table has no rows
    for the group until the user picks.
  - **When the TEM dataset has no die of this csv** (the usual case of a csv that only inherits: TEM
    was cut on another lot), nothing can be searched or scored here. Every pane says so instead of
    keeping the previous csv's content: the die box "No die of this csv has TEM in <dataset>", the
    candidates table and the fit empty with the same sentence, the positions diagram showing the
    current die with the inherited series marked. The bottom line shows the alignment without a
    score: "In use: G1 Row 7, forward, offset +3 (project)   no TEM here to score it". A pane never
    shows numbers of a csv other than the one in the context bar (found by main's walk on
    `sample_data`, 2026-12-14: LOT01's die, candidates, fit and "R2 here 0.88" stayed on screen after
    switching to LOT02).
- **Re-align this csv** (the button of the bottom line) is the same as selecting a candidate and
  storing it for "This csv and TEM dataset only". **Back to the project's alignment** appears in its
  place when the csv has its own, and deletes the csv's own alignment.
- **Origin** is always shown beside a stored alignment: `project`, `project (similar features)`,
  `this csv`, `this wafer`, and `auto` or `user`.
- **Series**: `Auto` | `Rows only` | `Columns only` | `Row r` | `Col c` (`only=`): the user who knows
  that TEM is row 7 fixes it and the search settles only the direction and the offset; the user who
  knows only that TEM runs along a row picks `Rows only` (decision D-43; the owner, 2026-12-15).
  `Auto` is the default. The choice is stored with the TEM dataset and the care area, as the main
  feature is, and every automatic search obeys it: the suggestion of a main feature, the search
  after one is picked, the check per wafer. Where it is not `Auto` the status line says so
  ("rows only"), so that a missing candidate is never a puzzle.

- **Die**: the small wafer map marks the dies that have TEM; only those can be picked. **Scope** is
  "This die" (the search uses the one die, as the owner described it) or "All dies with TEM" (pooled:
  the score judges the same alignment on every die at once; see `contracts.md` 1.5). The default is
  "All dies with TEM" when more than one die has TEM, because one die's few points give a high R2 by
  chance; the die picked still drives the position diagram and is highlighted in the fit.
- **The main feature (decision D-32; the owner, 2026-12-15: "TEM has a main feature that
  corresponds to it, so we choose one main feature and align it with TEM automatically").** The
  alignment is found with one feature, the one that measures what TEM measures, and the user says
  which.
  - A box **Main feature** stands first in the search card. It is stored for the TEM dataset and
    the care area (`ws.set_main_feature`), so it is chosen once and is there for every csv, every
    wafer and the next session. With none stored, the card reads "Choose the feature that
    corresponds to this TEM" and the search does not start on a feature the user did not choose.
  - **Suggest** ranks the features of the care area by how well their best alignment scores above
    its chance level (a thread job over the dies with TEM) and lists the first five with their R2;
    the user picks. It is a help for a new project, never a choice made for the user.
  - "Align all" and every automatic search use the main feature. The alignment found belongs to
    the main feature's location group, which becomes the **TEM positions** group (the anchor) of
    the care area; the other features enter training by decision D-31.
  - The Features tab marks it (a small "TEM" tag beside the name) and "Show TEM" overlays TEM on
    it by default; the Model tab ticks it in the pool, shows "main feature alone" among the
    baselines (what the model must beat), and offers "always keep the main feature" beside the
    selection method (ticked by default).
  - Choosing another main feature keeps the stored alignments (they belong to their groups) and
    marks the status card "aligned with GLR_FSW_L0; the main feature is now GLR_TCD_L0: align
    again?".
- **Feature**: the main feature by default; any other feature can be picked for a look. "Pool over
  group" scores every feature of its location group and ranks candidates by the mean R2; a star marks the features of the group. Tolerance: "auto" or a
  number, for how close two positions must be to count as the same row or column; the diagram shows
  the grouping live so a wrong tolerance is seen at once. **Min pairs** (default 3). **Slope**: Any,
  Positive, Negative (`slope_sign`).
- **Positions**: `DieMap` with the feature's points in the picked die, rows and columns marked, and
  the selected candidate's points labelled with the structure names in TEM order, with the direction
  arrow.
- **Candidates**: a table, best first: Series (Row r / Col c), Direction (forward / reversed), Offset,
  Pairs, R2, R2 raw, Slope. Selecting a row previews that candidate in the diagram and the fit; the
  best is selected after each search. Under 5 pairs the R2 cell is shown muted with a small warning
  mark. **Use this alignment** stores the selected candidate for the location group with the scope
  chosen beside it (project, this csv and TEM dataset, or this wafer; see above). The alignment in use
  is marked in the table.
- **Fit**: `ScatterChart` of SEM against TEM for the selected candidate, the line, and the annotation
  with R2, the pair count and the slope. In pooled scope the current die's pairs are emphasised.
- **Dies that disagree**: the dies whose own best differs from the pooled best **and is above its
  chance level**; clicking one picks it. Dies under their chance level are counted apart as
  "undetermined (too few pairs to tell on their own)", never as disagreeing.
- **Chance level**: the candidates table has a column "Chance" (`r2_chance`) beside R2, and the fit
  annotation reads "R2 = 0.93 (chance 0.08)   n = 66   slope +0.98". An R2 under its chance level is
  shown muted with the warning mark. In scope "This die" with few TEM structures this is the normal
  state, and the tab says why: "One die with 6 pairs: any alignment can reach R2 0.99 by chance. Use
  All dies with TEM."
- **In use** (the bottom line): the alignment each location group resolves to for the current SEM and
  TEM dataset (`resolve_alignments`), its origin, the R2 it scores on this csv, and how many rows the
  modelling table would have. **Align all groups** runs the pooled search for every group that has no
  alignment at all and stores each group's best for the project as `auto`; a user choice and an
  inherited alignment are never overwritten by it.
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

- **The training set is dies of several csv (decision D-25).** Under the Level control a small table
  **Training dies**: one row per wafer of the SEM data at hand: csv, dies with TEM, dies aligned at
  the chosen level, rows that enter the table, and a checkbox "use" (ticked for every ready wafer;
  unticking a wafer keeps it out of training, so it can be predicted as an unseen one afterwards).
  Its footer: "7 dies on 3 wafers, 140 rows; 2 wafers have no TEM (prediction only)".
  - The validation choices carry what they answer: LOWO "a wafer the model never saw" (the owner's
    case, ticked first when there are 3 or more training wafers), LODO "another die of the wafers
    it knows", LOFO "another site". With 2 training wafers LOWO runs and says how little 2 folds
    prove; with 1 it is greyed with that reason.
  - Results under LOWO add a per-wafer line: RMSE of each held-out wafer, the mean and the worst
    (named), since wafers hold different numbers of dies and the pooled score follows the largest.
  - A results page **Wafers needed** (`wafer_curve`): RMSE on a held-out wafer against the number of
    training wafers, with its band; run on demand like the permutation test.
- **Every feature of the care area is a candidate (decision D-31; the owner: "as long as the
  CAREAREA is the same, the features can all be mixed for training. A feature may also be a
  site-level average, and that can be used too").** The feature pool lists every feature that has
  values in the care area at hand, whatever its location group, and none is greyed or missing
  because its group has no alignment. A column **Enters as** says how its value reaches a training
  row, from `ModelTable.report["enters"]`:
  - "value at the TEM position" (its group is aligned);
  - "site average" (the csv gives one value per site, at the site's average position);
  - "mean over the site" (measured at other positions of the site; not aligned). A small link
    "align it" beside this one opens Alignment on that group; it is an offer, not a requirement.
  The readiness list needs one aligned group at the STR level (the TEM series must be paired with
  positions once) and nothing more; it no longer counts groups ("1 of 2 location groups aligned"
  becomes "TEM positions: G1 Row 7, forward, +2; 6 features there, 6 as site values").
  - The same words replace the bare `G1`, `G2`, `-` wherever a location group is shown (the
    Features list, the pool, the Alignment tab): the column header is "Location group" and a group
    reads "G1 TEM positions", "G2 other positions", "site average". A site average is drawn at
    its position on the wafer map and as one point in the die map; it is never described as having
    no position (the owner: "there is still the die's average position").
- **Readiness**: above the Run button a checklist: SEM dataset picked, TEM dataset picked, at least one
  location group aligned, at least 2 groups for each ticked scheme. A missing line carries a link that
  opens the tab where it is fixed. Run is disabled until the list is complete.
- **Features**: every feature of the aligned groups, or the ones checked in the Features tab. The count
  and the names dropped for missing values are shown after the table is built.
- **Validation**: any of the three schemes; each ticked scheme is one experiment. Under LOFO a small
  choice "Site is unique: per wafer / by number" (`site_scope`). A wafer is a csv by default
  (D-45), so "per wafer" holds out a site of one csv, never the same site number of another csv
  with it.
- **Rows (decision D-44; the owner, 2026-12-15: roles set in the Registry "so that filtering at
  training is easier").** Changed by decision D-48: the condition is the data scope's, set in the
  context bar and obeyed by every tab (section 2); the list described here is the bar's, the Model
  tab shows the line and "Change..." only, and Predict applies the scope's condition. What follows
  is D-44 as first built. A line "Rows: all" opens a small list of conditions on the metadata
  columns of the SEM data: a column, and the values kept (a checked list of the column's values,
  with their row counts, from the facts: nothing is loaded to show it). The conditions are applied
  to the SEM rows before the table is built, as the care area is; the line then reads "Rows:
  RECIPE = A, B; TOOL = 3 (61,200 of 81,625 rows)". They are recorded with the experiment and
  shown in its details; Predict with a stored model does not apply them and says so.
  As built (W5-ui-meta-filter, on qa's `by_dataset` preset): the list shows RECIPE B 43,692 and
  A 19,860 in 0.126 s with no load; applied, "Rows: RECIPE = A (19,860 of 63,552 rows)" and a LOWO
  run of 9 dies, 144 rows (R2 0.988); with no condition the metrics are those of before to the
  last digit. TEM values on rows the condition does not keep leave the table and a note counts
  them ("256 TEM values on rows the condition RECIPE = A does not keep left out"). A condition
  that keeps no row, no die with TEM, or names a column a csv lacks is a readiness line with
  "Change rows..."; Run stays off. The record holds `data["where"]` and `where_rows`.
- **Schemes that coincide.** In the owner's current data one die is one field of view, so LOFO and
  LODO hold out exactly the same rows. Once the modelling table is built, the tab compares the
  groupings of the ticked schemes (two schemes coincide when their labels split the rows into the same
  sets). For schemes that coincide it says so beside them ("LOFO and LODO are the same on this data:
  one site per die"), fits once, and saves one experiment whose scheme reads `LOFO = LODO`, so the
  record is not filled with twins. When they differ, each is its own run as above.
- **Level** (decision D-12), a segmented control at the top of Setup: **STR** | **DIE** | **Compare**.
  - **STR**: one row per TEM structure (the table above). Needs an alignment.
  - **DIE**: one row per die: every feature averaged over the die, the target the die's TEM (the given
    value when the TEM dataset has one per die, else the mean of the die's structures, shown as
    "simulated from N structures per die"). Under it: "Average features over: (o) the whole die
    ( ) the positions TEM cuts" (`die_features`). With "the whole die" it needs no structure
    alignment, only the die-level one: each TEM die matched to its die in a csv (Alignment status).
  - **Compare**: runs STR and DIE on the same dies and folds and shows the four-way table below.
    Offered only when the TEM dataset has structures (a dataset with one value per die has no STR
    truth; the choice is greyed with that reason).
  - A run of either level is always scored at the other level too when its frame exists (`cross`).
    The summary line then reads, for an STR run:
    "STR  R2 0.93  RMSE 0.41  n 576   |   as die means  R2 0.95  RMSE 0.22  n 24",
    and for a DIE run: "DIE  R2 0.88  RMSE 0.30  n 24   |   applied to structures  R2 0.71 ...".
  - LOFO is offered at DIE level only when one die is one site (it is then LODO, and the "coincide"
    rule folds them).
- **Compare levels** result, shown above the parity plot when the level is Compare:

  ```
  Trained with        scored on structures        scored on die means
  STR-level TEM       R2 0.93  RMSE 0.41  n 576   R2 0.95  RMSE 0.22  n 24
  DIE-level TEM       R2 0.71  RMSE 0.82  n 576   R2 0.88  RMSE 0.30  n 24
  ```
  Clicking a cell shows that cell's parity plot and residuals; the two parity plots of one column can
  be overlaid ("STR-trained" and "DIE-trained" in two colours on the same axes), which is the picture
  of what is lost by having only DIE-level TEM. One line under the table says it in words: "With only
  die means of TEM, structure-level RMSE goes from 0.41 to 0.82." A Compare run saves two experiments
  that name each other (`pair`).
- **Too little TEM is said, not hidden.** The readiness list counts the dies with TEM. With 2 (the
  owner's present data: one die on each of two wafers): STR runs, LOFO, LODO and LOWO coincide (two
  folds: train on one die, test on the other) and the result carries "2 dies with TEM: each fold
  trains on one die; treat the score as a first look". DIE and Compare are greyed: "A DIE-level model
  needs at least 3 dies with TEM (this data has 2)". From 3 to 7 dies DIE runs with the warning
  "N dies: N points; this score means little".
- **Feature pool and how many to keep** (decision D-14). "Features" opens a searchable checklist of
  every feature the level offers, grouped by location group, with Select all / none / invert and the
  count ("9 of 12 candidates"); the ticks are the pool. **Selection**: None | Auto | Forward | Best
  subset. **Number of features**: `auto` (the method decides) or a number `k`: exactly `k` of the pool
  are kept, chosen automatically inside each fold. "Best subset" says how many subsets it will score
  before it runs and falls back to Forward, saying so, above 5,000.
- **Stability** (a results page beside "Selected features"): a heat map, folds down and features
  across, coloured by the coefficient (white where the fold did not select the feature), and the
  table under it: feature, selected in % of folds, mean rank, coefficient mean and spread, sign
  agreement. A feature kept by the final model but selected in under half of the folds is marked.
  **Export fold csv** writes `folds.csv` (one row per fold: held-out group, sizes, alpha, RMSE, bias,
  the features chosen) and `fold_features.csv` (one row per fold and feature: selected, rank,
  coefficient) for the scheme shown; every saved experiment has both in its folder already.
- **Combinations** (a button beside Run; its own results page): scores **every combination** of the
  pool of the sizes chosen ("Sizes [1] to [3]", "Always include [...]") under the scheme selected. It
  says the count first ("793 combinations") and refuses above the cap with the count. It is exact
  and therefore slow on a large table (decision D-21: about 2 s on 480 rows, minutes on 30,000):
  above 5,000 rows the count line adds "on 30,000 rows this takes minutes", the progress shows the
  time left from the first batch on, Cancel keeps nothing, and every other tab stays usable. Result: a
  sortable table (features, k, R2, RMSE, MAE, alpha) and a scatter of RMSE against k with the best of
  each size marked. **Save csv** writes the whole table; the run is also kept in the workspace and
  listed under Experiments > Combinations. **Use this combination** fills the pool with that subset,
  Selection None, ready to Run as an ordinary experiment. A fixed line above the table: "The best of
  N combinations is chosen by the same folds that score it, so its score is optimistic. Run it, or
  use Auto / Forward / Best subset, for a score with the selection inside each fold."
- **What the score is worth**, in the summary line of every result: the bootstrap interval over
  groups and the baselines, "R2 0.87 [0.79, 0.92]   RMSE 0.41 [0.35, 0.49]   mean-only RMSE 1.32,
  best single feature 0.66". **Permutation test** (a button in the results header, 200 shuffles, with
  progress and Cancel): shows the observed R2 against the histogram of the shuffled ones and
  "p = 0.005"; stored with the experiment.
- **Alphas**: Default (13 values from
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
- **The fitted line (the owner, 2026-12-16: "model training lacks the fitting line"; as built,
  W7-ui-fit-and-radius).** Every parity plot (Model results, the Compare cells and their overlay,
  Experiments Parity and Compare Parity) draws the least-squares line through every point shown,
  solid, and y = x dashed. The chart's legend cannot name lines yet (W7-plot-lines-markers), so the
  caption under the plot names them: "fit: slope 0.98, intercept +0.46 (solid)   y = x (dashed)";
  Compare adds "(solid, every run)" and a cell adds "n = N". Experiments keeps "R2 = ...   RMSE ...
  n = 384" on the line above. The words come from `semlab/ui/fitwords.py`; the numbers equal
  `semlab.plot.scatter.least_squares`.
- **Radius (the owner, 2026-12-16: die-level predictions against the wafer radius, "to be made";
  as built, W7-ui-fit-and-radius).** A page "Radius" in the Model results and in an experiment's
  details, and two views on the Predict page (Map | Radius | Radius, all wafers). One point per
  die: x the die's mean WAFERRADIUS over the care-area rows, y the die's predicted TEM. Colours
  follow the wafer's display name with the legend outside the plot; a die's TEM is a hollow
  diamond in its wafer's colour; training dies are ringed. Hover gives wafer, die, radius,
  prediction, TEM and residual; a click on a die selects it on the wafer map and the reverse.
  Axis titles "Wafer radius" and "Predicted TEM". A run stores WAFERRADIUS with its predictions
  (contracts 2.5); a run saved before W7 says so on the page and draws nothing. On the Predict
  page the Experiments run list and notes fold away under a window height of 760 so the chart
  keeps its legend and caption. Not yet proved at 2048x1152 (the three captures taken at that
  size were all the Parity page); the Model results page is small there with its title and legend
  cut: W7-ui-csv-label fixes and shows it first.
- Empty state: the checklist. Error: the message of `MlError` in the results area ("Only 1 wafer has
  TEM: LOWO needs at least 2").
- Remembered: every setup choice, per workspace.

### 6.1 Image features in the Model tab (as built, W11-ui-recipe and W11-ui-group; decision D-58)

- **The page "Compare with image features"** (`tabs/model_compare.py`). Left: the validation
  (LODO or LOWO, chosen here, not defaulted), the csv features A, "Also run both (C)", whether
  the ROIs were chosen on this TEM, Compare and Cancel with what is missing said; and the pairs
  (a csv feature and the image feature that replaces it in B, each image feature with its screen
  r; by default the check feature is paired with the image feature of the highest screen r).
  Right: the variants A, B and C (features, RMSE and R2 each with its interval, the rows every
  variant ran on said once above), B minus A per fold as a bar chart (blue the lower RMSE,
  orange the higher) with how many folds improved, and the sentence of `semlab.ml.compare` with
  the TEM warning when it applies. Each variant uses exactly the features listed: no selection.
- The three runs are one background job and are kept as three experiments of one comparison
  group (contracts 2.8). In Experiments they are neighbours; deleting one of them asks first and
  says in the question what happens to the group (a group of two is dissolved, the other run
  stays).
- **Training** with an image feature keeps the recipe's digest on the model; it is refused, with
  the csv that differ named, when the csv trained on were not made under one digest.
- **Prediction** (the Models tab's Predict, `predict_jobs.py`) asks `check_prediction` first: a
  csv whose image features were made under other settings, are stale, are missing or are of
  another bit depth is refused whole, with the csv, the feature and the difference in words; a
  site the gate skipped has no prediction for its die and the page counts them; a model without
  a digest, or with "Bit depth unknown" on one side, predicts with a warning shown and written
  into the report.
- Nothing changes size when a result arrives. Tests: `tests/ui/test_recipe.py`.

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
- **Channels are the project's** (decision D-15): the channel buttons of the header and of the viewer
  are built from the channels the registered images have, never a fixed five. They are labelled by
  detector as the owner names them: **BSE** for the `Internal` image and **SE 1**, **SE 2**, ... for
  `Topography<N>` (the tooltip gives the word in the file name), then any channel the project's own
  patterns name. More than seven become a drop-down. The built-in rules read any file name that holds
  `Internal` or `Topography<N>` and `Site` with its number, so most projects never open
  **Image names...**.
- Empty state: "No images registered. Add a folder that holds Internal_Site_<N>_.tiff or
  Topography<k>_Site_<N>.tiff files." When image files were found but none matched a pattern, it
  reads instead "320 image files were found but their names match no pattern." with the button
  **Image names...**.
- Remembered: the channel filter, the thumbnail size, the extraction settings.

### 7.1 A folder's csv, the positions on the image and their placement (as built, W8-ui-image-positions; decisions D-50 to D-53)

The header of the tab has three pages: **Images** (the thumbnails and the viewer, as above),
**Place** and **Feature sets**.

- **Folders.** Each folder has a csv drop-down by display name. The path's guess reads "(guess
  from the path)", and "none" is offered. Under it a two-line coverage line reads "N channels x
  M sites, none lacking; every csv site has an image"; a click lists what is missing per channel
  and care area.
- **Viewer.** "Positions" puts the csv's positions on the image as markers drawn into the image,
  coloured by the current feature. The site's die map and the colour bar take the thumbnail
  grid's room; a hover or a click on either marks the other. `sumExternal` is a channel.
- **Place** (D-52: placement by profiles; one screen, no wizard).
  - Two control lines: care area, site with < >, channel (`sumExternal` by default) and the csv;
    then the data bar crop, Bright / Dark (the program's guess preset), Draw ROI / Whole and
    "Adjust by hand".
  - The hand row, enabled by "Adjust by hand": Drag, px/unit, Turn 90, Flip x, Flip y, offset,
    Apply, Two points.
  - The image with its y profile beside it and its x profile under it, both following zoom and
    pan. The profiles show the peaks, the csv's rows and columns as ticks (red when off a peak)
    and the pick.
  - A click on a profile snaps to a peak, and a click on a position of the csv plot pins its row
    and column there; the other positions follow by order (D-53). Arrow keys move the comb one
    peak. A flip is never chosen silently: the words say "Undecided" and the user flips by hand,
    or the offset map decides once the placement is roughly centred.
  - A right column: the csv positions plot (a page of its own below 700 px of page height) and
    the pages Sites, Refine and Proof.
    - Sites: "Fit the other sites" and the list (offset, rows and columns on a peak, rms).
    - Refine: the refined points over the csv's own with a line between, the mean structure (a
      click names the best point; its centre by default), the positions list worst first with
      "Take in", and the distribution sentence ("96 positions: median 0.1 px, max 0.2; 0 not
      found").
    - Proof (D-51): the check feature from the ranking, Score, the way (turn and flip), the
      offset map, "Use the map's peak" (snaps to the comb) and "Accept this placement".
  - Two lines of words (how the csv's rows and columns sit on the peaks, the pitch, what is
    undecided), then "Use for this csv and care area", Undo, "Leave (Esc)", Cancel, progress, and
    what is stored with the proof.
- Measured on the `placed` fixture (`tests/ui/test_placing.py`): markers 0.000 px from the truth
  with the truth's placement; a pin within 0.23 px on every csv and care area; the other sites'
  offsets within 0.06 px; refined points within 0.13 px (96 positions). 600 markers on a 2048 px
  image: render 32.5 ms, pick 0.04 ms, drag 13.4 ms, site step 26.2 ms (budget 50 ms).
- Added by W8-ui-position-features (decision D-56; `tests/ui/test_placing_approx.py` on the
  `placed_approx` fixture, where the csv is only near the structures):
  - Pixel size field beside Channel: the size and where it comes from (tiff's, near fit, fit,
    auto, typed). A typed size wins; cleared, the automatic one is back. The scale sentence is
    the first of the pin's words and reads as a person reads it ("1,999,760 px/mm").
  - Flip drop-down: the four flips scored at the comb, each with its |r|. A flip is never
    proposed by a feature that cannot tell neighbours apart, nor while the turn is untold; a
    Turn 90 settles the turn and scores the flips again.
  - An ROI belongs to its csv, care area and folder: it goes back to Whole when one of them
    changes, stays across sites, and the words say "ROI w x h px of W x H".
  - Viewer: one colour scale; the die map's title names the site shown and its care area.
  - Measured: grid within 0.105 to 0.270 px of the true centres, scale 0.0000 % off on all six
    csv and care areas, the far row by order within 0.176 px, refined within 0.167 px, wiped
    structures not found, score r +0.82 to +0.83 against a truth of 0.823 to 0.828.
- The Position features page (`tabs/posfeat_page.py`, `posfeat_jobs.py`; fourth page of the tab):
  ROIs drawn on the mean structure (a table of name, x nm, y nm, size, reference), "Differences
  and ratios of every two", "Keep ROI set", "Compute features" with progress and Cancel; refused
  without a proof, and stale words when the ROI set changed. Right: Correlations (image feature,
  against, r, n, chance, above) and Jumps between images, both virtual tables whose cut names
  show whole in the tip. The Model tab lists the image features by kind. Measured: core mean
  against GLR_FSW_L0 r +0.822, above chance.
- Changed by W8-ui-posfeat-rest (qa's lines H1 to H4 and H2b at 1280 x 775 at 125 %, D-55):
  - The Position features page is a band (the mean structure, the ROI controls and the ROI
    table, "Differences and ratios of every two", "Keep ROI set") over the two tables at the
    page's full width, so the Correlations table's first column holds its longest name (531 px;
    it was 98 px beside the ROIs). The cost: 4 table rows show at 1280 x 775 where 8 did.
  - The status bar's message has 467 px (it was 354) and says "Placement stored for csv ...,
    care area ..." whole; `CutLabel` counts its style's side padding.
  - Place page: "Best point (x, y)" is whole (the patch count and "Click the picture to name
    another" are in the picture's tooltip); the mean structure's plot is 389 x 92 px at
    1280 x 775 (it was 389 x 67; 153 px high at 2048 x 1152), its title's words in the tooltip.
  - "Turn 0 ok" beside the Flip drop-down, always there (only enabled or not): one press settles
    an untold turn and scores the four flips again.
  - Long sentences (the flip's reasons, what is stored, the coverage line) are still cut with
    "..." and whole in their tooltip.
- TEM in the Correlations table: built in W9 as "Against TEM" (7.2).

### 7.2 Lines between bars and "Against TEM" (as built, W9 and W10; decision D-57)

Judged at 1920 x 1080 and 2048 x 1152 (the owner: larger screens only).

- **Place page, kind "Lines between bars"** (`tabs/placing_lines.py`). For a csv whose positions
  are thin lines across the gaps between long bars. The user draws two ROIs, one for the x
  projection (the bars and gaps) and one for the y projection (the lines); the y profile is read
  in the gaps only. "Propose" lays the csv on as a rigid comb and says, in words: the counts on
  both sides (a mismatch is said, not bent), the direction per axis and how it was told (spacings,
  the check feature's score beside its chance, the user, or "Cannot tell" with the choice left to
  the user), and whether the columns line up. "Refine" finds the peak top and the geometric centre
  of every line; a segment switches the point in use, without a job, and the sentence says how far
  the two lie apart. ROIs are kept per csv and care area and offered to the other csv of the
  care area ("Use the ROIs of ..."; a dialog copies them to several).
- **Advanced** (closed by default): least match, least height, centre level, x pitch by hand,
  smoothing (0 to 6 px), strip half width. Each field's hint says what it trades. What was used is
  kept with the stored set and said when it differs from the defaults.
- **Position features page, "Against TEM"** (`tabs/posfeat_page.py`). A segment beside
  Correlations and Jumps. Rows: the csv's own features as reference rows, then the image features;
  columns: r against TEM, n (one n: common rows), chance, above chance or not. The page's one
  sentence: "A screen, not a proof ..." (TEM here may be the TEM a model was fitted to). With no
  TEM, no alignment in use or no common row, the reason is said in place of the table.
- Stale words: a changed ROI, point, placement or image makes the lines set and the tables made
  from it stale, said where they are shown; the same state put back makes them hold.

### 7.3 The main tab "Image features" (as built, W11-ui-split; decision D-59)

Sections 7.1 and 7.2 describe pages that now live here: the Images tab keeps the viewer, the
thumbnails, Feature sets and the Extract card (statistics, PCA) and nothing else. "Image
features" is the main tab after Images (`tabs/imgfeat.py`). Judged at 1920 x 1080 and
2048 x 1152.

```
+-- Folders ------------+-- (1) Place > (2) Refine > (3) Proof > (4) Position features > (5) Recipe and batch --+
| LOT10 / W01      90   |  Place: stored for LOT10_W01, LE500 (click to go back)                                 |
| LOT10 / W02      90   |  Refine: 2,268 of 2,280 lines, point in use: peak top                                  |
| ...                   |  +-- the image, markers, the two profiles -----------+-- this step's controls only --+ |
|                       |  |                                                   |                               | |
+-----------------------+  +---------------------------------------------------+-------------------------------+ |
```

- **Left**: the Folders card, the same widget and the same selection as on the Images tab. The
  csv, care area, site and channel chosen are kept across the two tabs and across the steps.
- **The step bar** (`widgets/stepbar.py`) is in the card's head: numbered steps left to right in
  the order of the work, a check on a finished step. A step that cannot be entered yet is shown
  disabled with the reason in its tooltip (no placement stored, no proof). It replaces the page
  buttons and the segment "csv | Sites | Lines | Refine | Proof".
- **Place, Refine and Proof** are one page (`tabs/placing.py` `PlacePage`) that shows the controls
  of the current step only. A finished step is one line of summary above (what was decided, by
  whom or what, the number that mattered); a click goes back to it. The pane's size is fixed.
- In the kind "Lines between bars" the Grid kind's rows of controls are hidden; "Adjust by hand"
  brings them back. The direction is asked once, in the pane: "csv y: Same | Opposite, csv x: Same
  | Opposite". It is one fact per csv and care area, used for every site (contracts 1.7,
  `set_direction`): the images are always taken the same way, and that way need not be the
  csv's own.
- **One shown name per channel**, from one function, everywhere: internal is "BSE", topo<N> is
  "SE <N>", sumExternal is "SumEx". The stored names do not change.
- **SumEx at the scan.** The registry's scan job passes `sum_external=True`; its progress says
  so and its warnings are shown. Every page reads a site's image through
  `Workspace.image_file` (`semlab/ui/siteimage.py`), one site at a time; a SumEx file that is
  missing is a sentence, never a computation on the Tk thread.
- Conclusions (the direction and how it was told, the counts, a refusal) are in the normal text
  colour; only explanations are gray. Tables size their columns once, by content.
- Layout does not move with data or with a change of step (D-55; `tests/ui/test_layout_stable.py`
  covers this tab). Tests: `tests/ui/test_imgfeat.py`, `test_placing.py`, `test_placing_lines.py`,
  `test_lines_rest.py`, `test_lazy_images.py`. Captures:
  `docs/crew/roles/builder-ui/captures/W11-split/`.

### 7.4 Step 5 "Recipe and batch" (as built, W11-ui-recipe; decision D-58)

`tabs/recipe_page.py`; the Folders column is hidden on this step. Wireframe:
`docs/wireframes/recipe/round-1`.

- **Left**: the recipes of the care area (name, date, the csv it came from, a short digest, used
  by n models and n tables) with "Keep as recipe..." (from the csv of the other steps), Rename
  and Delete (off while a model or a stored table uses it, the reason in its tooltip); what the
  recipe holds and what it does not; "Run a recipe on csv" (the recipe, "Choose csv...", two
  switches: leave out the csv that already hold the recipe's features, and only csv of the same
  care area; Run and Cancel).
- **Right**: the progress line; one row per csv (state, sites done / skipped, score and chance,
  lines found of asked, the worst site, seconds, the reason when refused) with "Open on Place
  page" and "Run refused csv again"; under it the skipped sites of the chosen csv with their
  reasons. A double click opens the csv, or the site, on the Place step.
- A run is a chain of jobs, one csv after another: the plan (thread), then per csv prepare
  (thread: the recipe put on the csv, the sites' readers made), `semlab.ml.apply_to_csv` (the
  process pool) and store (thread). Cancel stops the csv running and marks the rest cancelled; a
  csv being stored is stored whole. A csv is refused with its reason (other care area, another
  bit depth, another image size, direction not told, proof not above chance); a site that fails
  its own gate is skipped and the csv goes on.
- Nothing changes size when a run starts or a row arrives. Tests: `tests/ui/test_recipe.py`.

### 7.5 Saving a profile, and "Against TEM" under the Rows condition (as built, W13 and W14; decision D-61)

- **The point in use is marked** on the Refine step: on the image and on both profiles, the
  point in use, the other point and a line not found each have their own mark. The line beside
  the buttons reads "peak top (default)" or "centre (chosen by you)". The segment is
  "Peak top | Centre" (the full words are in the tooltip).
- **"Save profile..."** (Refine step; `semlab/ui/profile_save.py`, `tabs/placing_save.py`,
  `widgets/profilesave.py`): one site or every site, as a job that can be cancelled; the PNG is
  rendered by `Chart.render_image` and encoded off the Tk thread. It writes
  `positions_<csv>_<care area>.csv` (one row a line: the csv's pixel, the level-2 point, peak top,
  centre, found or not), `profile_<csv>_<care area>_site<N>_<x|y>.csv` (`position`, `raw`,
  `smoothed`, `read_on`) and the same name `.png` (2400 x 800, title, units, the legend outside
  the plot), and on request `image_..._site<N>.png` with the marks. In the PNG the point in use is
  a filled dot, the other point a hollow ring, a line not found a cross; the curve the peaks are
  read on (`semlab.ml.read_curve`, column `read_on`) is a thin grey line on its own right axis.
  The level-2 columns are read from the store when no live result is at hand (schema 17), so
  they are filled after a reopen; a set stored before schema 17 leaves them blank.
- **"Against TEM" obeys the data scope's Rows condition** (owner, 2026-12-20). The head line says
  the condition and the one n ("Rows: SITE = 1; n = 30 positions with TEM", or "Rows: all rows of
  the care area; n = ..."); a condition that keeps no row is the data layer's own sentence. The
  table is built again when the condition changes.
- Tests: `tests/ui/test_profile_save.py`, `test_lines_rest.py`, `test_imgfeat.py`. Captures:
  `docs/crew/roles/builder-ui/captures/W13-profile-export/` and `W14-follow-ups/`.
- Known: with a condition that keeps no row the empty table still says "Choose a TEM in the data
  scope"; the legend swatch of the read-on curve is thicker than its line; nothing here was run on real images.

### 7.6 After the owner's test of 2026-12-21 (as built, W15; brief `docs/briefs/W15-owner-test-findings.md`)

- Place, Refine and Proof are one page: a step among them reads nothing again. The profiles on screen are the raw
  means of the pixels they say they read, over the ROIs, polarities and arguments in force, whatever the order the
  page got them in; a ROI drawn and not yet stored stays in force across a step change. The line under the views
  names the rows read ("the mean of 500 gap columns, rows 100 to 700 of 825"). Coming back from Position features or
  Recipe reads the stored placements again (the care area and the site are kept).
- The contrast range slider changes the picture only: Place 1 - 99 % by default (a double click resets it), Position
  features (the mean structure's picture) 0 - 100 %; the stretch runs in a thread job; the choice stays across sites
  and is kept in the settings.
- Registry: an image folder's details carry its csv (the Folders pane's choices and job), and its rows say "-> csv";
  both places follow one another.
- "Large view..." (Place page): a window of its own with the image, the y projection beside it and the x projection
  under it (at least 240 px thick, value axes), following the page; one at a time; never to the foreground in tests.
- Place page, the positions (parts A and G): a picker "Positions of" listing the structure features with their grid
  ("GLR_FSW_L0  30 x 20") and a check box "Leave out rows / columns of one point" (on by default); under the
  position plot one sentence: how many points were left out (drawn faint), and "fit again" when what is stored was
  made under another choice. Every read of the Place, Position features, profile-save and recipe jobs takes the
  same two keywords. The choice is kept before any store; viewing alone keeps nothing.
- Lines kind, the counts (part F): more lines or gaps found than the csv asks is no refusal. Found lines and gaps
  are drawn on the image and on both projections in three looks: used (green, solid), left out by the user (pink,
  dashed), found but not used (orange, thin). A click leaves one out or takes it back; four arrows shift the comb;
  "Use anyway" goes on when fewer were found than asked. The say is kept with the ROIs and cleared when the
  polarity changes.
- The profiles (part I, the owner: "they all look too rough"): the small ones on the page and the Large view's are
  one drawing, a Pillow picture at 3x reduced - an antialiased curve, the minimum and maximum per screen pixel when
  there are more samples than pixels, a baseline and light grid, the range outside the ROI shaded, the found peaks
  marked in the three looks of the image, numbers at the value ticks in the Large view and the minimum and maximum
  on the small ones. Marks sit within 0.4 px of the image's rows at every zoom and pan. Measured at the Large view's
  size on a 2000-sample profile: x 13.7 ms median, 19.8 ms at worst; y 7.3 and 8.7 ms (budget: median under 25,
  worst under 50); a burst draws a cheaper preview first.
- The found lines are short ticks at the image's two edges and marks on the projections; the "Lines" check box (off
  by default, part K) draws them across the whole image and the profiles. A click works on a tick or a mark always,
  and anywhere along a line when they are drawn. The Large view follows the control.
- The csv positions plot is at least 300 px high and at least a third of the right column at 1920x1080 (part K;
  519 x 305 as built): the picker and the "Leave out lone points" check box are one row under it (two in a narrow
  column), the sentence row under it is gone (its words are in the check box's tip and under the image), the
  direction sentence is the tip of its row, and in a wide window the columns' words take two lines instead of three.
- Every list in a left pane has a horizontal scroll bar always shown and columns as wide as their content, inside a
  host sealed to the pane's width so the pane does not grow (part H): Registry Sources, Features, Alignment's
  feature list, Model's training dies and features pool, Images and Image features Folders, the Recipes table and
  the Models list. Shift and the wheel scrolls it. Registry Sources no longer cuts a path in the middle.
- After the owner opened the app (W15 rounds 5 and 6; brief parts L, M, N, O):
  - Nothing is drawn over the image unless the "Lines" control is on, the edge ticks included (the owner: "remove
    the lines altogether"); the profiles always take clicks, which is where the peaks are. With it on, measured
    lines and gaps are solid and grid-placed ones dashed blue.
  - The arrows, the start and the count re-lay the comb at once (`semlab.ml.relay_lines` in a thread job) instead
    of proposing again; a change of direction still searches. Each axis has a start and a count entry beside its
    arrows, and the words say which is which: an arrow is relative to each site's own proposal, the start holds on
    every site, so the start is the handle when fewer lines were found than the csv has rows.
  - A row or column with no line or gap is placed by the grid: the counts sentence says "N by the grid" and names
    them, and the page goes on with `positioned_all`, not `placed_all`.
  - The "Check" picker is "Direction by" (the owner asked what it was for), its tip holding the score sentence.
  - The pixel readout under the cursor says the file's own value with the display value after it, "value 37774
    (display 255)" (one number when they are equal): the viewer is handed the contrast-stretched copy, so before
    W15 it read 255 for everything at or above the upper percentile. Place page, Images viewer and Large view.
  - Every table of the app has the horizontal bar now, not only the left panes: the Registry's Collections table,
    the Place page's sites and positions trees, the Position features ROI tree, the Images saved sets and seven
    dialog trees. Not tables, so not covered: the TEM datasets card, two Listboxes and the failed-job Text.
  - The start, the tooth it sits on and the count are kept with the csv's ROIs and ride the recipe
    (`semlab.data.rois.SAY_KEYS`, ten keys): closing and reopening a csv gives the hand-set comb back, and a
    recipe run places the lines the same way. The UI holds no list of its own; it reads the store's when asked.
  - Known: nobody has closed and reopened a workspace in the running app to see the comb return; the proof is by
    test. At 1280x775 the pane still clips the direction row.
- Known: `tests.ui.test_app.StallUnderLoadTest` (switching tabs while jobs run) reads p99 65 to 100 ms against a
  50 ms budget and one reading of 110.3 failed the outlier rule in a check; measured over 7 runs each, the tree
  before W15's drawing reads the same, so W15 is not its cause (the old `W4-ui-stall`, which read 63 to 77 ms
  when it was last looked at: the baseline has drifted). Not tested: the "N runs fit equally" sentence, the say
  reaching the recipe through a whole recipe run. Nothing of this section is proved on real images; 2048x1152 and
  1280x775 were checked by numbers only, nobody looked at them; the suite takes about 1190 s.

### 7.7 What is not built on these pages

- 16-bit images have been computed on but nobody has looked at one in the viewer.
- The Place page's own line for a missing SumEx file has not been walked in the window.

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
- The table has a **Level** column (STR / DIE) and the cross-level R2 beside the R2; the two
  experiments of one Compare run are shown as neighbours and "Compare" on either opens the four-way
  table.
- **Predict** (decision D-12), a seventh detail page and the button **Predict with this model**:
  applies the stored final model to a SEM csv of the project, to the dies without TEM as well.

  ```
  SEM dataset [LOT02_grid v]  Care area [LE500 v]   Predict (o) per die  ( ) along the TEM series  ( ) whole die
  +-- wafer map of predicted TEM (per die) --------+-- die (3,-1): predicted along Row 7 --------------+
  |  dies with TEM ringed; hover: predicted,       |  line: predicted per structure; dots: TEM where   |
  |  TEM where known, residual                     |  it exists; or the die map coloured by prediction |
  +------------------------------------------------+---------------------------------------------------+
  | 50 dies, 1,000 rows   3 features imputed in 0 rows   2 dies with TEM: RMSE 0.39    [Export csv]    |
  ```
  - **per die**: a STR model's die value is the mean of its predictions along the TEM series; a DIE
    model predicts the die row directly (`build_die_table`).
  - **along the TEM series** / **whole die**: `build_predict_table(positions="series" | "all")`; a DIE
    model is applied to these structure rows as it is, and the page says so ("a die-level model
    applied to structure rows").
  - The alignment used is the one the target csv resolves to (project by default); a csv with no
    alignment for the model's features can still be predicted per die by a DIE model with "whole die"
    features, and the page says what is missing otherwise.
  - Says, never hides: how many feature values lie outside the range the model was trained on, how
    many were imputed, and a feature the csv does not have (the model cannot be applied; named).
  - Where the target csv has TEM, the prediction is scored against it on the spot. This is not
    validation when those dies were in the training data, and the line says which it is.
  - **The target is any SEM data of the project (decision D-25)**: a collection or one csv, the
    wafers the model was trained on and the ones it never saw. A list of the target's wafers stands
    left of the map: wafer, `trained (3 of 50 dies)` or `unseen`, dies, the share of feature values
    outside the training range (amber above 5 %). The map shows the selected wafer; training dies
    are ringed, and the hover says `training die`, `other die of a training wafer` or
    `unseen wafer`. The export has the columns `SOURCE` and `SEEN` (`train`, `wafer`, `new`), and
    the score line is split the same way: "unseen wafers with TEM: RMSE 0.44 (2 dies); training
    dies: RMSE 0.31 (not validation)".
  - **Export csv**: the key columns, `ROW`, `COL`, `STRUCTURE`, `TEM` where known, `TEM_PRED`.
    Replaced by the next point.
  - **The inference output (decision D-28; the owner: "all the columns of the original csv that
    have nothing to do with features, with their predictions and the ground truth, if that die has
    TEM").** Predict has a third pane, **Output**, and it is what **Save output...** writes:
    - a table (VirtualTable) with one row per row of the original csv in the model's care area:
      every non-feature column of the file under its own header, then `TEM_PRED`, `TEM_PRED_DIE`,
      `TEM`, `TEM_DIE`, `RESIDUAL`, `RESIDUAL_DIE`, `STRUCTURE`, `ORD`, `ROW`, `COL`, `HAS_TEM`,
      `SEEN`, `SOURCE`, `MODEL`, `LEVEL` (`semlab.data.inference_output`). The added columns are
      tinted so they are told from the file's own at a glance; sorting and a filter "only dies with
      TEM" / "only unseen wafers" work on the table without recomputing.
    - **Save output...**: a folder; "one file per csv" (default, `<csv name>_pred.csv`) or "one
      file"; a progress bar per file and Cancel. The toast names the folder and opens it on click.
    - The summary line counts what was written: "8 csv, 240,000 rows, 400 dies; 21 dies with TEM
      (ground truth filled); 3 unseen wafers".
    - The whole-die prediction (`positions="all"`) is what fills `TEM_PRED` on every row; "per die"
      and "along the TEM series" above are views of the same output, not other computations.
  - Computed as a thread job with the page's key (30,000 rows: under 3 s); nothing is stored.
- **Export**: the selected experiments as one JSON file per experiment plus its predictions csv, into a
  folder the user picks. **Delete** asks once, naming the experiments.
- Empty state: "No experiments yet. Run a model in the Model tab; every run is recorded here."

## 8b. Models (decision D-26)

Purpose: the models the user chose to keep. The owner: "a trained model also needs a model history
and a model registry, and the complete formula, model to feature coefficients, that can be copied
directly." Experiments is every run; Models is the short list that is used, with its versions. It is
the seventh tab, after Experiments.

```
+-- Models -----------------------+-- cd_top  v3  in use ---------------------------------------------+
| [ filter... ]                   | [Formula] [Coefficients] [Versions] [History] [Predict]           |
| cd_top      v3 in use  RMSE .41 +-------------------------------------------------------------------+
| cd_top_die  v1 candidate   .58  | TEM = 12.3456                                      [Copy formula v]|
| sidewall    v2 archived    .77  |       + 0.123456 * GLR_FSW_L0                      Text | Excel |  |
|                                 |       - 0.045600 * GLR_BSW_L0                      Python | Std    |
| [Rename] [Delete]               |       + 0.008120 * GLR_TOP_L1                      [x] full        |
|                                 |                                                       precision    |
|                                 | STR level, ridge alpha 3.16, 3 features. LOWO RMSE 0.41 (6 wafers,|
|                                 | 21 dies). A missing feature is replaced by its training median.   |
+---------------------------------+-------------------------------------------------------------------+
```
- **Registering** is done where the run is: Experiments has **Register model...** on a selected
  run (and the Model tab offers it in the toast of a finished run): a dialog with "New model
  [name]" or "New version of [existing v]", a note, and "Put in use now". Nothing is registered by
  itself.
- **Models card** (left): one row per name: the version in use (else the latest), its stage as a
  coloured word, its RMSE. Rename, Delete (asks once, naming the versions; a version in use is named
  as such).
- **Formula** (the first page, because it is what the owner asked to copy):
  - The formula of the selected version in a monospaced, selectable text box, one term per line,
    numbers aligned, exactly what **Copy formula** puts on the clipboard. The style switch (Text,
    Excel, Python, Standardised) changes the box and the copy together; "full precision" (ticked)
    writes every number so that it reads back exactly, unticked writes 6 significant digits for
    reading. Ctrl+C in the box copies the selection; the button copies all.
  - "Copy with notes" adds the comment lines (name, version, alpha, the value used for a missing
    feature, the trained range of each feature, the training wafers and dies).
  - "Names as in [csv v]" writes the features with a csv's own column names when the project's
    name map renamed them.
  - **Check** applies the copied text to the training table and shows the largest difference from
    the model's own prediction (it must read 0 at full precision), so the user can trust the paste.
  - A model with no formula (not linear) greys the page with the reason.
- **Coefficients**: the table `coefficient_table` (feature, coefficient, standardised coefficient,
  value for a missing feature, trained minimum and maximum) with **Copy table** (tab-separated, with
  the header, for a spreadsheet) and **Save csv**; beside it the bar chart of the standardised
  coefficients.
- **Versions**: the versions of the name, newest first: version, stage, date, level, validation,
  features, wafers, dies, R2, RMSE, note; a line chart of RMSE over the versions. **Put in use**
  (the previous one in use becomes archived, said in the confirm line), **Archive**, **Compare with
  previous** or with any other selected version: features added and removed, each coefficient
  before and after, wafers added and removed, each metric before and after (`ModelRegistry.diff`).
  "Open experiment" goes to the run it came from, greyed when that run was deleted.
- **History**: the append-only list of what happened to this model (registered, put in use,
  archived, note changed, renamed, exported), newest first, with its date; "All models" shows the
  project's whole history, deleted models included. It cannot be edited.
- **Predict**: the page described under Experiments, with this version as the model. The context
  bar's SEM data is the default target.
- **Export** (a button of the header): a folder with `model.json`, `formula.txt` and
  `coefficients.csv`.
- Elsewhere: the Experiments table gains a column **Model** (`cd_top v3` when the run is a
  registered version); Predict in Experiments offers "Model: [this run | a registered model v]".
- Every section is a card (D-24). Lists and tables are read in thread jobs; copying is immediate.
- Empty state: "No model is registered yet. Select a run in Experiments and choose Register model."

## 9. Latency budgets

Measured on the development machine with the `real` fixtures (the owner's scale: 600 structures per
die, 50 dies, up to 30,000 modelling rows) unless a line says `large`. How each is measured is in
`acceptance.md`. A number measured on a smaller table does not count.

What 600 structures per die asks of the widgets:

- The position diagram draws 600 points with their row and column guides. Guide labels and structure
  labels are thinned so they never overlap (the first, the last and every k-th, more as the user zooms
  in); hover names any point.
- "Across structures" has up to 600 positions on its x axis: tick labels are thinned the same way, and
  50 dies of 600 points each (30,000 points) draw as thin lines within the chart budget.
- The TEM editor and the TEM mapping dialog must work with 600 structure columns: the grid virtualises
  its columns as well as its rows, and the mapping dialog lists structures in a searchable list with
  "select all" and range selection instead of one checkbox row per structure on screen.
- The parity plot and the Features scatter hold up to 30,000 points and so draw as a raster.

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
| Position diagram of one die, 600 points with guides | under 100 ms |
| Across structures, 50 dies of 600 positions | under 150 ms |
| Alignment search, one feature, 600 positions per die, all dies with TEM (`grid_row`, `line_part`) | result on screen under 500 ms |
| Alignment search, worst case (`line_full`: 600 against 600, 50 dies) | under 2 s, window responsive throughout |
| Building the modelling table of 30,000 rows | under 3 s, window responsive throughout |
| Loading a 200,000-row csv (`large`) | first time under 5 s, from the cache under 1 s, window responsive throughout |
| Scanning a folder of 5,000 files | window responsive throughout, first rows listed within 1 s |
| Validation on `line_full` (30,000 rows by 12 features), LODO and LOWO, auto selection | under 30 s, window responsive throughout |
| The same with 40 features (image features joined) | under 90 s, window responsive throughout |

How a miss is judged (the owner, 2026-12-17; decision D-54): "if a delay has not reached the median
+- 5 standard deviations, there is no need to work on it for now; do the features first". The
numbers above stay the targets. A reading over its budget on a quiet machine is **noted** (printed
as a BUDGET line with every check) and fails nothing while it lies inside the median + 5 standard
deviations of that measurement's own quiet readings; beyond that it is an outlier and fails its
test (`tests/_timing.py`, `judge_reading`; the readings are kept per machine in
`.budget_history.json`, at least 5 before anything is judged). A reading on a loaded machine is
"not shown", as before.

The loop that keeps this true: `after(15)` calls `JobManager.poll(budget_ms=8)`. Anything a callback
must draw that would take longer than a frame is cut into slices over several `after` calls (rows of a
table, thumbnails of a grid, small multiples).

How a tab is switched (as built, W7-ui-fit-and-radius). Tk 8.6 on Windows spends about 0.47 ms per
mapped descendant every time a notebook pane is mapped again (Alignment: 70 widgets, about 35 ms
before any paint). So the notebook's panes are empty and the tab frames sit in a stack placed over
them (`App.tab_stack`): a shown tab is raised, not mapped again. Hidden frames keep their size;
`park_hidden_tabs()` unmaps them on a plot or interface size change so they redraw when shown;
`App.shows(widget)` answers "is it on screen" where `winfo_viewable` did; keyboard focus is kept
out of hidden tabs; the bus publishes `tab_shown`. Measured, select and idle per switch: Features
22 to 7 ms, Alignment 36 to 9 ms, Model 17 to 9 ms; the switch during a Model run (LatencyTest),
median 53 to about 19 ms. Whether the stack costs stall time under real jobs is not judged yet:
every reading was taken on a loaded machine (W7-qa-stall-ab).

## 10. Command line

`python -m semlab [--workspace <folder>] [--stall-report]`. `--stall-report` runs a `StallMonitor` for
the whole session and prints its report on exit.
