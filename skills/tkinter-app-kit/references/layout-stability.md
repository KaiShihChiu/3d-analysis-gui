# Layout that does not move with the data

The rule: the place and size of every panel, card, row of controls and table is the same when the
panel is empty, loading, loaded, and in error. A user who is looking at a control must find it in
the same place after the data arrives. Movement also costs time: every re-layout of a panel is a
Tk pass, and redraws every chart inside it.

It was not a rule at first in the project this kit comes from; an independent review then found
28 places that moved or were crowded, six of them hiding content. Every one was one of the
patterns below.

## The ways a tkinter layout moves, and what to use instead

| how it moves | why | use |
|---|---|---|
| A notice or banner is shown with `grid()` and hidden with `grid_remove()` / `pack_forget()` | the row's height goes from 0 to the notice's height and everything below shifts | `Card(variant="notice")`: a fixed-height slot inside the card; or an overlay placed over the content (`place`), as the busy word is |
| A label's text comes from the data (counts, names, a file path) | a label asks for the width of its text; its column grows; the pane beside it re-lays out. A card title holding "N points, grid R x C" made a whole column 180 px wider with data than without | `FixedLabel(width_chars=..., lines=...)`: fixed room, ellipsis, whole text in a tooltip. Titles hold names, never numbers; numbers go in a caption with its own room |
| A text wraps to one line or two depending on its length or the window width | `wraplength` changes the label's height | `Slot(lines=2)`: the room of the longest form, always |
| "Updating..." or a progress bar appears in a row | the row gains a widget | `Card.busy(text)` is placed over the card; `ProgressSlot` has its room from the start |
| A table's height follows its row count (`height=min(3, len(rows))`) | the table asks more rows | a constant height; the table scrolls |
| Table columns are fitted to content on every fill | each fill measures the cells again; a longer value moves every column edge | `VirtualTable.fit_columns()` once when the column set changes; widths in characters from the spec; cells are cut with an ellipsis |
| A scrollbar appears when content overflows | the canvas beside it loses the scrollbar's width, which can change how many columns of small multiples fit, which changes whether the scrollbar is needed | reserve the scrollbar's column always (`columnconfigure(1, minsize=scrollbar_width)`) |
| A sash is moved by code after content changes ("the pane asks for another height") | the panes on both sides resize | `Splitter`: the sash stays where the user put it; places are remembered per layout |
| A detail pane destroys and rebuilds its children on every selection | its requested size changes with the selection | `MasterDetailPanel`: a fixed-height detail with its own scroll; the children are built once and filled |
| Row weights or a column's weight are set from the data (`weight=1 if noted else 0`) | the split between two panes flips when a result arrives | weights are set once at build |
| Result lines (summary, warnings, a second chart) are gridded in after a run | the chart below them moves and redraws | `ResultPages`: fixed summary lines; the second chart's room always there with an `EmptyState` inside |
| A band above the tabs is inserted when some data is present | every tab moves down by its height | a reserved row in the shell, or the status bar |
| A status bar message of any length beside a note and an indicator | the three compete; the indicator's label changes width with "No jobs" / "12 jobs" | `StatusBar`: message slot with ellipsis and tooltip, note slot of fixed width, indicator of fixed width |
| A layout switches arrangement at a window width | this is allowed (it depends on the window, not on the data) but must be decided by the window's size class alone | decide once per size class; the layout test names the class |
| Chart title or caption appears and disappears by the canvas height | the plot area grows and shrinks by a line; each switch is a full redraw | the chart reserves its bands by the size class; see charts.md |
| A chart's plot moves inside a canvas that keeps its size | a bare chart sizes its bands by its content: a longer legend name, a wider tick label ("1e6" after "0.5"), a caption or a colour bar each take pixels from the plot, so the axes jump when data arrives though no widget moved | `chart.reserve()`, or `reserve=True` / `reserve={...}` in the constructor: every band is kept, the plot depends on the canvas size and the scale only, and what does not fit is cut inside its band (charts.md section 5). `ChartPanel` reserves the chart it is given |

## Designing a panel so that it cannot move

1. Write its four states in `docs/spec/ui.md`: empty, loading, loaded, error. For each, what is
   in each region. If a state needs a region the others lack, that region exists in all of them
   (with an `EmptyState`, or blank).
2. Give every text that follows data a room: how many characters, how many lines. Take the
   longest plausible value from the simulated data's "long names" preset, not from the sample.
3. Fix the heights of rows that hold controls (`ROW_H`, `CONTROL_H` tokens). Give the one region
   that should absorb the rest (usually the table or the chart) the only weight.
4. Declare the containers in the tab's `probe_widgets()`.

## Crowding is the other half

A layout that cannot move must fit at the smallest window, or content is cut. Design at the
smallest window (stage 3 of the skill), then check at the largest that the extra room went to the
region with the weight and not into gaps.

Signs of crowding to look for in the report's captures:

- a table column narrower than its typical cell ("LOT01 / LOT01_grid:WC");
- a row of buttons wider than its card at the small window (wrap it by design: `Segmented`
  measures its rows; or shorten the labels; or use a menu);
- a label wrapped into two lines inside a row of single-line controls;
- a panel squeezed (three table rows visible) while its neighbour is empty: weights are wrong;
- a scrolled column that ends in a hard edge under a pinned row, so a control is half visible:
  end the scrolled region above the pinned row and show that it scrolls;
- the same message twice (an overlay and the chart's own message under it).

## Proving it

`tests/ui/test_layout.py` with `tkkit.testing.layout.LayoutProbe`:

```python
probe = LayoutProbe(root)
for state in ("empty", "loading", "loaded", "notice", "no_rows", "error", "after_run", "long_names"):
    drive(tab, state)                      # the product's own way to reach the state
    probe.record(state, tab.probe_widgets())
probe.assert_stable(self, allow=("results.pages.body",))   # names that may change, each with a reason
self.assertEqual(probe.overflow(tab.probe_widgets()), [])
```

- Run it at the smallest window and at the user's display size, at scale 1.0 and at the user's
  scaling.
- Record the plot rectangle of each chart (`chart.layout().plot`), not only the canvas widget:
  a chart can keep its widget size and still move its plot. A reserved chart passes this in
  every state; a chart that needs `allow` for its plot is a chart that was not reserved.
- Record table column widths between states. `probe.record` does it for every table among the
  probes: `column_widths()` returns `{column: px}` for a `VirtualTable`, and `compare()` names
  the column that changed ("column widths changed: value 68 -> 128").
- Show it red once: move something on purpose and see the test name the widget and the pixels.
  A layout test that has never failed has not been shown to see.
- `allow` is for content inside a fixed room that is replaced as a whole (a page stack). Every
  name in it carries a reason in a comment.

The scan `layout-insert` (in `tkkit.testing.scans`) flags `grid_remove`, `pack_forget` and
`grid_forget` in product code outside the kit's slot modules, and `fit_columns()` called from a
fill path; a justified use carries `# tkkit: allow layout-insert - <reason>`.
