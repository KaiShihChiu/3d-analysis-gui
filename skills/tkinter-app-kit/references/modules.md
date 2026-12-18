# Modules, variants and blocks

What the kit holds and when to use which. Read it before choosing a widget, and before writing a
new one: most of what a tab needs is here, and each piece exists because the hand-made version
went wrong in a way that is written at the top of its file.

Contents

1. How the pieces stack
2. Choosing: what do you need to show?
3. Modules (`tkkit.widgets`) and their variants
4. Blocks (`tkkit.blocks`): whole views
5. The shell and a tab
6. Runtime (`tkkit.runtime`): leaving the Tk thread and coming back
7. Dialogs
8. What every module promises
9. Writing a new module or variant
10. The gallery
11. Patterns (`tkkit.core`, pure Python): a settings fingerprint, a batch result
12. Places kept for what is not a module yet

## 1. How the pieces stack

```
AppShell                      the window: menu, ContextBar, tab stack, StatusBar, job loop
└── TabBase                   one tab: built once, draws only when shown
    └── blocks                whole views with every state's room reserved
        │                     FilterTablePanel, ChartPanel, FormRunPanel, MasterDetailPanel, ResultPages,
        │                     SteppedPanel, BatchPanel
        └── modules           one job each: Card, Slot, FixedLabel, VirtualTable, Segmented, StepBar, ImageView, BatchTable, ...
            └── theme         tokens: P(), S(), FONT, COLOR, SPACE, SIZE
```

Build a tab from blocks. Reach for a module when a block does not fit. Reach for plain ttk when
no module fits, and then follow section 8 by hand.

## 2. Choosing: what do you need to show?

| you need | use | not |
|---|---|---|
| a titled section | `Card` | a `LabelFrame` (its title cannot be cut, and it has no place for "Updating...") |
| a text that comes from data | `FixedLabel` | a `Label` (it asks for the width of its text) |
| a message that comes and goes | `Slot`, or `Card.notice()` | `grid()` / `grid_remove()` (everything below moves) |
| "nothing here yet" | `EmptyState` over the built panel | a label instead of the panel (two sizes) |
| rows, any number | `VirtualTable` | `ttk.Treeview` above a few thousand rows; a widget per row ever |
| a list to pick from, with a filter | `SearchList` | a `Listbox` that grows with its items |
| two to six exclusive choices | `Segmented` | radio buttons in shared grid columns |
| a form line with its error text | `FormRow` | an error label gridded under the field |
| progress of one run | `ProgressSlot` | a progress bar that is gridded when work starts |
| progress of all jobs | `StatusBar` with its `JobIndicator` | one bar per tab |
| a note that something finished | `StatusBar.note()` (a `Toast` in a slot) | a pop-up over the content; a message box |
| the whole text of something cut | `Tooltip`, and `ellipsize()` for the cut | letting the window clip it |
| more content than the height | `ScrollFrame` | a canvas + scrollbar that shows and hides |
| two resizable panes | `Splitter` | a bare `Panedwindow` (its sash drifts) |
| the choices every tab obeys | `ContextBar` | a combobox per tab |
| a sentence with a count or a value | `tkkit.widgets.words` | string formatting in the tab |
| a table with filter and count | `FilterTablePanel` | |
| a chart with options and a caption | `ChartPanel` | |
| inputs, a Run button, progress, a result | `FormRunPanel` | |
| a list and the details of the chosen one | `MasterDetailPanel` | |
| several result views in one area | `ResultPages` | a nested notebook |
| a sequence of work, the steps in order | `StepBar` (the bar) and `StepPane` (one step's controls at a time) | one page with every step's controls at once |
| an image as the main object, with marks | `ImageView` | a canvas item per pixel or per mark; marks in screen pixels |
| the end of every item of a batch | `BatchTable` (on `tkkit.core.batch`) | a log line that says "done" |
| a sequence of steps around one main object | `SteppedPanel` | |
| inputs, Run, Cancel, progress and a table of what happened to each item | `BatchPanel` | |
| a question, a file choice, a settings window | `Dialogs` | `tkinter.messagebox` / `filedialog` called directly |

## 3. Modules (`tkkit.widgets`) and their variants

Each is one class in its own file, takes `parent` first, lists its variants in `VARIANTS`, and
has `test_state()`.

### Card

A section: a title line, a body, a notice slot. The title, the busy words and the notice each
have a place from the start, so none of them changes the card's size.

| variant | what |
|---|---|
| `plain` | title line and body |
| `busy` | as plain; `busy("Reading...")` writes in the title line, or as a thin line when there is no title |
| `notice` | a notice slot of `notice_lines` lines under the title line |
| `collapsible` | the title line folds the body; the card's room in a `ScrollFrame` changes, so tell it with `watch()` |

```python
card = Card(parent, "Sources", variant="notice", actions=[("Add...", self.add)])
ttk.Label(card.body, text="...")                 # white without being told
card.set_title("Sources: 1,204 files in 37 folders")     # cut with an ellipsis, never wider
card.busy("Reading...");  card.idle()
card.notice("3 files could not be read", kind="warn", actions=[("Show", self.show_skipped)])
```

`busy(text, who=...)` and `idle(who=...)` count by name, so two jobs on one card do not clear
each other's mark. `title_chars` fixes the title's room; `size=(w, h)` fixes the card's.

### Slot

A fixed-size place where a text or a child appears and disappears.

| variant | what |
|---|---|
| `text` | one line: `Slot(parent, lines=1, width_chars=30)` |
| `lines` | several lines, wrapped, the last one cut |
| `child` | a widget made with the slot as its parent, placed over the slot: `slot.show(bar)` |

`show(content, kind=..., tip=..., tail=...)`, `clear()`. The slot asks for its room when made
and never again.

`tail=` is for words that end a text and must stay whole, such as "   (click for all)": when
the room is short the text before them is cut and the tail stays. The tooltip and `text` hold
the text and its tail. It works in a slot of one line only; in a slot of more lines, and where
the tail alone has no room, the tail is cut like any text.

### FixedLabel

A label with a room in characters. `set(text)` cuts what does not fit and puts the whole text in
the tooltip.

| variant (`where=`) | cut | for |
|---|---|---|
| `end` | "a_very_long_measurem…" | names, sentences |
| `middle` | "C:/da…result.csv" | paths, file names: both ends matter |
| `words` | after the last whole word | sentences that must not end mid-word |

`lines=2` for two lines. With `sticky="ew"` it uses the room the layout gives and still never
asks for more than `width_chars`.

### EmptyState

Lies over a panel that is already built as it will be when loaded.

| variant | what |
|---|---|
| `plain` | a sentence and an optional detail line |
| `action` | with one button: the one thing to do first |
| `error` | in the error colour: what failed, what to do |

`show(text, detail, kind)`, `hide()`. Two lines of text at most; longer is cut.

### VirtualTable

Draws only the rows on screen; any number of rows. Height in rows, column widths in characters
and the scrollbars' room are fixed when it is made.

| variant | what |
|---|---|
| `plain` | rows, scrolling, copy |
| `sortable` | a click on a header sorts (in a job above the cells limit, below; the header shows the direction) |
| `selectable` | sortable, plus a selection with Shift and Ctrl, a cursor, `on_select`, `on_activate` |

```python
table = VirtualTable(parent, [Column("name", "Name", 24), Column("value", "Value", 10, anchor="e")],
                     variant="sortable", jobs=shell.jobs, height_rows=12)
table.set_rows(rows)        # tuples or a ColumnSource; nothing moves, no column is fitted
table.fit_columns()         # only when the application asks: once, after the first load
```

`Column(key, title, width_chars, anchor, fmt, min_chars, cut, tip, color)`. `set_filter(text)`,
`sort_by(key)`, `select(rows)`, `see(row)`, `copy_selection()`, `counts()` (shown, total),
`set_busy(text)`, `set_empty_text(text)`. A `ColumnSource` feeds columns (numpy arrays) without
making a tuple per row. Never call `fit_columns()` from the path that fills the table: columns
that follow every fill are a layout that moves with the data (the scan flags it).

Other columns:

| call | what |
|---|---|
| `set_table(columns, rows)` | other columns and their rows in one step. Nothing is painted between the two, so no row is shown against columns it was not made for. Each new column takes its width from `width_chars`; the sort is dropped, a job of the old rows is cancelled, the filter stays and is applied, the selection is cleared. The table's own size stays |
| `set_columns(columns)` | other columns for the rows on hand. Rows that hold a cell for every new column stay; rows that are too narrow are emptied, never painted. Use it alone only when the cells still mean the columns |

`VirtualTable(..., min_rows=N)`: a window that gives the table less height than it asks for takes the
room from the widgets beside it first; the rows' row never gets below N rows (the main table of a tab asks
for its floor, and a test says so: `layout.assert_rows_visible`). `hscroll=False`: no horizontal bar and no
room for one, for a table whose last column takes the width the others leave.

