---
name: lessons-builder-ui-layout-fits-1280
description: Use when you change a tab's layout, a fold, a toolbar, a table's columns, a chart page, a note under a chart, a font or a ttk style, which must fit the short 1280x775 window at 96 and 120 dpi as well as 2048x1152.
---

# layout-fits-1280

The 1280x775 window is short and every test passes whatever it looks like: charts shrink to "Too small", buttons and columns go off the right edge, lists fold to their header, and a style is overridden without a sound. A fix for one chart takes the room of another, so only a capture of the whole tab shows whether the layout fits.

## Do first

- List every chart of the tab; after the change read each in the 1280x775 client (96 and 120 dpi) and 2048x1152 captures, its `shown.left_out` too; every fit test has a 120 dpi class. Say "client" or "frame" with a size.
- "Too small" anywhere at 1280x775 fails the walk: fix it before hand-back, never only note it under left. A table that grows with its rows: walk by_dataset too.
- Read the capture's right edge: buttons, toolbars and table columns must end inside it.
- One chart per page (a `Segmented` page bar); on a short tab a note under a chart is one line and lists fold before a chart shrinks; a hidden chart's row gets weight 0. Texts that never show together share one slot or a title line before a new row is reserved.
- Fold thresholds and scale-grown minimums from measured tab heights (`theme.px`); a container whose children all fold keeps a 1 px slave; a sash is measured again after each move.
- A `<Configure>` handler must settle: a toggling scroll bar's width stays reserved; run the whole tests/ui after the change. Before a layout constant changes, grep tests/ui for its owners and run them alone; a control in a fixed-width column has `winfo_width >= winfo_reqwidth`.
- Set a font with `font=` on the widget; check every style change in a capture. A squashed chart: row weights and spare height first; a crowded bar label gets a small `chars`, then `test_layout_stable`.

## Rules

### Walk and test 1280x775 at 96 and 120 dpi and read every chart of the tab in every capture and its left_out; Too small there fails the walk; check a new named series in the rendered PNG legend, with its name under 28 letters

A layout change is read for the whole tab, not for the chart you changed: open every capture of every step at 1280x775 and 2048x1152 and write each chart's state in shots.txt, including the transient states (pooled best shown, suggestions open, search options open, status table shown) and an alignment in use or none (skill edit-and-prove-a-change: every state). Walk 1280x775 twice, at 96 dpi (100 %) and at 120 dpi (125 %, the factor this machine and qa's App run at): a room finding from a qa log is called fixed or not reproduced only after both, and a new chart is walked at both before its tests are called done. Read each chart's `shown.left_out` in the walk log beside its `what`: a legend or caption the chart left out is a failure even when nothing says "Too small". The tests follow the walk: a fit test (the top bar, a room, a small window) gets a 120 dpi subclass beside its 96 one, since a control that fits at 96 dpi can take a second row at 120. A chart that decides whether to keep its title decides from its own height, not from its card's. "Too small" at the reference size, 1280x775, is a failure of the walk, fixed in the same run; a new page or tab gets this walk before its tests are called done.

Why: in W3-ui-flow each 1280 fix of the Alignment layout moved "Too small" to another chart (the fit, then the die map; at 2048 the pooled line took a row), and it took ten walks. Two runs later, in W3-ui-models, the Positions diagram (228x148 px) and the die map still read "Too small" at 1280 and went under left, because each walk had been read for the chart just changed. In W3-ui-tabs-c the 11 new Predict tests passed while walk1 showed a "Too small" wafer map and an Output table with no rows. In W3-ui-experiments, the third run in a row, every test passed while walk1 at 1280 showed "Too small" on Alignment and a squeezed Experiments summary; it took five walks to have every chart drawn. In W3-ui-train-facts the fit (140 px) read "Too small" under its title with no alignment in use, because the titles followed the Die card's height; each chart now keeps or drops its title from its own room. In W4-ui-budgets qa's "too small" Features maps and Stability heat map did not show in the role's 1280x775 walk at 96 dpi; at 120 dpi the six maps were 161 x 237 px and the heat map 528 x 150 px, both "too small". In W6-ui-scope-rows the Rows control made the top bar ask 1355 px at 1280x775/120 (996 px at 96), so it took two rows, 36 px went from the tabs, and the Alignment charts below read "Too small", while the bar-fit test ran at 96 dpi only and passed. In W7-ui-fit-and-radius every test of the new Predict Radius chart ran at the default size; the first 1280x775/96 walk showed the Experiments run list over Predict and the chart with a 60 px plot, its legend and caption left out, and `experiments.PREDICT_FOLD_HEIGHT` = 760 came only from that walk.

