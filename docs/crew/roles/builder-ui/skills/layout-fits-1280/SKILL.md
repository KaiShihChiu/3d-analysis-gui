---
name: lessons-builder-ui-layout-fits-1280
description: Use when you change a tab's layout, a fold, a toolbar, a table's columns, a chart page, a note under a chart, a font or a ttk style, which must fit the short 1280x775 window as well as 2048x1100.
---

# layout-fits-1280

The 1280x775 window is short and every test passes whatever it looks like: charts shrink to "Too small", buttons and columns go off the right edge, lists fold to their header, and a style is overridden without a sound. A fix for one chart takes the room of another, so only a capture of the whole tab shows whether the layout fits.

## Do first

- Before the change, list every chart of the tab; after it, read each one in the 1280x775 and 2048x1100 captures.
- "Too small" anywhere at 1280x775 fails the walk: fix it before hand-back, never only note it under left.
- Read the capture's right edge: buttons, toolbars and table columns must end inside it.
- One chart per page (a `Segmented` page bar); on a short tab a note under a chart is one line and lists fold before a chart shrinks; a hidden chart's row gets weight 0.
- Fold thresholds and scale-grown minimums come from the tab heights the walk measures, compared through `theme.px`.
- A container whose children can all fold keeps one 1 px slave.
- Set a font with `font=` on the widget; check every style change in a capture.

## Rules

### Read every chart of the tab in every capture at both sizes; Too small at 1280x775 fails the walk

A layout change is read for the whole tab, not for the chart you changed: open every capture of every step at 1280x775 and 2048x1100 and write each chart's state in shots.txt, including the transient states (pooled best shown, suggestions open, search options open, status table shown) and an alignment in use or none (skill edit-and-prove-a-change: every state). A chart that decides whether to keep its title decides from its own height, not from its card's. "Too small" at the reference size, 1280x775, is a failure of the walk, fixed in the same run; a new page or tab gets this walk before its tests are called done.

Why: in W3-ui-flow each 1280 fix of the Alignment layout moved "Too small" to another chart (the fit, then the die map; at 2048 the pooled line took a row), and it took ten walks. Two runs later, in W3-ui-models, the Positions diagram (228x148 px) and the die map still read "Too small" at 1280 and went under left, because each walk had been read for the chart just changed. In W3-ui-tabs-c the 11 new Predict tests passed while walk1 showed a "Too small" wafer map and an Output table with no rows. In W3-ui-experiments, the third run in a row, every test passed while walk1 at 1280 showed "Too small" on Alignment and a squeezed Experiments summary; it took five walks to have every chart drawn. In W3-ui-train-facts the fit (140 px) read "Too small" under its title with no alignment in use, because the titles followed the Die card's height; each chart now keeps or drops its title from its own room.

Example: `semlab/ui/tabs/alignment.py` `_title_room(key)` compares the chart's own `winfo_height()` with `theme.px(CHART_TITLE_HEIGHT[key])` (fit 130, wmap 120, diagram 120) and `_fit_titles` re-decides on `<Configure>`. Alignment at 1280 has the die map, the positions diagram and the fit; after a change to the status card, `walkN/1280x775/02-no-main.png`, `04-main.png` and `05-align-all.png` are each read for all three, and shots.txt says "die map drawn, positions drawn, fit drawn" or names the one that is not. In W3-ui-experiments walk5 read, with the wafers folded: "die map, positions (Row 0 to 29, T1 / T16), fit and candidates are all drawn. No Too small."

Lessons: L-102, L-110, L-128

### Give each chart its own page, keep a note under a chart to one line and fold lists before squeezing a chart

Lay out for the short window first. A chart gets a page of its own behind a page bar before it shares a card; an empty note takes no room (`grid_remove`); options the user sets once fold behind a button or sit in a scrollable column; a list folds to its one current line and notes to the first one on a short tab; buttons stay narrow. A line under a chart is one line on a short tab, cut in the middle with the whole text on hover, and the row of a chart that is hidden gets weight 0 so the shown one takes the height.

Why: the first 1280 walk of the Model tab showed whole cards pushed off the bottom and its four result charts at "Too small" while every test passed; giving each chart its own page, removing empty notes and narrowing buttons fixed it. In W3-ui-experiments a two-line prune note under the coefficient bars left 2 of 3 bars at 1280; one line plus weight 0 on the hidden parity scatter's row gave 3 of 3 (which of the two mattered was not measured, so do both).