What runs on the Tk thread, and what goes to a job. The cost follows the cells read, not the
rows: a filter reads every cell (rows x columns), a sort one column, a copy every cell of the
rows copied.

| | |
|---|---|
| the limit | `SYNC_CELLS` = 10,000 cells; per table `VirtualTable(..., sync_cells=n)` or `table.sync_cells = n` |
| counted | filter: rows x columns. Sort: rows x `SORT_ROW_CELLS` (4). Copy: the cells copied |
| up to the limit | done in the call, on the Tk thread |
| above it | a thread job of `jobs` under the table's own key (the latest request wins); the old rows stay on screen. A table without `jobs` does all of it in the call |
| measured (Python 3.8, one machine) | a filter reads about 2,800 cells a millisecond on names and whole numbers and 4,400 on fractions; a sort takes 1,000 to 2,000 rows a millisecond |
| so 10,000 cells are | at most about 4 ms: 294 rows of 34 columns, 2,500 rows of 4, or a sort of 2,500 rows. With its repaint the call measured about 6 ms (median of 7) |

A limit in rows was wrong for a wide table: 19,999 rows of 34 columns are 680,000 cells, at
the rate above some 240 ms on the Tk thread. `SYNC_ROWS` (20,000) is still there, for another
thing: above it a sort uses numpy.

Whole rows only. The table draws as many rows as fit whole inside the body's border
(`rows_box()`: x, y, width, height of that area, also `test_state()["rows_box"]`). No row is
cut by the horizontal scrollbar or the bottom edge; a strip lower than a row stays blank. The
header ends where the rows end, at the same inset. `cell_box()` and the row under a click
follow the same area.

### SearchList

A filter field over a list of fixed rows and width.

| variant | what |
|---|---|
| `plain` | one current item (`on_current`) |
| `checkable` | a check per item (`on_checked`), check all visible, check a range |

`set_items([(key, text), (key, text, extra)], keep_state=True)`. An `extra` column
(`extra_title`, `extra_chars`) holds a short second value. Typing filters, debounced 120 ms.