Example: tests/ui/test_tabs.py `ProjectApp.DPI` sets one class's display factor: `AlignmentRoomTest` (96) and `AlignmentRoom125Test` (120) run the same room tests. `semlab/ui/tabs/alignment.py` `_title_room(key)` compares the chart's own `winfo_height()` with `theme.px(CHART_TITLE_HEIGHT[key])` (fit 155 since W4-ui-budgets, wmap 120, diagram 120) and `_fit_titles` re-decides on `<Configure>`. Alignment at 1280 has the die map, the positions diagram and the fit; after a change to the status card, `walkN/1280x775/02-no-main.png`, `04-main.png` and `05-align-all.png` are each read for all three, and shots.txt says "die map drawn, positions drawn, fit drawn" or names the one that is not. In W3-ui-experiments walk5 read, with the wafers folded: "die map, positions (Row 0 to 29, T1 / T16), fit and candidates are all drawn. No Too small." `tests/ui/test_scope_rows.py` `BarFit` / `BarFit120` (one row, each control whole) and `SmallWindow` / `SmallWindow120` are such pairs; to fit the bar at 120 dpi, `semlab/ui/widgets/contextbar.py` took Care area from 14 to 9 characters, TEM from 18 to 15 and `GAP` from 16 to 12 px (1263 of 1280 px).

A test that asserts layout sets its own window size first (1920x1080 for the roomy case) and settles, so it never inherits the size the test before it left (L-427: a test after test_a inherited 1280x775 and read "cut" labels; a stub lesson, written from its What).

The legend of `semlab.plot.LineChart` lists emphasised series only and draws them thick, so a thin named line needs a no-value emphasised series for its entry, and a legend name over 28 letters is cut. Read a new named series in the rendered PNG legend, not only in the series list (L-460, a stub lesson, written from its What; no example from a run yet).

A test class that claims a display factor prints the factor in force in its say line, and is dropped when it is the same run: a "120 dpi" subclass of OwnerApp printed the same sizes as the 96 one and proved nothing about a second factor (L-497; stub, run 20261221-225557-446b4b; only 125 % is said now).

Lessons: L-102, L-110, L-128, L-261, L-286, L-304, L-427, L-460, L-497

### Say client or frame with every window size, write the root's winfo size into each walk's state.json, and set the size again after a helper that resizes before measuring

"1280x775" in tests/ui is the client, the window without its menu bar (`app.root.geometry("1280x775")`); the frame with its menu bar is then 800 px tall. A capture of the whole frame 775 px tall is a 750 px client, a different window. Every walk writes `root.winfo_width()` and `root.winfo_height()` into its state.json, and shots.txt and the handoff say "client" or "frame" with each size.

Why: in W6-ui-scope-rows walk3's capture called 1280x775 was 775 px tall with the menu bar, a 750 px client, and qa read it as 1280x775. In W6-ui-after-scope the probe at 120 dpi read the Positions diagram "Too small" only with that 750 px client (159 px under its title): the role and qa had looked at two different windows.