Example: `semlab/ui/tabs/model.py` hides `self.level_note` and `self.best_label` with `grid_remove()` when empty and below `RESULT_TWO_MIN` shows Parity | Features one at a time (`_fit_result`); the prune note is one line through `_fit_prune_note`, and the baselines line and first note through `_set_line` / `_fit_line` with `_line_tip`; `semlab/ui/widgets/segmented.py` `reflow(width)` wraps the page bar; `semlab/ui/tabs/experiments.py` folds the run list ("Show runs", `_fit_list`) and Model the notes ("All 5 notes", `_fill_notes`).

Lessons: L-73, L-132

### Keep weight-0 columns, toolbars and a table's first columns inside 1280 at 125 %

A grid column of weight 0 grows to its widest child and pushes everything to its right off the window: size what goes in it for 1280 at the owner's 125 % (one button per line, `wraplength` on labels). A toolbar wider than the window gets a second row. In a table, the long free-text column goes last, so the short numeric columns the owner reads stay in view. Read the right edge of every 1280 capture.

Why: in W3-ui-flow two suggestion buttons per line widened column 0 of Alignment and cut every button on the right of the tab. In W3-ui-models walk1 at 1280 put the Models formula buttons and the status table's R2 here / Own best columns off the right edge while all 114 tests passed.

Example: the Alignment status columns are ordered R2 here, check, Own best, then the long STR label, with `fit_columns()` after every fill; the head line wraps in the room left (`_wrap_status_head`).

Lessons: L-104, L-123

### Set fold thresholds and scale-grown minimums from the tab heights the walk measures, not from window sizes

A fold threshold compares `frame.winfo_height()` with `theme.px(THRESHOLD)`, and `theme.px` scales by the owner's 125 %. Read the tab's real height at both sizes in the walk and put the threshold between them; write both heights in the handoff. A minimum height that grows with the plot or interface scale grows by a share of the factor, and stays only after a 1280x775 walk at the larger scale shows every line and chart of the tab.

Why: the Experiments run list folded at 2048x1100 too: `theme.px(800)` is 1000 real px at 125 % and the tab there is about 915 px high, so a number thought of as "a window size" folded on both windows. It is `LIST_FOLD_HEIGHT = 640` now. In W3-ui-align-large the Model body's minimum raised by the full plot factor pushed the notes line out of the 1280x775 tab at plot 150 % (walk4); 0.3x the factor took the DIE canvas from 533x215 to 533x290 and kept the notes line.

Example: `semlab/ui/tabs/experiments.py` `short = self.frame.winfo_height() < theme.px(LIST_FOLD_HEIGHT)`; the same shape in `alignment.py` `OPTS_OPEN_HEIGHT` (800) and `model.py` `NOTES_OPEN_HEIGHT` (640). `model.py` `_body_min`, called from `on_plot_scale` (which `App.set_plot_scale` calls on each tab), sets the scale-grown minimum.

Lessons: L-111, L-199

### Keep one 1 px slave in a container whose children can all fold

A grid master whose slaves are all removed keeps the size it last had, so a Card whose list and filter both fold stays as high as before, empty. Grid one `ttk.Frame(parent, height=1)` that never folds into any container whose children can all `grid_remove`, and read the fold in a 1280x775 capture.

Why: in W3-ui-tabs-g the Experiments run list and its filter row folded together and the Card stayed 250 px high and empty in walk7.

Example: `semlab/ui/tabs/experiments.py` grids `ttk.Frame(lc.body, height=1)` under the run list ("one 1 px slave always stays"); `filter_row` and `list_host` then `grid_remove` together in `_fit_list`.

Lessons: L-188

### Set a label's font as a widget option and check any style change in a capture

The option database wins over a ttk style's font, so a style that sets `font` does nothing under `option_add("*Font", ...)`. Pass `font=` on the widget itself, and confirm a style or theme change in a capture of the walk.

Why: `option_add("*Font")` silently overrode the bold `Title.TLabel` style; every section title had always been plain, and no test reads a font.

Example: `semlab/ui/theme.py` `apply` calls `root.option_add("*Font", "TkDefaultFont")`; the Card title in `semlab/ui/widgets/card.py` is bold through its own `font=` option. Card styles come in through `root.option_add("*Card*<class>.style", ...)`, so an explicit grey style under a Card needs `card.paint(widget)` after a rebuild (D-24).

Lessons: L-74

## Before hand-back

- The handoff lists the 1280x775 and 2048x1100 captures of every tab the change touched and, per capture, the state of every chart, the right edge and every list; no "Too small" at 1280x775.
- Any fold threshold you set names the two tab heights it was chosen between.
- `py -3.12 -I checks\builder-ui.py` ends OK (the Card test tests/ui/test_model.py `SetupTest.test_every_section_is_a_card_with_nothing_grey_inside` included).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- The role's playbook Gotchas (D-24 Card, ttk button minimum width, the short window).