### Segmented

Exclusive choices as a row of buttons, measured against the width it really gets.

| variant | what |
|---|---|
| `row` | one row; labels are cut when the row is too narrow |
| `wrap` | room for `rows` rows from the start; buttons wrap into them |

`Segmented(parent, [(value, label), ...], on_change=...)`, `set(value)`, `set_enabled(value, on)`.

### FormRow

A label of fixed width, a control, and a message slot that exists from the start.

| variant (`kind=`) | control |
|---|---|
| `entry` | an entry |
| `combo` | a combobox with `values` |
| `check` | a check box |
| `custom` | the widget given as `control=` |

`get()`, `set(value)`, `set_message(text, kind="error")`, `clear_message()`. `message="right"`
puts the message beside the control, `"below"` on a reserved second line.

### ProgressSlot

The room of a progress bar, taken from the start.

| variant | what |
|---|---|
| `bar` | the bar alone |
| `text` | words alone ("40 of 100 files") |
| `bar+text` | both |

`start(text)` (to and fro until a fraction is known), `set(fraction, text)`, `stop(text)`.

### StatusBar, JobIndicator, JobPopover, Toast

`StatusBar(root, jobs, ...)`: a message that takes the width left and is cut with an ellipsis, a
note slot of `note_chars`, and the job indicator, each with a fixed place.

| variant | what |
|---|---|
| `plain` | message and note |
| `with jobs` | plus `JobIndicator` ("2 jobs", a bar, a button) and the `JobPopover` (a list of fixed rows with Cancel and Details) |

`set_message(text, kind, details=lines, title=...)` (details open in a window that can be copied
from), `note(text, kind, action_text, action, ms)`. **The kind belongs to the sentence.** A neutral
sentence ("4 images in wafer_07") is `info`, drawn in the text colour; `warn` and `error` keep their
colours. A trial drew "4 images in <folder>" in the warning colour because the tab passed
`"warn" if listing.refused else "info"` for a sentence that did not mention what was refused: the
kind was chosen at the call site from a data condition, not from the text. Build both together in
the words module with `tkkit.widgets.words.status(sentence, *problems)`, which returns `(text, kind)`
(`info` with no problem; with problems they are part of the text and the kind is `warn`), and pass
the pair whole: `set_status(words.loaded(store))`, `self.status(words.status(...))`. A pair and a
separate kind together raise `ValueError`; with no kind a plain sentence is `info`. A message with more than one line of details
ends in the hint "   (click for all)" (`MORE_HINT`). The hint stays whole: where the room is
short the message is cut before it (it is the slot's `tail=`), and the tooltip holds the whole
text. The indicator's variants are its three
looks: `idle`, `determinate`, `indeterminate`. A `Toast` is the note itself; use one directly
only on a `Slot` of your own.

### ContextBar

A row of labelled controls of fixed widths.

| variant | what |
|---|---|
| `choices` | comboboxes: `Field(key, label, width_chars=...)` |
| `choices and fields` | also `Field(key, label, kind="text")` |
| `with hint` | a hint text at the right in `hint_chars` |

`set_options(key, options)`, `set(key, value)`, `get(key)`, `values()`, `set_enabled(key, on)`,
`set_hint(text, kind)`. Loading the choices never changes a width; a long choice is cut in the
field and whole in the drop-down and the tooltip.

### ScrollFrame

A scrolled column whose width never depends on its scrollbar (a bar that shows and hides can
make the content wrap and unwrap for ever).

| variant | what |
|---|---|
| `fits` | content shorter than the frame: the bar's room is there, empty |
| `scrolls` | content taller: the bar is shown in that room |

Fill `column.inner`. `watch(widget)` for a part that opens or folds, `see(widget)`,
`bind_wheel(widget)`.

### Splitter

A paned window whose sash stays where the user put it.

| variant | what |
|---|---|
| `horizontal` | panes side by side |
| `vertical` | panes above each other |

`Splitter(parent, name="main", settings=settings, default=(0.3,))`, `add(child, weight)`. Sash
places are fractions, applied when the splitter first has a size, kept across resizes, and stored
under `name` when `settings` is given.

### Tooltip, ellipsize, wrap_lines

`ellipsize(text, font, width_px, where="end" | "middle" | "words")` cuts at a measured place;
`wrap_lines(text, font, width_px, lines)` gives at most that many lines. `Tooltip(widget, text)`
or `Tooltip(widget, lambda event: text)` for a text that depends on where the pointer is (a
table cell). Every module that cuts a text uses these; a tab that cuts one by slicing a string
is wrong on the next font.

### StepBar, StepPane

A sequence of work as numbered steps, and one step's controls at a time. **Use it when** a flow has
three or more steps whose controls would otherwise stand on one page (the incident: 45 controls for
five steps, the image a fifth of the window, `layout-rules.md` rule 1).

| variant | what |
|---|---|
| `StepBar` `labelled` | a circle with the number and the label, a connector between two steps |
| `StepBar` `compact` | circles only; the label is in the tooltip |
| `StepPane` `stack` | a line per step (what a finished step made, a click goes back), the heading of the step shown, and a stack of pages of one fixed size |

States of a step: `current` (bold, filled), `done` (a check mark), `available`, `disabled` (faint, and its
reason in the tooltip and in `reason(key)`; `set_step_state(key, "disabled")` without a reason raises).
`on_step(key)` is called for an available or done step only; the bar never moves on its own, so a refused
step stays where it was. Keyboard: Left and Right skip disabled steps, Home and End, Return or space.
Every step has a cell of the same width (circle, gap, label room, gap) and the connector is the same
`step_link` between every two cells in every state; the gap after the label room keeps the bold current
label, the widest, off the connector (the first version drew it into the connector, which looked
shorter between steps 1 and 2; the kit test measures the connector lengths and the labels' boxes in
every combination of states at 100, 125 and 150 %). The bar asks one size from its steps and label room (`label_chars`), never from the states; the pane asks
`room` and one line per step, and `show(key)` raises a page in place (nothing is mapped or removed).
`bar.test_state()["req_size"]` and the pane's boxes do not change with a state or a step (the kit tests
this with the layout probe).