Example: `tests/ui/test_scope_rows.py` `SmallWindow` sets `app.root.geometry("1280x%d" % cls.HEIGHT)` with HEIGHT 775, "the window without its menu bar, as every test sizes it", and asserts `(root.winfo_width(), root.winfo_height()) == (1280, 775)`. A walk's state.json holds "window" with the root's winfo size beside the chart states.

A shot helper that cycles both sizes leaves the window at the last one: set the size again before any measuring that follows it.

Why (L-395): a helper that cycled both sizes left the window at the last size, and a later layout comparison read 2048 against 1920.

Lessons: L-296, L-395

### Keep a Configure-driven layout from rocking: reserve a toggling scroll bar's width, and run the whole tests/ui after the change; before changing a layout constant grep tests/ui for its owners, run them alone, read their printed sizes, and prefer fitting the content over growing the container

A handler bound to `<Configure>` (a fit, a fold, a sash refit) must not change the size it reads. The common loop is a scrolled column: its scroll bar shows, the column gets narrower and wraps taller, the bar goes, the column gets wider and shorter, for ever. Give the bar's grid column a minsize of the bar's width so the content's width never depends on the bar. Targeted tests and walks do not show such a loop; after any change to a `<Configure>` handler, run the whole tests/ui through `checks/builder-ui.py` before hand-back. When it hangs, faulthandler stacks show only `update`: write again a sitecustomize.py on PYTHONPATH that counts Tk callbacks per function and logs the sizes the looping handler reads.

Why: in W6-ui-small the Run row pinned under the Model setup canvas passed every targeted test and walk, then made test_tabs_e test_d36 hang at its first `idle()` after `select_tab("model")`; check1 to check9 failed on the 900 s limit. The setup column went 553 <-> 543 px wide and 584 <-> 601 px high in a 597 px canvas, about 7,000 Tk callbacks a minute; only the per-callback log named `_fit_setup`.

Example: `semlab/ui/tabs/model.py` `_fit_setup` keeps the bar's column with `outer.columnconfigure(1, minsize=sbw)`, so the setup pane is about 14 px (at 96 dpi) wider when no bar shows; check10 and check11 were green after it.

A layout constant (a column width, a minimum) is changed the same way: grep tests/ui for the number's owners, run those tests alone, read their printed sizes, and make the content fit before growing the container. L-454 (a stub lesson, written from its What): `SIDE_WIDE_MIN` widened from 415 to 440 to fix one clipped row broke D-59's layout, and only the tab's own tests had been read as passing.

For a new control, find the empty cell or flexible row first (the corner beside the x profile was an empty label) and run `test_layout_stable` before the captures: the contrast slider put in a bar row and under the picture broke layout tests twice, a label cut to 53 of 130 px and the mean picture 89 px against 108 (L-484; stub, run 20261221-173053-06b960).

Lessons: L-280, L-281, L-454, L-484

### Walk a fixture with more rows than a table's fold when the table grows with its rows

sample_data has at most 4 wafers, so a table whose height follows its rows (the Alignment status, a wafer list, the Registry role lines) never reaches its fold there. When such a table changes, walk as well a fixture with more rows than the fold, tools/synth's by_dataset (its Alignment status has 7 rows: 4 wafers and 3 TEM wafers with no csv), at 1280x775, and read every chart beside the table.

Why: in W5-ui-wafer-by walk1 on by_dataset at 1280x775 (100 %) gave the Alignment status table 7 rows, which squeezed the die map and the positions to "Too small"; every earlier walk on sample_data had passed.

Example: `semlab/ui/tabs/alignment.py` `STATUS_ROWS_HEIGHT = 760` (px at 100 %): only a tab that high gives the table more than four rows; below it the table scrolls (walk2: "at 1280 4 rows plus scroll, die map, positions and fit drawn").

Lessons: L-248

### Give each chart its own page, keep a line under a chart to one line that folds on a short card, and fold lists before squeezing a chart

