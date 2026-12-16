# W7-ui-layout-stable: layouts that do not move with the data and are not crowded (decision D-55)

For builder-ui. The owner, 2026-12-17: "Did the UI/UX reviewer find layouts that are too
crowded, or layouts that change again as data comes in? Such changes are all not allowed, are
they?" Nobody had looked. An independent reviewer then read the walks' captures and the layout
code (read-only, nothing run). Its findings are below, worst first. "SEEN" is visible in a
capture; "INFERRED" is from the code only: confirm it in the window before you change it, and
say which did not reproduce.

The rule (D-55): the place and size of every panel, card, row of controls and table is the same
before data, while a job runs, with the result and with an error. Room for what comes later is
kept from the start. A text that changes with the data gets a fixed room, or is cut with its
whole form in a tooltip; it never pushes its neighbours. The pattern that is already right:
`widgets/card.py` places its busy word (`place`), so "Updating..." never changes a card's size.

Captures named below are under the main session's scratchpad (the dispatch message gives the
path): walk3 = `ui-scope-rows/walk3/`, "1280" = `1280x775_120`, "2048" = `2048x1152_120`.

## First: the test that proves the rule

Before fixing, build the measurement, so that every fix is shown by it and the csv display name
(next run) cannot bring a new move in.

- For each tab and state, record root x, y, width, height of the named containers and assert
  they are equal between states, at 1280x775 and 2048x1152 at 120 dpi and at 96 dpi.
- States, in order: empty (no SEM data), loading (a job running), loaded, loaded with a Rows
  condition (the amber notice), no row kept, error, after a run or a prediction, and after a
  second data set whose names are longer (`LOT01 / LOT01_grid:W01`).
- Also: table column widths equal between empty and loaded and after the longer names; no child
  ends outside its parent (x + width, y + height); a label without wraplength is not wider than
  its room (`font.measure`); the set of mapped widgets is the same across states except the
  widgets declared as slots that may be empty.
- Widgets to record:
  - App: context bar, TemLine (and whether mapped), notebook, tab stack, the status bar's
    message, notes and indicator.
  - Registry: the sashes, the Files table and its column widths, Details, Collections,
    `coll_note`, Sources.
  - Features: `left` (width), the feature and diagram cards, `chart_host`, the options bar, the
    selection line, the row count of the view buttons, `multi_scroll` (mapped or not).
  - Alignment: every card, `status_host`, `notice_frame`, the Candidates table, `dis_list`,
    `msg_label`, `in_use_label`, `groups_label`, the plot rectangles of the charts (not only the
    widgets), the chart titles.
  - Model: the setup canvas, every card, the readiness rows (count and heights), the Training
    dies table (height, displaycolumns, width of #0), Run, the results page switch (rows and
    each button's x), the summary, base, cross and warning lines, `ref_row`, the charts.
  - Images: `left`, the Extract card, its message and channel frame, the folder tree.
  - Experiments: `list_host`, the filter row, the table's columns, the page bar, `notes_row`,
    and on Predict the target bar, message frame, score line, wafer table and chart column.

Where the rule and a small window disagree (a card folded away under a height), the fold is
decided by the window's size alone, never by the data, and the test says which size class it is.

## Blockers (content hidden, or whole panels jump)

1. **Features: the left column's width follows the data** (SEEN: walk3 1280 `05-features-a.png`
   and `01-bar-all.png` against `08-no-row.png`: 570 px with data, 390 px without; the chart
   pane re-lays out). `tabs/features.py:397-398` grids `left` with no fixed width;
   `features.py:1078` sets the diagram card's title "Die %s   %d points   grid %s", so the card
   asks its width from the data. Fix: a fixed width for `left`; a short title ("Die 0,0"); the
   point and grid facts in a caption or tooltip.
2. **Alignment: the amber or red notice pushes the Candidates content out of its card** (SEEN:
   1280 `06-alignment-mark.png` against `09-no-row-align.png`: "Dies that disagree" cut, the
   list and `msg_label` not visible; at 2048 the table is 3 rows high). `alignment.py:2105`
   grids `notice_frame` into row 1 between the table and rows 3-8; its height follows its text
   and its 1 to 3 buttons. Fix: a fixed-height slot for the notice with its buttons on one row;
   rows 3-8 keep a minsize.
3. **Alignment: the wafer table takes the height and Positions is left a plot of about 100 px**
   (SEEN: 2048 `06-alignment-mark.png`; "Too small" at 1280). `_size_status_host`
   (`alignment.py:1541-1551`) sets the host's height from the row count; `_fit_status` and
   `_fit_charts_under_status` (1565-1615) fold and hide cards from the window height. Fix: a
   constant height (4 rows) with its own scroll; the charts' row keeps a minsize for a plot.
4. **Predict wafers page: table fixed at 450 px, columns cut, and the split flips with the
   data** (SEEN: walk3 2048 and 1280 `11-predict.png`: last column cut while the map side has
   room). `widgets/predict.py:304` minsize 450 with columns summing to 664 (307-312); line 725
   sets the column's weight from whether a wafer has a note (INFERRED). Fix: weights 2 and 3
   with a minsize of about 520; no weight from the data; cap Wafer and Seen.
5. **Model: the Validation card is clipped under the pinned Run row at 1280** (SEEN: walk3 1280
   `07-model-a.png`, `10-no-row-model.png`). `model.py:260-275`, `456-459`. Fix: the setup ends
   above the Run row and visibly scrolls, or Level and Features give a row so Validation fits.
6. **Model: the results page switch overflows its card** (SEEN: "Stability" and "Folds" run
   into the right edge at 1280). `widgets/segmented.py:39-57` `reflow` computes each row from
   its own buttons but `grid` shares column widths between rows; `model.py:611` does not
   subtract the card's padding. Fix: each row its own frame; subtract the padding.