```python
bar = StepBar(parent, [("find", "Find the peaks"), ("check", "Check them")], on_step=go)
pane = StepPane(parent, [("find", "Find the peaks"), ("check", "Check them")], on_back=go)
ttk.Button(pane.page("find"), text="Find").grid()
bar.set_step_state("check", "disabled", "Find the peaks first")
pane.set_summary("find", "14 peaks found")
```

### ImageView

An image as the main object. A 2-D array (grey), an (h, w, 3 or 4) array, a PIL image or a list of rows
goes through `prepare(image)` (made once, from any thread, no Tk: use a job above a million pixels) and
is fitted with its aspect kept in a picture area of fixed size. Wheel zooms about the pointer (to 64 screen
pixels per image pixel), a drag pans, `+ - 0` and the arrows do the same. Marks are kept in image
coordinates and placed again on every draw: a point is the centre of its pixel, a rectangle `(x0, y0, x1, y1)`
is the slice `[y0:y1, x0:x1]`; `to_canvas` / `to_image` convert (the tests hold a mark to within a pixel
after any zoom and pan).

| variant | what |
|---|---|
| `plain` | the picture area, a read-out line (x, y and the value under the pointer, fixed width) and the zoom |
| `profiles` | and the mean along x under the picture, along y beside it, aligned to the picture's pixels at any zoom, with a tick at each position of `set_peaks` |

Marks: `set_points([(x, y, "found" | "not found" | "chosen")])` (green dot, red cross, accent ring),
`set_rois({name: box})` / `add_roi` / `remove_roi`, `set_lines([(x0, y0, x1, y1, kind)])`; the tool
`set_tool("roi", on_roi=fn)` lets the user draw named rectangles (`fn(name, box)`, return False to refuse).
States, all in the same room: `empty`, `busy` (over a loaded image only the read-out says so), `loaded`,
`error`. A draw is one image: 2,000 x 2,000 pixels with 5,000 points redraws in about 15 ms (the kit's
test budget is 100 ms).

Without numpy and Pillow (`tkkit/plot/_num.py`, as the charts): with Pillow only, the sample is Pillow's
(an affine transform, nearest) and the points are canvas items (at most 800 in view; `test_state()
["points_shown"]` says how many are in view); with neither, a 2-D list of numbers is sampled at no more than
90,000 places and shown in blocks of `sample_step` screen pixels (a mark may lie that many pixels off its
pixel), grey only, profiles from a sample of rows (`exact_profiles` False), and a colour image is refused.
What is lost is speed, sharpness and colour, never the coordinates of the marks.

### BatchTable

`tkkit.core.batch.BatchResult` in a room that is there from the start: a summary line ("8 items: 6 done, 1
refused, 1 already holds; 8.4 s"), a button "Run the refused again" (enabled only while an item is refused
and `on_rerun` is given), one row per item with its state as a word in a colour (done ok, refused error,
cancelled warn, already holds muted) and a totals row, and (variant `detail`) a second table of the
sub-items the chosen item skipped, with the reason of each. `on_open(item)` is a double click or Return,
`on_rerun(names)` the button, `on_select(item)` a choice. Built on `VirtualTable`: 20,000 items cost
a first paint of a few milliseconds. The State column is exactly as wide as its longest word; the other
columns are as wide as their `*_chars`, and nothing is fitted unless the application calls `fit_columns()`.

| variant | what |
|---|---|
| `plain` | summary, button, items |
| `detail` | and the caption and table of what the chosen item skipped |

`set_result(result, seconds)`, `set_state("empty" | "busy" | "error", text)`, `choose(name)`, `refused_names()`.