Lay out for the short window first. A chart gets a page of its own behind a page bar before it shares a card; an empty note takes no room (`grid_remove`); options the user sets once fold behind a button or sit in a scrollable column; a list folds to its one current line and notes to the first one on a short tab; buttons stay narrow. A line under a chart is one line on a short tab, cut in the middle with the whole text on hover, and the row of a chart that is hidden gets weight 0 so the shown one takes the height. Text you move out of a chart (a caption field) goes to such a line, one that folds on a short card; after each move, walk again at the tightest setting (1280x775 at 120 dpi) and read the chart's `shown`.

Why: the first 1280 walk of the Model tab showed whole cards pushed off the bottom and its four result charts at "Too small" while every test passed; giving each chart its own page, removing empty notes and narrowing buttons fixed it. In W3-ui-experiments a two-line prune note under the coefficient bars left 2 of 3 bars at 1280; one line plus weight 0 on the hidden parity scatter's row gave 3 of 3 (which of the two mattered was not measured, so do both). In W4-ui-budgets the slope left the fit's caption for the line under the chart; at 1280x775 at 125 % the fit is 309 px wide, that line wrapped to two and took the caption's row, and the caption went out again until the line folded on a short Die card.

Example: `semlab/ui/tabs/model.py` hides `self.level_note` and `self.best_label` with `grid_remove()` when empty and below `RESULT_TWO_MIN` shows Parity | Features one at a time (`_fit_result`); the prune note is one line through `_fit_prune_note`, and the baselines line and first note through `_set_line` / `_fit_line` (cut, the whole text in a tooltip); `semlab/ui/widgets/segmented.py` `reflow(width)` wraps the page bar; `semlab/ui/tabs/experiments.py` folds the run list ("Show runs", `_fit_list`) and Model the notes ("All 5 notes", `_fill_notes`). Alignment's fit caption is two fields, `R2 = 0.99 (chance 0.04)   n = 400`, and `_fit_caption` folds the slope line with the positions' line on a short card; AlignmentRoomTest asserts the caption stands in `fit.shown.outside` and not in `left_out`.

Lessons: L-73, L-132, L-262

### Share one slot between texts that cannot show together, or use a title line, before reserving a row that is empty in most states

A fixed slot keeps the layout still between states (D-55), but a slot reserved for every line that might come is empty space in most states, taken from the chart. Before you reserve a new row, look for a slot the text can share with another text that never shows at the same time, or put it in a card's title line as a CutLabel with the whole text in its tooltip. Reserve a row only for text that shows in most states, and read the 1280x775 capture of every state afterwards.

Why: in W7-ui-layout-stable rooms for the cross note, the reference row and the busy words each gave the Model results card a 60 px empty band and a 3-row page bar at 1280/120; one shared row for the cross and reference lines, the level notes as CutLabels in the title lines and the page bar as the results card's title line brought the bar to 2 rows, with no box moving between states.

Example: `semlab/ui/tabs/model.py` keeps the cross and reference lines in one row as tall as its button, and the results card has no title word: its page bar is the title line. `semlab/ui/widgets/cutlabel.py` `CutLabel(master, text, cut="words"|"middle")` gives such a line its tooltip; tests/ui/test_layout_stable.py test_1 holds the `FIXED` boxes equal in every state.