## Should fix

7. **Features: the view buttons wrap and the Chart menu detaches at 1280** (SEEN).
   `features.py:458-469`. Shorter labels or a combobox under a width.
8. **Registry: Files has no room for its columns at 2048** (SEEN: Status cut to "S" while
   Details is empty). `registry.py:903-935`, `fit_columns(fill="Path")` at 833, `PATH_MIN`
   (118). Status gets a minwidth; Path may shrink (middle cut, tooltip).
9. **Registry: the Details content and the sash move with the selection** (INFERRED, partly
   seen). `registry.py:1009-1015`, `949-976` (`_roles_room`), `1571-1579` (`coll_note`),
   `1186-1188`. One fixed-height Details with scroll; the sash stays where the user put it; a
   slot for `coll_note`.
10. **Model, Training dies: the Wafer column is cut ("LOT01 / LOT01_grid:WC")** (SEEN: the
    newest 2048 capture). `model.py:116` `TRAIN_WAFER_W=96`; `_fit_train_columns` (1350-1364)
    changes displaycolumns with the data; the height follows the row count (1337). Wider #0,
    constant height 3.
11. **Model: the readiness list and the notes above the setup cards change height with the
    data** (INFERRED). `model.py:284-287`, `383-386`, `416-419`, `427-428`, `372-375`,
    `1450-1486`; `_hold_ready` holds only while the facts load. Fixed lines, the surplus behind
    "more...".
12. **Model results: the lines above the chart appear after a run and the chart moves**
    (INFERRED, partly seen). `model.py:622-632`, `2044-2053`, `2084-2089`, `2093`, `2945`,
    `2910-2921`. Fixed slots; no row weight changed by the data.
13. **TemLine is inserted above the notebook** (INFERRED). `app.py:258-259`,
    `widgets/temline.py:92-114`. Every tab moves 1 to 2 lines when the TEM data changes. A
    reserved row, or the status bar.
14. **The no-row note doubles its message and lies over the neighbouring cards** (SEEN: walk3
    1280 `08-no-row.png`, `09-no-row-align.png`). `scope.py:493-507`, `tabs/base.py:168-171`.
    Every tab names its `no_rows_host()`; the chart does not draw the same message under it.
15. **Features: the feature list shows 4 rows at 1280, and the Selection line shifts with the
    Rows prefix** (SEEN). `features.py:402-408`, `447-448`. Two labels in two cells; the list
    takes more of the weight.
16. **Status bar: message and note compete for width** (INFERRED). `widgets/statusbar.py:20-28`,
    `toast.py:18`. Cut the message to its room with a tooltip; a fixed note slot.
17. **Experiments: the run list's height changes with the page, and the detail card jumps**
    (INFERRED, partly seen). `experiments.py:332-355`, `288`, `397`. A constant list height;
    the filter row and `notes_row` stay.
18. **Alignment: chart titles and captions switch by height** (INFERRED, partly seen).
    `alignment.py:1858-1866`, `1884-1888`. Decide once by the window's size class.
19. **Alignment: the "In use" line wraps to 1 or 2 lines** (SEEN and INFERRED).
    `alignment.py:1043-1047`, `2031-2038`, `1567-1574`. Two lines reserved.
20. **Chart legends cut ("LOT01 / LOT01_gri...")** (SEEN: Model Radius at 1280). Shorter legend
    names with the whole in a tooltip, or the legend wraps under a narrow plot. (The csv display
    name of the next run is the owner's own way to shorten these.)

## Polish

21. Experiments Parity: a plot about 270 px wide in a 1230 px card at 1280 (SEEN).
22. Registry at 1280 with nothing selected: Files 3 to 4 rows above an empty Details (SEEN).
23. Images: the Extract card grows with its message and channels; "Show failed" packs in and
    out (INFERRED). `images.py:191-215`, `296-298`, `953-955`.
24. Tables are fitted again on every fill (INFERRED): `fit_columns()` after `set_rows` in
    alignment (1374, 1460, 1936), experiments (397, 629, 662, 682), models (421, 425, 740, 772),
    predict (720, 737, 840), registry (833). Fit when the column set changes, not on each fill.
25. Features small multiples: the scrollbar's appearing changes the canvas width (INFERRED).
    `features.py:779-800`. Reserve the scrollbar's column.
26. Features: the TEM note packs in and out (INFERRED). `features.py:857-863`.
27. JobIndicator: "No jobs" / "12 jobs" changes the label's width (INFERRED). `jobs.py:60-64`.
28. Context bar: the Wafer combobox is 18 characters for names of 22 (INFERRED).
    `contextbar.py:20-21`.

Looked fine to the reviewer: the context bar, the Models tab, the Experiments list and tab
strip, the card's busy word, the Registry at 1280 apart from 9.

## Done when

1. The geometry test exists (tests/ui), covers the seven tabs and the states above at both
   window sizes, and is green; before any fix it is red on at least the SEEN blockers (say which
   it caught, with the numbers), so it is known to see what the reviewer saw.
2. Blockers 1 to 6 and items 7 to 20 are fixed or, one by one, said not to reproduce with the
   reading that shows it. Polish items: fixed where cheap, listed where left.
3. Captures of every tab at 1280x775/120 and 2048x1152/120 in the loaded state and in one other
   state each (hashes compared, each looked at), and for the six blockers a before and an after.
4. `checks/builder-ui.py` green. Timing verdicts go through `judge_reading` (decision D-54): a
   noted miss stops nothing, an outlier does.

Constraints as always: tkinter and the allowed packages, Python 3.8, test windows never take the
foreground, nothing is committed. The csv display name (W7-ui-csv-label) is the run after this.