The items table keeps at least `min_rows` (8) rows on screen whatever height the window gives (the
`VirtualTable` rows' row has that `minsize`); when the table gets less height than it asks for, the
sub-item table gives its rows way first (down to two) and the items next, never below the floor, and
with height to spare the items take it all. The summary line says the result once, in the normal text
colour (`info`; `error` for a failed run, `busy` while it runs). Neither table has a horizontal bar
(`VirtualTable(hscroll=False)`): the Reason column takes the width the others leave.

### words

```python
words.count(1250, "row")                  # "1,250 rows";  count(1, "row") -> "1 row"
words.labelled("Category", 500)           # "Category 500": never a bare value
words.blank(None)                         # "(blank)"
words.numeric_order(["10", "2", "b"])     # 2, 10, b
words.join_more(names, limit=3)           # "a, b, c +4 more"
```

`OnceNotes` says a note about a whole set once instead of once per row.

## 4. Blocks (`tkkit.blocks`): whole views

A block is a view built once with the room of every state. All have `set_state(state, text)`
with `empty`, `busy`, `loaded`, `error`, and `probe_widgets()`: the named containers whose
geometry must be the same in all four (the layout test reads them).

The words of busy. `set_state("busy", text)` shows the caller's words; say what the work is
("The fit is running", "Reading..."). Without words a panel says its own:

| the panel is busy | default words | where |
|---|---|---|
| with nothing loaded yet, rows or items (`FilterTablePanel`, `MasterDetailPanel`) | `LOADING_TEXT`, "Loading..." | the card's title line, and the overlay that lay over the data area anyway |
| with nothing loaded yet, a chart or results (`ChartPanel`, `ResultPages`) | `BUSY_TEXT`, "Working..." | the title line (or the first summary line), and the place of the empty message |
| over what is loaded | `UPDATING_TEXT`, "Updating..." | the title line only; nothing is laid over the data |

So a panel that works before its first result says the work, not "No data yet". The words
stand in a place that was already there: no box changes between the states. The three
constants are in `tkkit.blocks.panels`.

### FilterTablePanel

A filter field, a count line ("1,204 of 10,000 rows") and a `VirtualTable` in a card.

```python
panel = FilterTablePanel(parent, columns, title="Measurements", jobs=shell.jobs, height_rows=12)
panel.set_state("busy", "Reading...")
panel.set_rows(rows)                  # "loaded", or "empty" when there is no row
panel.set_state("error", "Could not read the file")
```

`variant=` is the table's (`plain`, `sortable`, `selectable`). `notice(text, kind, actions)`.
`set_table(columns, rows)` gives the table other columns and their rows in one step
(`VirtualTable.set_table`): the panel is "loaded", or "empty" when there is no row, the filter
stays in force and nothing moves. Use it when the columns follow the data set; `set_rows` when
only the rows change.

### ChartPanel

A chart, an options row (a `Segmented`) and a caption of reserved lines, in a card.

```python
panel = ChartPanel(parent, title="Trend", chart=LineChart, options=[("day", "Day"), ("week", "Week")],
                   on_option=self.regroup, caption_lines=1)
panel.chart.set_data(series)
panel.set_caption("12 series; 3 without data are not drawn")
```

The chart's area has a fixed asked size (`chart_size=`), so the chart's legend and texts never
resize the panel. Variants: `factory` (`chart=` a chart class or a function taking the parent)
and `canvas` (`chart=None`: a plain canvas for your own drawing, with an `EmptyState` over it).

The panel reserves its chart: it calls the chart's `reserve()` when it has made it, so every
band keeps its room and the plot rectangle is the same pixels empty, busy, loaded and in error
(`charts.md` section 5). What the factory reserved itself is kept
(`chart=lambda parent: ScatterChart(parent, reserve={"legend": "bottom"})`). A chart made
outside a `ChartPanel`, on a page of `ResultPages` say, is made with `reserve=` by the tab.

### FormRunPanel

Form rows, readiness lines, Run and Cancel, a progress slot and a result line.

```python
panel = FormRunPanel(parent, title="Validation", fields=[("target", "Target", "combo", targets), ...],
                     readiness_lines=3, on_run=self.run, on_cancel=self.cancel)
panel.set_readiness([("ok", "Target chosen"), ("error", "No features selected")])
panel.set_progress(0.4, "fold 4 of 10")
panel.set_result("R2 0.87 on 1,204 rows", kind="ok")
```

Run is enabled only when no readiness line is an error and nothing runs, and the lines say why
not. They have their room from the start (more reasons than lines fold into "+N more" on the
last one): a form whose reasons appear and vanish moves its buttons under the pointer. A field
is `(key, label, kind, values)` or a dict with those names plus `value`, `control`,
`label_chars`, `control_chars`, `message_chars`.

### MasterDetailPanel

A list beside a detail card of fixed height, in a splitter.

`set_items(items)`, `set_detail([(label, value), ...])`, `clear_detail(text)`; `list_variant=`
is the `SearchList`'s; `detail_lines` fixes the detail's height.

### SteppedPanel

A `StepBar`, a `StepPane` and a main object area (`main=lambda area: ImageView(area)`, or a chart) whose box
holds across steps. **Use it for** a flow of three or more steps around one picture or chart.

| variant | what |
|---|---|
| `side` | the pane left of the main object |
| `below` | the pane under it |

`page(key)` is where a step's controls go; `show(key)`, `finish(key, summary)`, `reopen(key)`,
`set_step_state(key, state, reason)`, `say(text)` (a line under the pane), `set_state(state, text)` (the main
object's own, or an `EmptyState` over its area). The area asks `main_size` and keeps it: what a step does in
the pane never moves the main object. This is what `layout-rules.md` rules 1 and 13 ask for.

### BatchPanel

A `FormRunPanel(layout="row")` (one compact line: the fields, a readiness line, Run, Cancel and a progress
bar; no result line, because the result is said once, in the table's summary line) over a `BatchTable`
that takes all the height left, with the floor of rows above.
Variants `plain` and `detail` (the table's). `on_run(values)` and `on_cancel()` are the form's, `on_rerun(names)`
and `on_open(item)` the table's; `set_progress(fraction, text)`; `set_result(result, seconds)` ends the run
and makes the panel `loaded`. Run the batch as a thread job with its own stop `threading.Event` handed to
`run_batch(cancelled=stop.is_set)`: a job cancelled through the manager returns nothing, a stopped
`run_batch` returns the items not started as "cancelled" (the Batch tab of the example does exactly this).

### ResultPages

Page buttons over pages stacked in one area, and fixed summary lines.

```python
pages = ResultPages(parent, [("fit", "Fit"), ("residuals", "Residuals"), ("table", "Table")],
                    summary_lines=2)
chart = ScatterChart(pages.page("fit"))
pages.set_summary(["R2 0.87", "1,204 rows, 12 features"])
```

Every page is placed in the same area and raised; switching costs no layout. The area asks one
fixed size, so the largest page does not size the block.

## 5. The shell and a tab

```python
def main():
    root = make_app_root((1280, 800))                 # dpi awareness, the root, the theme
    shell = AppShell(root, "My application",
                     tabs=[Overview, ("table", "Table", TableTab)],
                     context_fields=[Field("source", "Source", width_chars=24)])
    shell.run()

if __name__ == "__main__":                            # a process pool imports this module again
    main()
```

`AppShell` owns the menu, the `ContextBar`, an optional notice line (`notice_lines=`, its room
reserved), the tab stack, the `StatusBar`, the `JobManager` and its poll loop, the stall monitor
(`stall_report=`), and a close that cancels jobs and releases everything.

The tab stack: the notebook keeps only the strip of tab buttons. Each tab's content is a frame
of one stack, and switching raises a frame. Mapping a pane again on every switch costs about half
a millisecond per widget on Tk 8.6 (40 ms for a tab of 80 widgets); raising costs almost nothing.

```python
class Overview(TabBase):
    name, title = "overview", "Overview"

    def build(self):                        # once, the first time the tab is shown (or in an idle slot)
        self.panel = ChartPanel(self.frame, title="Trend", chart=LineChart)
        self.panel.pack(fill="both", expand=True)

    def on_context(self, ctx, changed):     # only ever called while shown
        self.panel.set_state("busy", "Loading...")
        self.submit(load, ctx["source"], view="load", on_done=self.loaded)

    def loaded(self, data):                 # a job's result, on the Tk thread
        self.data = data
        self.mark_stale()

    def redraw(self):                       # when shown, one draw per Tk pass
        self.panel.chart.set_data(self.data)
        self.panel.set_state("loaded")

    def probe_widgets(self):
        return dict(self.panel.probe_widgets(), frame=self.frame)
```

| `TabBase` | |
|---|---|
| `build()` | make the widgets in `self.frame`; no data, no job |
| `on_context(ctx, changed)` | the context bar changed; a hidden tab gets it when it is next shown |
| `mark_stale()` | ask for a `redraw()`; hidden tabs wait until shown; many requests are one draw |
| `redraw()` | put the kept data on the widgets |
| `submit(fn, *args, view=...)` | a job keyed by tab and view: a newer one supersedes the older |
| `debounce(name, ms, fn)` | for typing and sliders |
| `draw_turn(name, fn)` | a long draw cut into turns (`latency.md`) |
| `subscribe(topic, fn)` | the shell's `EventBus`: tabs tell each other through topics, never by reaching into each other |
| `status(text, kind)` | the status bar; `text` may be the `(text, kind)` of `tkkit.widgets.words.status` |
| `probe_widgets()` | the named regions for the layout test |
| `test_action(action, **kw)` | what a test or the walk may do to the tab by name |

`AppShell`: `select(name)`, `tab(name)`, `set_context(**fields)`, `set_status(...)`,
`note(...)`, `note_once(key, ...)`, `notice(text, kind)`, `busy()`, `wait_idle(timeout_s)`,
`close()`, the property `errors` (every error text of the window so far) and the service
`shell.dialogs` (section 7).

The shell answers what the walk and the layout test ask, with no adapter: `current_tab()`,
`set_context(key, value)`, `is_idle()`, `probe_widgets()` (the shell's rows plus the shown tab's,
named `<tab>.<name>`), `charts()` (the shown tab's `charts()`), `test_state()`, `monitor`
(a `StallMonitor`: `start()`, `stop()`). A tab names its regions in `probe_widgets()`; that is
all a new tab does to be walked.

`TabBase.charts()` finds the charts in the probes, so a tab seldom writes one:

| a probe is | its chart is named |
|---|---|
| a chart itself (it has `layout()`) | by the probe's name: `"predicted"` |
| a panel that holds one as `.chart` (a `ChartPanel`) | `"<probe>.chart"`: `"scatter.chart"` |
| a panel whose chart is also a probe of its own (the tab spread the panel's `probe_widgets()`) | once, under the chart's probe name: `"scatter.chart"` when the panel's probes were named `scatter.<part>` |

Each chart is given once, by identity; the shell puts the tab's name before it
(`"explore.scatter.chart"`). Override `charts()` only for a chart that is no probe and belongs
to no panel that is one.

## 6. Runtime (`tkkit.runtime`): leaving the Tk thread and coming back

| piece | what it is for |
|---|---|
| `JobManager` | thread jobs, process jobs and process maps; `key=` makes the newest win; cancel and progress (thread jobs and maps: see below for process jobs); results come back through a queue polled inside a time budget |
| `call_in_tk(root, fn, *args)` | the only door from another thread into the Tk thread |
| `StallMonitor` | how long the Tk thread was held: p50, p95, p99, the worst, counts over 50 and 100 ms |
| `Debouncer`, `Throttle` | once after the last keystroke; at most once per interval during a gesture |
| `errors.record(root)` | keeps every exception of a Tk callback, so the shell can show it and a test can fail on it |
| `WriteLedger` | what a cancelled writer really wrote, so "Cancelled" can say the truth |
| `background` | windows that are painted and measured but shown nowhere (tests, the walk) |

```python
def load(ctx, path):                        # a thread job: the context comes first
    rows = []
    for i, line in enumerate(open(path)):
        ctx.check()                         # raises Cancelled when cancelled or superseded
        rows.append(line)
        if i % 1000 == 0:
            ctx.progress(None, "%d lines" % i)
    return rows

jobs.submit(load, path, key="table.load", on_done=table.set_rows, on_progress=show)
jobs.submit(fit_model, data, kind="process", on_done=show)     # a top-level function, plain data
jobs.map(read_one, files, on_item=add_rows, tolerate_errors=True, on_item_error=skipped.append)
```

Thread or process: a thread for reading files and waiting; a process for computing (a thread
that computes holds the interpreter and the Tk thread waits behind it). Details, the measured
costs and the slicing of long draws: `latency.md`.

A process job has no progress and no cooperative cancel. `submit(..., kind="process")` runs one
picklable top-level call in the pool with no context: there is no `ctx.progress` and no
`ctx.check()`. A cancel drops the result; the worker runs the call to its end. So a long
computation is not one process job. It is three jobs under one key, as the template's fit tab
does it (`fit.run`):

| job | kind | what it gives |
|---|---|---|
| plan | thread job | decides what takes part and cuts the rows into blocks; progress and `ctx.check()` |
| blocks | `jobs.map(fn, blocks)` | one call per block in the pool; progress "3 of 24"; a cancel stops handing out blocks at once, so at most the blocks under way are wasted |
| finish | one short process job | adds the blocks' results up; short enough that it needs neither |

A new request under the same key cancels whichever of the three is running.

What the table's budget measures. The kit's own test
(`MillionRowsTest.test_repaint_of_a_million_rows_is_inside_a_frame`) holds 16 ms on the median
of 30 `repaint()` calls of a table of three columns with 20 rows on screen (about 1 ms). It
does not measure Tk's own painting after the call, and it does not measure a wide page. A full
page of a wide table (34 columns at 2048 x 1152, 125 %) cost about 13 ms in `repaint()` and
about 11 ms more of Tk painting: over a frame together. The template's
`tests/ui/test_latency.py` (`TableTest`) holds 16 ms on `repaint()` for 100,000 rows of 34
columns at that size and prints the time with Tk's painting beside it without judging it; its
readings in the whole check were 19 to 20 ms, noted and not met. A product with wide tables
states its own budget for the page and measures it at its own size.

## 7. Dialogs

One service per window: `shell.dialogs` (`Dialogs(root)`).

| call | returns |
|---|---|
| `ask_directory(title)`, `ask_open_file(title, filetypes)`, `ask_open_files(...)`, `ask_save_file(title, default_name, filetypes)` | a path, a list, or None |
| `confirm(title, text)` | True or False |
| `info(title, text)` | - |
| `ask_string(title, prompt, initial)` | a text or None |
| `open(title, build=fn, size=(w, h), modal=True, on_close=fn)` | a `Dialog`: fill `dialog.body`, `add_buttons([("Apply", "apply"), ("Close", None)], default="apply")`, `wait()` |

A dialog is sized and placed before it is seen (centred on its parent, inside the screen, never
larger than it); Enter presses the default button and Esc cancels. In test mode every question
returns the `answer=` it was given or a queued one and opens no window, so a test or an
unattended run never waits on a modal loop. That is why a tab must not call
`tkinter.messagebox` or `tkinter.filedialog` itself.

## 8. What every module promises

1. **Its room is asked once.** The size it asks of its parent is fixed when it is made (rows,
   characters, lines) and does not follow its content. Empty, busy, loaded and in error are the
   same size.
2. **What does not fit is cut, visibly.** With an ellipsis, and the whole text in a tooltip.
3. **Sizes are tokens.** `P()`, `S()`, `FONT`, `COLOR`; no number, no colour.
4. **It knows its surface.** White in a card, grey on the window (`theme.surface_of`), unless
   told with `on=`.
5. **It releases what it took.** `destroy()` cancels its timers, unsubscribes from the job
   manager and drops its fonts; nothing calls back into a dead widget.
6. **`test_state()`** returns what a test may read (texts shown, texts whole, counts, flags). No
   test reads a private attribute or a canvas item.
7. **It names its variants** in `VARIANTS` and refuses an unknown one.
8. **It is in the gallery** in every variant, through empty, busy, loaded and error, with hostile
   data (the longest names, no rows, 100,000 rows).

## 9. Writing a new module or variant

1. Search `problems.md` for the symptom; the module may exist under another name.
2. Start the file with the problem it prevents, in one or two sentences, and a usage example.
3. Take `parent` first and keyword options; sizes as `*_chars`, `*_rows`, `lines`.
4. Ask for the room in `__init__` (configure width and height, or `grid_propagate(False)` with a
   computed size); never from a method that sets data.
5. Add `VARIANTS`, `test_state()`, `destroy()`.
6. Add it to `tkkit/gallery.py` on a page, with its variants and hostile data, and to the
   gallery's `probe_widgets`.
7. Test it in `tests/kit/test_widgets_<name>.py`: the asked size before and after data; the cut
   and the tooltip; each variant; at scale 1.0 and 1.25; that `destroy()` leaves no timer. Use
   the harness (`testing.md`): no window is ever visible.
8. A variant is a new value of `variant=` with its own gallery entry and test. A product-only
   module lives in `<package>/ui/widgets/` and follows the same eight promises.

## 10. The gallery

```
python -m tkkit.gallery                              the window; "Simulate data" goes to the next state
python -m tkkit.gallery --state loaded --page tables one page in one state
python -m tkkit.gallery --stall-report               the Tk thread's stalls, printed at close
python -m tkkit.gallery --background                 a window nobody sees
```

Pages: text, cards, controls, tables, frames, bars, filter, chart, form, steps, stepped, image, batch,
batchrun, batchrundetail, dialogs, runtime. One
control takes every module on the page through empty, busy, loaded and error. Nothing may move
between the states, and the kit's test holds that (`tests/kit/test_blocks_gallery.py`).

Use it when choosing (it is the catalogue with real behaviour), when changing a token, and after
editing a module. The charts have their own: `python -m tkkit.plot.gallery`.


## 11. Patterns (`tkkit.core`, pure Python)

Two helpers that are not widgets: standard library only, no tkinter, so they run in a data layer,
in a worker process and in a test with no window (`tests/kit/test_core_fingerprint.py`,
`test_core_batch.py`). Import them from `tkkit.core`; importing the package imports neither.

### Settings fingerprint (`tkkit.core.fingerprint`)

**Use it when** a result is made with settings and used later with settings that must be the same: a
fit applied to other data than it was fitted on, a cache read for another threshold, a derived file
reused after an option changed, a model saved and loaded. Store `digest(settings)` beside the
result; compare it on use; when it differs, show `differences(...)`, in sentences, in the place where
the user decides. **Do not use it** for settings that may differ freely, or as a secret hash.

```python
from tkkit.core import fingerprint
made = {"smoothing": 0.5, "window": (3, 3), "channels": ["r", "g"]}
key = fingerprint.digest(made)                       # 16 hex characters; store with the result
fingerprint.digest({"channels": ["r", "g"], "window": [3, 3], "smoothing": 0.50}) == key   # True
fingerprint.differences(made, used, there="when it was made", here="now")
# ['smoothing is 0.5 when it was made and 0.55 now', 'channels has 2 items when it was made and 3 now']
```

| function | does |
|---|---|
| `canonical(value, digits=6)` | the canonical form: sorted keys, tuples and sets as lists, numbers rounded to `digits` significant digits (0.5 and 0.50 are one; 2.0 is 2; NaN and infinity have names), numpy values read through `item()` / `tolist()`; an object it cannot canonicalise is a `TypeError` naming its place |
| `canonical_text(value, digits)` | the canonical form as one line of ASCII JSON |
| `digest(value, digits, length=16)` | SHA-256 of that text, cut to `length` hex characters |
| `same(a, b)` | whether two settings have one canonical form |
| `differences(a, b, there, here)` | one sentence per differing field, naming it by path (`fit.order`, `window[1]`), what each side holds, a field missing on one side, a list of another length |

State the number of digits in the spec (`docs/spec/contracts.md`): two runs that round differently do not
match. Put the settings that matter in one mapping; do not fingerprint the whole options object.

### Batch result (`tkkit.core.batch`)

**Use it when** many items run one after another (files, wafers, images, sites) and one failure must not
stop the rest, and the end must say what happened to each: done, refused with a reason, cancelled, or
already held. **Do not use it** for one action with one result.

```python
from tkkit.core.batch import AlreadyHolds, Refused, run_batch

def work(name):                                    # runs in a job, off the Tk thread
    if exists(name):
        raise AlreadyHolds("the output of this run is already in the workspace")
    pts = load(name)
    if pts is None:
        raise Refused("the file has no header row")
    return {"numbers": {"points": len(pts)}, "skipped": [("site 17", "outside the image")]}

result = run_batch(names, work, cancelled=handle.cancelled, progress=handle.progress)
result.summary()   # '5 items: 3 done, 1 refused, 1 already holds; 2 sub-items skipped.'
result.columns(), result.rows()    # header and one tuple of text per row, for a table
result.row_states()                # the state of each row, to colour or filter by
result.text()                      # plain text with aligned columns, for a log or a dialog
result.counts(), result.totals(), result.ok
```

| piece | does |
|---|---|
| states | `done`, `refused`, `cancelled`, `already holds` (`batch.STATES`) |
| `Refused(reason)`, `AlreadyHolds(reason)` | raised by an item's work to say why nothing was made; any other exception refuses the item with its words (and the traceback in `item.detail`), and the batch goes on; `KeyboardInterrupt` is not caught |
| `Item` | `name`, `state`, `reason`, `numbers` (a dict), `skipped` (list of (name, reason)) |
| `BatchResult` | `counts()`, `totals()` (sums over done items), `skipped_count()`, `ok` (nothing refused or cancelled; items that already held are fine), `summary()`, `columns()`, `rows(with_skipped=True)` (an item's row, its skipped sub-items indented under it, a totals row), `row_states()`, `text()` |
| `run_batch(names, work, cancelled, progress)` | runs the items in order; once `cancelled()` is true the rest are `cancelled`; calls `progress(done, total, name)` after each item |

A result is plain data and pickles, so a process job returns it. The rendering for a window is `BatchTable`
(section 3), inside a `BatchPanel` (section 4).

## 12. Places kept for what is not a module yet

Named here so that specs, wireframes and tabs can refer to them; none may be faked in a tab (build it as a
module, with its gallery entry and its test, section 9). The step bar, the image viewer and the batch table
are modules now (sections 3 and 4); what is left is the window gates.

| place | what it is for | pure side that exists |
|---|---|---|
| window gates | `docs/stages.json` gates of type `window`: layout, latency, charts, the walk and the tests, run by `python checks/stage.py --stage N --windows` | `checks/stage.py` runs every other gate type; window gates call `check.py --only ...` and `interface.py`, `charts.py` |