Before adding a row to a pane in a fixed layout, list every row of the column with its height and what it says in the 1920x1080 capture, take room from existing blank slots (copy words of 3 lines, a label's spare line), and drop first a sentence that repeats a control or a tooltip. Measure `pos_plot` against `_min_plot` (about 160 px high at 125 %) in the layout test: a new Lines row squeezed the position plot to "Too small" at 1920x1080 (L-487), and a tall plot's room was a sum of blank slots (L-495). Both stubs, runs 20261221-193434-8a23a1 and 20261221-225557-446b4b.

Lessons: L-330, L-487, L-495

### Keep weight-0 columns, toolbars and a table's first columns inside 1280 at 125 %; size a new toolbar control from the layout test's measured need and take the gap from paddings, and move a table to the page's width when the least column widths exceed its pane; assert a control in a fixed-width column inside its pane with winfo_width >= winfo_reqwidth at 1920x1080 and 2048x1152, empty state too

A grid column of weight 0 grows to its widest child and pushes everything to its right off the window: size what goes in it for 1280 at the owner's 125 % (one button per line, `wraplength` on labels). A toolbar wider than the window gets a second row. In a table, the long free-text column goes last, so the short numeric columns the owner reads stay in view. Read the right edge of every 1280 capture.

A control added to an always-there toolbar is sized from the layout test's measured need (the cut report, e.g. "96 px of 102"), and the gap comes from paddings, not from a combobox width. When the sum of a table's least column widths exceeds its pane (a beside-the-table layout whose first column needed 225 px of 472 and the other five 352), column trimming cannot fit it: move the table to the page's width.

A fixed side column is the widest pane's own request, never a typed number. When you move width between columns (to give an image room), run `test_lines_rest` and `test_layout_stable` at once, and give the sentences more lines rather than more width.

Why (L-408, L-415): a narrower side column made to give the image 1100 px cut the sentences and the chart cell (test_lines_rest); a fixed side column cut buttons at 1280x775 that the pane's own request had widened.

Why: in W3-ui-flow two suggestion buttons per line widened column 0 of Alignment and cut every button on the right of the tab. In W3-ui-models walk1 at 1280 put the Models formula buttons and the status table's R2 here / Own best columns off the right edge while all 114 tests passed. Placing a new control in an always-there toolbar made the layout test report "96 px of 102" at once; and a beside-the-table layout had no column set that fitted, because a table that lacks 100 px cannot be saved by trimming columns.

Example: the Alignment status columns are ordered R2 here, check, Own best, then the long STR label, with `fit_columns()` after every fill; the head line wraps in the room left (`_wrap_status_head`).

A control in a fixed-width column is asserted inside its pane and given at least its request: `winfo_width() >= winfo_reqwidth()` and its right edge at most the pane's, at 1920x1080 and 2048x1152, in the empty state too (L-452, L-455, stub lessons, written from their What: the Strip spinbox was cut for two runs because W11-ui-recipe fixed the side column below the Refine row's request and no test compared a control's width with its request).

A Treeview requests the sum of its column widths, so wide content widens the pane: build a content-fitted tree inside a host frame sealed to its build-time size (`hscroll.host`/`seal`) and check pane widths in the layout tests (L-490). Measure requested sizes with `winfo_reqwidth` straight after a build, with no `update`, instead of pumping the event loop (L-491). Both stubs, run 20261221-210326-b209e5.

Lessons: L-104, L-123, L-370, L-371, L-408, L-415, L-452, L-455, L-490, L-491

### Give a new screen a layout class on a fixture that fills it, with empty, loading, loaded, error and long-name states, before it is called done

A new page gets its own layout test class on a fixture that fills it (images placed, channels extracted), and the class walks the empty, loading, loaded, error and long-name states at 1280x775, before the page is called done. A walk on a fixture that does not fill the page never shows its crowded rows.

Why: the first layout run of the new page found 5 D-55 faults on the placed fixture (the Extract channels, the empty text, the channel line, the info line and a crowded bar); the by_dataset walk never showed them, because it has no images.

Example: a class beside tests/ui/test_layout_stable.py that opens the page on the placed fixture and, for each state, asserts every box fits the 1280x775 client; write the state loop again for the new page.

Lessons: L-356

### Test a text fit against the label's drawn text and its style's padding, read the capture's last character, not only is_cut(), and give a text that must stay whole its own full-width row; read a text the owner must see in the 1920x1080 capture first and write it whole there, the long form in the tip

A fit test compares the label's drawn text against the room its style leaves, padding included, and the walk reads the last character of the text in the capture. A text that must stay whole (a note beside a Segmented) gets its own full-width row, and its test reads the cut state (`cut == []`), not just the text.

Why (L-419): a note beside a Segmented was cut in the whole run only; the text-only test passed.

Why: the status message counted as whole (is_cut False, qa's test passed on that) while its last letters were clipped in the pixels: CutLabel cut to `width - 4` and Status.TLabel pads 12 px each side. CutLabel now subtracts the padding.

Example: `semlab/ui/widgets/cutlabel.py` `CutLabel` on the status line: a test that sets a message as long as the room and reads the drawn text, then the capture of the bar's right end, beside `is_cut()`.

A text the owner must read in a fixed-room row is read in the 1920x1080 capture first and written short enough to be whole there, with the long form in the tip. L-450 (a stub lesson, written from its What): the Refine label was cut to "Best point: peak top ..." and the word "(default)" the owner asked to see was the part cut, while every test passed on the whole text.

Shorten data sentences for a fixed-line label and leave long lists to a tooltip, and run `measure` on the worst case (half ROI) before calling a label done: a sentence listing 15 rows ("1st, 2nd, ...") cut the fixed-line label (L-488; stub, run 20261221-193434-8a23a1).

Lessons: L-369, L-419, L-450, L-488

### Set fold thresholds and scale-grown minimums from the tab heights the walk measures, not from window sizes

A fold threshold compares `frame.winfo_height()` with `theme.px(THRESHOLD)`, and `theme.px` scales by the owner's 125 %. Read the tab's real height at both sizes in the walk and put the threshold between them; write both heights in the handoff. A minimum height that grows with the plot or interface scale grows by a share of the factor, and stays only after a 1280x775 walk at the larger scale shows every line and chart of the tab. Decide a fold by the frame's own height (`_fit_short`), never by the screen size.

Why (L-420): a short window (525 px page) cannot hold the page of 560 px; the screen size said nothing about it.

Why: the Experiments run list folded at 2048x1100 too: `theme.px(800)` is 1000 real px at 125 % and the tab there is about 915 px high, so a number thought of as "a window size" folded on both windows. It is `LIST_FOLD_HEIGHT = 640` now. In W3-ui-align-large the Model body's minimum raised by the full plot factor pushed the notes line out of the 1280x775 tab at plot 150 % (walk4); 0.3x the factor took the DIE canvas from 533x215 to 533x290 and kept the notes line.

Example: `semlab/ui/tabs/experiments.py` `short = self.frame.winfo_height() < theme.px(LIST_FOLD_HEIGHT)`; the same shape in `alignment.py` `OPTS_OPEN_HEIGHT` (800) and `model.py` `NOTES_OPEN_HEIGHT` (640). `model.py` `_body_min`, called from `on_plot_scale` (which `App.set_plot_scale` calls on each tab), sets the scale-grown minimum.

Lessons: L-111, L-199, L-420

### Keep one 1 px slave in a container whose children can all fold

A grid master whose slaves are all removed keeps the size it last had, so a Card whose list and filter both fold stays as high as before, empty. Grid one `ttk.Frame(parent, height=1)` that never folds into any container whose children can all `grid_remove`, and read the fold in a 1280x775 capture.

Why: in W3-ui-tabs-g the Experiments run list and its filter row folded together and the Card stayed 250 px high and empty in walk7.

Example: `semlab/ui/tabs/experiments.py` grids `ttk.Frame(lc.body, height=1)` under the run list ("one 1 px slave always stays"); `filter_row` and `list_host` then `grid_remove` together in `_fit_list`.

Lessons: L-188

### Measure again after each sash move in a bounded loop, and refit the sash on resize unless the user placed it

A sash placed to give a list N lines lands short, because the panes settle after the move. Measure the lines again after each move and move again, in a loop bounded to a few tries. Refit the sash on every `<Configure>` unless the user dragged it, and keep the user's place per layout.

Why: in W5-ui-meta-filter the Registry role list came out one line short after a single sash move, and after a resize the sash stayed where it was.

Example: `semlab/ui/tabs/registry.py` `_roles_room` measures and moves up to 3 times; `_fit_layout` refits after a resize, and the places are remembered as `registry.v`, `registry.v.roles` and `registry.v.wide` (`registry.h` / `registry.h.wide` for the side sash).

Lessons: L-257

### Set a label's font as a widget option and check any style change in a capture

The option database wins over a ttk style's font, so a style that sets `font` does nothing under `option_add("*Font", ...)`. Pass `font=` on the widget itself, and confirm a style or theme change in a capture of the walk.

Why: `option_add("*Font")` silently overrode the bold `Title.TLabel` style; every section title had always been plain, and no test reads a font.

Example: `semlab/ui/theme.py` `apply` calls `root.option_add("*Font", "TkDefaultFont")`; the Card title in `semlab/ui/widgets/card.py` is bold through its own `font=` option. Card styles come in through `root.option_add("*Card*<class>.style", ...)`, so an explicit grey style under a Card needs `card.paint(widget)` after a rebuild (D-24).

Lessons: L-74

### When a chart is squashed or says Too small, read the row weights, the spare height, every rowconfigure of that row and the pane's request against its host's height at both sizes before touching sizes

Read first how the host shares its spare height: the row weights and the blank under the pane. A pane gridded nsew in a host that is too small gets squeezed and a row is cut, so compare the pane's `winfo_reqheight()` with its host's height at 1280x775 and 2048x1152. When a size is set at build, grep for every `rowconfigure` of that row (a branch of `_show_side` can reset its minsize), and assert in a test that the chart is not "Too small".

Why: a branch of `_show_side` reset the row's minsize that the build had set, so a chart said "Too small" (L-389); the chart's cell was only 156 px because the pane host shared the spare height 1:1 with the chart, with the Advanced room gone from the pane (L-393); a pane gridded nsew in a too-small host was squeezed and a row cut (L-388).

Example: `semlab/ui/tabs/placing.py` `_show_side`: `grep -n "rowconfigure" semlab/ui/tabs/placing.py` lists every place that sets a row's weight or minsize before you change one.

Lessons: L-388, L-389, L-393

### On a crowded bar line give the flexible label a small chars request instead of squeezing its neighbours, and run test_layout_stable at once after changing a bar label's chars

The layout test counts a label cut when its request exceeds the width it is granted, so shrinking the neighbours made the cut worse before it got better. Give the flexible label a small request (`chars`). Widening a fixed-width label can push the bar out of its segment at 1280x775: run `tests/ui/test_layout_stable.py` right after changing a bar label's chars.

Why: shrinking neighbours made the cut worse (L-383); widening a fixed-width label pushed the 1280x775 bar out of its segment (L-391).

Example: `tests/ui/test_layout_stable.py` `LayoutStable` `test_4_no_label_is_narrower_than_its_text` and `test_3_nothing_ends_outside_its_parent` report the cut and the overflow.

Lessons: L-383, L-391

## Before hand-back

- The handoff lists the 1280x775 (96 and 120 dpi) and 2048x1152 captures of every tab the change touched and, per capture, the state of every chart, the right edge and every list; no "Too small" at 1280x775. A table that grows with its rows was walked on by_dataset too.
- Every size in the handoff says client or frame; each walk's state.json holds the root's winfo size.
- A fit test you added or changed runs at 96 and 120 dpi; after a change to a `<Configure>` handler the whole tests/ui ran.
- Any fold threshold you set names the two tab heights it was chosen between.
- `py -3.12 -I checks\builder-ui.py` ends OK (the Card test tests/ui/test_model.py `SetupTest.test_every_section_is_a_card_with_nothing_grey_inside` included).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- The role's playbook Gotchas (D-24 Card, ttk button minimum width, the short window).
