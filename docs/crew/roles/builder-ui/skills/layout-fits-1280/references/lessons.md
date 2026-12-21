# Lessons behind lessons-builder-ui-layout-fits-1280

## L-73 — 2026-12-15 — [crew-builder-ui] The first 1280 walk showed whole cards pushed off the bottom a
- What: [crew-builder-ui] The first 1280 walk showed whole cards pushed off the bottom and charts at "Too small", while every test passed => rule: walk 1280x775 after any layout change and give each chart its own page before squeezing four on one.
- Why: the 1280x775 window is short; the Model tab pushed whole cards off the bottom and drew four result charts so small they read "Too small", and no test measures that
- How to apply: after any layout change walk 1280x775 first; give each chart its own page (a Segmented page bar) before putting several on one, let empty notes `grid_remove`, and keep buttons narrow (`width=-6`)
- Rule: After any layout change walk 1280x775 and give each chart its own page before squeezing several on one
- Source: handoff-rule of run 20261214-230924-74cf4c#a288a806e3

## L-74 — 2026-12-15 — [crew-builder-ui] `option_add("*Font")` silently overrode the bold section-title
- What: [crew-builder-ui] `option_add("*Font")` silently overrode the bold section-title style, so every Title.TLabel had always been plain => rule: set a label's font as a widget option, and check a style change in a capture.
- Why: an option-database font (`option_add("*Font", ...)`) wins over a ttk style's font, so the bold `Title.TLabel` style never showed and every section title had always been plain; no test reads a font
- How to apply: pass `font=` on the widget itself (the Card title does), and confirm any style or theme change in a capture of the walk, not by reading the style table
- Rule: Set a label's font with font= on the widget, because option_add("*Font") overrides a style's font; check every style change in a capture
- Source: handoff-rule of run 20261214-230924-74cf4c#ec7eedb034

## L-102 — 2026-12-15 — [crew-builder-ui] Each fix of the 1280 Alignment layout moved "Too small" to ano
- What: [crew-builder-ui] Each fix of the 1280 Alignment layout moved "Too small" to another chart (fit, then die map; at 2048 the pooled line did it) => rule: after a layout change, walk both sizes and read every chart of every step, including the transient lines (pooled best, suggestions, options open).
- Why: in W3-ui-flow each 1280x775 fix of the Alignment layout moved "Too small" to another chart (the fit, then the die map; at 2048 the pooled line took a row), and it took ten walks (walk1..walk10); two runs later (W3-ui-models) the Positions diagram and the die map still read "Too small" at 1280, because each walk was read for the chart just changed (runs 20261215-012318-52892a, 20261215-025647-35ffeb)
- How to apply: after a layout change, open every capture of the tab at 1280x775 and 2048x1100 and write each chart's state in shots.txt, the transient states too (pooled best, suggestions, options open, status table shown); "Too small" anywhere at the reference size is a failed walk, fixed before hand-back, not a line under left
- Rule: Read every chart of every capture of the tab at both sizes, not only the one changed; "Too small" at 1280x775 fails the walk
- Source: handoff-rule of run 20261215-012318-52892a#5f112b20ae

## L-104 — 2026-12-15 — [crew-builder-ui] Two suggestion buttons per line widened column 0 beyond the 12
- What: [crew-builder-ui] Two suggestion buttons per line widened column 0 beyond the 1280 window and cut every right-hand button => rule: content in a weight-0 grid column must fit the narrowest window; check the right edge of each 1280 capture.
- Why: in W3-ui-flow the Alignment suggestions put two buttons per line in a weight-0 grid column; at 1280 the column grew past the window and cut every button on the right of the tab, which no test reads (run 20261215-012318-52892a)
- How to apply: size content of a weight-0 grid column (button rows, suggestion lists, labels without wraplength) for the 1280 window at 125 %, one button per line or wrapped; Read the right edge of every 1280 capture
- Rule: Fit a weight-0 column, a toolbar and a table's leading columns inside 1280 at 125 %: free text last, a second toolbar row
- Source: handoff-rule of run 20261215-012318-52892a#4b86cb9ae5

## L-110 — 2026-12-15 — [crew-builder-ui] walk1 at 1280x775 showed the new Predict page with a "Too smal
- What: [crew-builder-ui] walk1 at 1280x775 showed the new Predict page with a "Too small" wafer map and an Output table with no rows, while all 11 new tests passed => rule: a new page gets its 1280 walk before its tests are called done; fold lists and notes on a short tab first.
- Why: in W3-ui-tabs-c the 11 new Predict tests passed while walk1 at 1280x775 showed a "Too small" wafer map and an Output table with no rows; the run-list fold, the notes fold and the one-line Output toolbar came from that walk (run 20261215-021305-91c45e)
- How to apply: walk a new page or tab at 1280x775 before calling its tests done; on a short tab fold lists to one line and notes to the first ("Show runs", "All 6 notes") before a chart is shrunk
- Rule: Read every chart of every capture of the tab at both sizes, not only the one changed; "Too small" at 1280x775 fails the walk
- Source: handoff-rule of run 20261215-021305-91c45e#9eed461c60

## L-111 — 2026-12-15 — [crew-builder-ui] The run list folded at 2048x1100 too, because `theme.px(800)`
- What: [crew-builder-ui] The run list folded at 2048x1100 too, because `theme.px(800)` is 1000 real px at the owner's 125 % and the tab is about 915 => rule: set fold thresholds from the real tab heights the walk measures, not from window sizes in 100 % px.
- Why: the Experiments run list folded at 2048x1100 as well as at 1280, because `theme.px(800)` is 1000 real px at the owner's 125 % and the tab there is about 915 px high; `LIST_FOLD_HEIGHT` is 640 now (run 20261215-021305-91c45e)
- How to apply: read the tab's real height at both sizes in the walk (`frame.winfo_height()`), choose the threshold between the two, compare against `theme.px(THRESHOLD)`, and write both heights in the handoff
- Rule: Set fold thresholds from the tab heights the walk measures at 125 %, not from window sizes in 100 % px
- Source: handoff-rule of run 20261215-021305-91c45e#ac02d89850

## L-123 — 2026-12-15 — [crew-builder-ui] walk1 at 1280 put the formula buttons and the status table's R
- What: [crew-builder-ui] walk1 at 1280 put the formula buttons and the status table's R2 / Own best columns off the right edge, while all tests passed => rule: a long free-text column goes last in a table, and a toolbar wider than 1280 at 125 % gets a second row before the tests are called done.
- Why: in W3-ui-models walk1 at 1280 put the Models formula buttons and the Alignment status table's R2 here / Own best columns off the right edge while all 114 tests passed; the status columns were reordered so the long STR label comes last (run 20261215-025647-35ffeb)
- How to apply: put a long free-text column last in a table; give a toolbar wider than 1280 at 125 % a second row; Read the right edge of the 1280 capture before calling the tests done
- Rule: Fit a weight-0 column, a toolbar and a table's leading columns inside 1280 at 125 %: free text last, a second toolbar row
- Source: handoff-rule of run 20261215-025647-35ffeb#96afae3c2b

## L-128 — 2026-12-15 — [crew-builder-ui] walk1 at 1280 showed "Too small" on Alignment and a squeezed E
- What: [crew-builder-ui] walk1 at 1280 showed "Too small" on Alignment and a squeezed Experiments summary while every test passed => rule: a layout change is done only after the 1280 walk is read chart by chart.
- Why: in W3-ui-experiments (run 20261215-034331-9bc012) every test passed while walk1 at 1280x775 showed "Too small" on Alignment's charts and a squeezed Experiments summary; five walks later walk5 showed the die map, positions, fit and candidates all drawn. The same fault as L-102 and L-110, a third run in a row
- How to apply: after any layout change, read every chart of the tab in the 1280x775 capture and write its state in shots.txt; "Too small" there fails the walk and is fixed in the same run
- Rule: Read every chart of every capture of the tab at both sizes, not only the one changed; "Too small" at 1280x775 fails the walk
- Source: handoff-rule of run 20261215-034331-9bc012#6192196970

## L-132 — 2026-12-15 — [crew-builder-ui] A two-line prune note under the bars left 2 of 3 bars at 1280;
- What: [crew-builder-ui] A two-line prune note under the bars left 2 of 3 bars at 1280; one line plus weight 0 on the hidden scatter's row gave 3 of 3 (which of the two mattered is not measured) => rule: a line under a chart is one line on a short tab, and a hidden chart's row weight goes to 0.
- Why: on the Model Result page at 1280x775 (E-161) the two-line prune note took the room of a coefficient bar, 2 of 3 bars were drawn; with the note on one line, cut in the middle with the whole text on hover, and weight 0 on the row of the hidden parity scatter, all 3 showed (W3-ui-experiments, run 20261215-034331-9bc012)
- How to apply: on a short tab a note under a chart is one line cut in the middle (`tooltip.ellipsize_middle`, whole text in a tooltip; model.py `_fit_prune_note`, `_set_line` / `_fit_line`); a chart that is hidden gets `rowconfigure(row, weight=0)` so the shown one takes the height
- Rule: On a short tab keep a line under a chart to one line and give a hidden chart's row weight 0
- Source: handoff-rule of run 20261215-034331-9bc012#e554d04d7e

## L-188 — 2026-12-15 — [crew-builder-ui] Hiding every slave of a grid master (the run list and its filt
- What: [crew-builder-ui] Hiding every slave of a grid master (the run list and its filter) left the Card at its old 250 px height => rule: a container whose children all fold keeps one 1 px slave.
- Why: a grid master with no slaves left keeps the size it last had; when the Experiments run list and its filter row both folded, the Card stayed 250 px high and empty in walk7 (run 20261215-105254-03ec36)
- How to apply: in a container whose children can all `grid_remove`, grid one `ttk.Frame(parent, height=1)` that never folds, as `semlab/ui/tabs/experiments.py` does under the run list ("one 1 px slave always stays"), and read the fold in a 1280x775 capture
- Rule: Keep one 1 px slave in a grid container whose children can all fold, so it gives its height back
- Source: handoff-rule of run 20261215-105254-03ec36#35c734638f

## L-199 — 2026-12-15 — [crew-builder-ui] Raising the Model body minimum by the full plot factor pushed
- What: [crew-builder-ui] Raising the Model body minimum by the full plot factor pushed the notes line out of a 1280x775 tab => rule: a minimum height that grows with a scale is checked on the walk at 1280x775 before it stays.
- Why: at plot 150 % on 1280x775 the Model body's minimum raised by the full plot factor pushed the notes line out of the tab (walk4); 0.3x the factor took the DIE canvas from 533x215 to 533x290 and kept the notes line (run 20261215-121615-31e804)
- How to apply: a minimum size that follows the plot or interface scale (`semlab/ui/tabs/model.py` `_body_min`, called from `on_plot_scale`) grows by a share of the factor; walk 1280x775 at the larger scale and read every line and chart of the tab before the number stays
- Rule: Check a minimum height that grows with a scale on the 1280x775 walk before it stays
- Source: handoff-rule of run 20261215-121615-31e804#721ed33e1c

## L-248 — 2026-12-15 — [crew-builder-ui] The 7-row alignment table at 1280x775 at 100 % squeezed two ch
- What: [crew-builder-ui] The 7-row alignment table at 1280x775 at 100 % squeezed two charts to "Too small". sample_data never has more than 4 rows => rule: walk a fixture with more wafers than the tables' fold rows (by_dataset) whenever a table grows with its rows.
- Why: in W5-ui-wafer-by (run 20261215-175933-1bd614) walk1 on the by_dataset fixture at 1280x775 (100 %) gave the Alignment status table 7 rows, which squeezed the die map and the positions to "Too small"; sample_data has at most 4 wafers, so every earlier walk passed. The table now takes more than 4 rows only on a tab of `STATUS_ROWS_HEIGHT` (760 px at 100 %)
- How to apply: when a table's height grows with its rows (wafers, status, role lines), walk as well a fixture with more rows than the table's fold (tools/synth by_dataset) at 1280x775 and read every chart beside it
- Rule: When a table grows with its rows, also walk a fixture with more wafers than its fold rows (by_dataset) at 1280x775
- Source: handoff-rule of run 20261215-175933-1bd614#9515edcc8d

## L-257 — 2026-12-15 — [crew-builder-ui] The role list came out one line short after a single sash move
- What: [crew-builder-ui] The role list came out one line short after a single sash move, and the sash did not refit on resize => rule: measure again after each sash move (bounded loop), and refit on every <Configure> unless the user placed the sash.
- Why: in W5-ui-meta-filter (run 20261215-191058-7f5647) the Registry role list came out one line short after a single sash move, because the panes settle after the move, and after a resize the sash stayed where it was; `registry.py` `_roles_room` now measures again up to 3 times and `_fit_layout` refits after a resize unless the user placed the sash
- How to apply: after moving a sash to give a list N lines, measure the lines again and move again in a loop bounded to a few tries; refit on each `<Configure>` unless the user dragged the sash, whose place is kept per layout (`registry.v`, `registry.v.roles`, `registry.v.wide`)
- Rule: After a sash move measure again in a bounded loop, and refit the sash on every <Configure> unless the user placed it
- Source: handoff-rule of run 20261215-191058-7f5647#13094accee

## L-261 — 2026-12-16 — [crew-builder-ui] qa's "too small at 1280x775" did not show in my 1280x775 walk
- What: [crew-builder-ui] qa's "too small at 1280x775" did not show in my 1280x775 walk at 96 dpi; qa's App runs at this machine's 125 % => rule: a room finding from a qa log is walked at 1280x775 at both 96 and 120 dpi before it is called fixed or not reproduced.
- Why: in W4-ui-budgets (run 20261215-203037-623463) qa reported the Features wafer maps and the Stability heat map "too small" at 1280x775; the role's walk at 96 dpi drew them, and only at 120 dpi, the 125 % qa's App runs at on this machine, did the six maps (161 x 237 px) and the heat map (528 x 150 px) say "too small"
- How to apply: walk a qa room finding at 1280x775 at both 96 and 120 dpi (tests/ui/test_tabs.py `ProjectApp.DPI`, or the walk's `winfo_fpixels` patch) before calling it fixed or not reproduced; its test runs in both classes (`AlignmentRoomTest` at 96, `AlignmentRoom125Test` at 120)
- Rule: Walk a room finding from qa at 1280x775 at both 96 and 120 dpi before calling it fixed or not reproduced
- Source: handoff-rule of run 20261215-203037-623463#e13e4f2dbd

## L-262 — 2026-12-16 — [crew-builder-ui] Moving the slope to the line under the fit made that line wrap
- What: [crew-builder-ui] Moving the slope to the line under the fit made that line wrap at 309 px and the caption went out again => rule: text moved out of a chart goes to a line that folds on a short card, and the walk is rerun at the tightest setting after each move.
- Why: in W4-ui-budgets (run 20261215-203037-623463) the slope left the fit's "R2 =" caption for the line under the chart; at 1280x775 at 125 % the fit is 309 px wide, that line wrapped to two lines and took the caption's row, so the caption went out again. The line now folds on a short Die card, as the positions' line already did
- How to apply: text moved out of a chart goes to a line that folds on a short card or is cut with a tooltip; after each move rerun the walk at the tightest setting (1280x775 at 120 dpi) and read the chart's `shown` (caption in `outside`, nothing in `left_out`)
- Rule: Text moved out of a chart goes to a line that folds on a short card, and the walk is rerun at the tightest setting after each move
- Source: handoff-rule of run 20261215-203037-623463#5efd3b1d4b

## L-280 — 2026-12-16 — [crew-builder-ui] The pinned Run row passed every targeted test and every walk,
- What: [crew-builder-ui] The pinned Run row passed every targeted test and every walk, but made the full tests/ui hang in another module's test; its stack showed only `update` => rule: after a change to a <Configure>-driven layout, run the whole tests/ui before hand-back, and when it hangs log the callbacks per function and the handler's sizes.
- Why: in W6-ui-small (run 20261216-095507-c64356) the Run row pinned under the Model setup canvas made test_tabs_e test_d36 hang at its first `idle()` after `select_tab("model")`, and check1 to check9 failed on the 900 s limit. The setup column went back and forth, about 7,000 Tk callbacks a minute (553 <-> 543 px wide, 584 <-> 601 px high in a 597 px canvas). faulthandler stacks showed only `update`; a sitecustomize on PYTHONPATH that counted callbacks per function and logged the handler's sizes named `_fit_setup`.
- How to apply: after any change to a handler bound to `<Configure>` (a fit, a fold, a sash refit), run the whole tests/ui through `checks/builder-ui.py` before hand-back, not only the targeted tests. When it hangs, write again a sitecustomize.py on PYTHONPATH that wraps Tk callbacks, counts them per function and logs the sizes the looping handler reads; then make the handler's output stop changing its own input.
- Rule: After a change to a Configure-driven layout run the whole tests/ui before hand-back, and log callbacks per function and the handler's sizes when it hangs
- Source: handoff-rule of run 20261216-095507-c64356#42a74ba74b

## L-281 — 2026-12-16 — [crew-builder-ui] A scrolled column whose scroll bar comes and goes changed its
- What: [crew-builder-ui] A scrolled column whose scroll bar comes and goes changed its own width, and with wrapping lines near the fold it never settled. => rule: a canvas column with a scroll bar that toggles keeps the bar's width reserved, so its width never depends on the bar.
- Why: in W6-ui-small (run 20261216-095507-c64356) the Model setup column's scroll bar came, the column got narrower and its lines wrapped taller; then the bar went, the column got wider and shorter, and so on for ever: the hang of L-280. With the bar's column kept, check10 and check11 were green.
- How to apply: a canvas column whose scroll bar shows and hides gives the bar's grid column a minsize of the bar's width, as `semlab/ui/tabs/model.py` `_fit_setup` does (`outer.columnconfigure(1, minsize=sbw)`), so the content's width never depends on whether the bar shows; the pane is then about 14 px (at 96 dpi) wider when no bar shows.
- Rule: Reserve a toggling scroll bar's width in its grid column, so a scrolled column's width never depends on the bar
- Source: handoff-rule of run 20261216-095507-c64356#f2e54886a7

## L-286 — 2026-12-16 — [crew-builder-ui] Adding the Rows control pushed the top bar to two rows at 1280
- What: [crew-builder-ui] Adding the Rows control pushed the top bar to two rows at 1280x775/120, and the Alignment charts below then read "Too small"; the 96 dpi bar-fit test did not see it => rule: when a control is added to the top bar, run the bar-fit test at 120 dpi as well as 96.
- Why: in W6-ui-scope-rows (run 20261216-151353-0538b2) the bar asked 1355 px at 1280x775/120 and took two rows, 36 px taken from the tabs, while at 96 dpi it asked 996 px; Care area went from 14 to 9 characters, TEM from 18 to 15 and the gap from 16 to 12 px before it fitted in one row (1263 of 1280 px).
- How to apply: a control added to the top bar (`semlab/ui/widgets/contextbar.py`) is tested by `tests/ui/test_scope_rows.py` `BarFit` and `BarFit120` (one row, each control whole); any new fit test gets a 120 dpi subclass beside its 96 one, as `SmallWindow120` and `AlignmentRoom125Test` do.
- Rule: Run every fit test of the top bar or a room at 120 dpi as well as 96
- Source: handoff-rule of run 20261216-151353-0538b2#b523b1c7f2

## L-296 — 2026-12-16 — [crew-builder-ui] My walk3 capture was 775 px with its menu bar (a 750 px client
- What: [crew-builder-ui] My walk3 capture was 775 px with its menu bar (a 750 px client), and qa read it as 1280x775 => rule: every walk writes the root's winfo size into its state.json, and I say "client" or "frame" with a size.
- Why: in W6-ui-after-scope (run 20261216-180211-3e81fb) the probe at 120 dpi read the Alignment Positions diagram "Too small" only with a 750 px client (159 px under its title); the earlier walk3 capture called 1280x775 was 775 px tall with the menu bar, a 750 px client, so qa and the role had looked at different windows. The frame with its menu bar is 800 px at a 775 px client.
- How to apply: every walk writes `root.winfo_width()` and `root.winfo_height()` (the client) into its state.json, and shots.txt and the handoff say "client" or "frame" with each size; in tests/ui, 1280x775 is the client (`app.root.geometry("1280x775")`, `tests/ui/test_scope_rows.py` `SmallWindow`).
- Rule: Write the root's winfo size into every walk's state.json and say client or frame with each size
- Source: handoff-rule of run 20261216-180211-3e81fb#7d0d289f66

## L-304 — 2026-12-16 — [crew-builder-ui] My first 96 dpi walk showed the Predict Radius chart without l
- What: [crew-builder-ui] My first 96 dpi walk showed the Predict Radius chart without legend or caption under the Experiments run list; every test ran at the default size => rule: a new chart is walked at 1280x775/96 too, and its `shown.left_out` is read in the walk log, not only its `what`.
- Why: every test of the new Predict Radius chart ran at the default window size, so they passed while the first walk at 1280x775/96 showed the Experiments run list and notes open over Predict and the chart kept a 60 px plot with its legend and caption left out; `experiments.PREDICT_FOLD_HEIGHT` = 760 fixed it, found only by the walk (run 20261216-210834-3eeb71).
- How to apply: walk every new chart at 1280x775 at 96 dpi as well as 120, and read the chart's `shown.left_out` (in test_state, e.g. the Model parity `left_out`) in the walk log, not only its `what`; a non-empty `left_out` at the reference size is a failed walk.
- Rule: Walk a new chart at 1280x775 at 96 dpi too, and read its shown.left_out in the walk log, not only its what
- Source: handoff-rule of run 20261216-210834-3eeb71#ce5195cd54

## L-330 — 2026-12-17 — [crew-builder-ui] Reserving room for every line that might come (cross note, ref
- What: [crew-builder-ui] Reserving room for every line that might come (cross note, reference row, busy words) gave the Model chart a 60 px empty band and a 3-row page bar at 1280 => rule: when a reserved room would be empty in most states, share one slot between texts that cannot show together, or put them in a title line, before reserving a new row.
- Why: in W7-ui-layout-stable (D-55, run 20261217-005115-5e7748) fixed slots for every line that might come made the Model results card hold a 60 px empty band and a 3-row page bar at 1280/120; sharing one row between the cross note and the reference row, and making the page bar the card's title line, brought it to 2 rows with nothing moving between states.
- How to apply: when a fixed slot would be empty in most states, first share one slot between texts that cannot show together (the cross and reference rows in `semlab/ui/tabs/model.py`), or put the text in a title line as a CutLabel; reserve a new row only for text that shows in most states, and read the 1280x775 capture of every state after.
- Rule: When a reserved room would be empty in most states, share one slot between texts that cannot show together, or put them in a title line, before reserving a new row
- Source: handoff-rule of run 20261217-005115-5e7748#5d1bd37089

## L-356 — 2026-12-17 — [crew-builder-ui] The first layout run of the new page found 5 D-55 faults on th
- What: [crew-builder-ui] The first layout run of the new page found 5 D-55 faults on the placed fixture: the Extract channels, the empty text, the channel line, the info line and a crowded bar. The by_dataset walk never showed them, because it has no ima [cut here: 3 of 403 characters] => rule: a new screen gets a layout class on a fixture that fills it, with empty, loading, loaded, error and long-name states, before it is called done.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080324-1874eb#9aba6bd767

## L-369 — 2026-12-17 — [crew-builder-ui] The status message counted as whole (is_cut False, qa's test p
- What: [crew-builder-ui] The status message counted as whole (is_cut False, qa's test passed on that) while its last letters were clipped in the pixels: CutLabel cut to `width - 4` and Status.TLabel pads 12 px each side => rule: a text-fit test compares the label's drawn text against its style's padding too (CutLabel now subtracts it); read the capture's last character, not only is_cut().
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-113040-2c125b#a357f079d1

## L-370 — 2026-12-17 — [crew-builder-ui] A beside-the-table layout had no column set that fitted (the f
- What: [crew-builder-ui] A beside-the-table layout had no column set that fitted (the first column needed 225 px of 472 and the other five 352): column trimming alone cannot fix a table that lacks 100 px => rule: when the sum of the least widths exceeds the pane, move the table to the page's width instead of squeezing columns.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-113040-2c125b#ac6732e2f3

## L-371 — 2026-12-17 — [crew-builder-ui] Placing a new control in an always-there toolbar made the layo
- What: [crew-builder-ui] Placing a new control in an always-there toolbar made the layout test report "96 px of 102" at once => rule: size a new toolbar control from the layout test's measured need (the cut report) and take the gap from paddings, not from a combobox width.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-113040-2c125b#36bff086d0

## L-383 — 2026-12-17 — [crew-builder-ui] The layout test counts a label cut when its request exceeds it
- What: [crew-builder-ui] The layout test counts a label cut when its request exceeds its width, so shrinking neighbours made the cut worse before it got better (it measures the granted width) => rule: for a crowded bar line give the flexible label a small request (`chars`) instead of squeezing every other box.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#d9f6115eb7

## L-388 — 2026-12-18 — [crew-builder-ui] A pane gridded nsew in a host that is too small gets squeezed
- What: [crew-builder-ui] A pane gridded nsew in a host that is too small gets squeezed and a row is cut => rule: compare the pane's winfo_reqheight with its host's height at both sizes.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#039034655f

## L-389 — 2026-12-18 — [crew-builder-ui] A branch of _show_side reset the row's minsize that the build
- What: [crew-builder-ui] A branch of _show_side reset the row's minsize that the build had set, so a chart said "Too small" => rule: when a layout setting is set at build, grep for every rowconfigure of that row and assert the chart is not "Too small" in a test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#448ea7f44f

## L-391 — 2026-12-18 — [crew-builder-ui] Widening a fixed-width label pushed the 1280x775 bar out of it
- What: [crew-builder-ui] Widening a fixed-width label pushed the 1280x775 bar out of its segment => rule: after changing a bar label's chars, run test_layout_stable at once.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#843d0e202c

## L-393 — 2026-12-18 — [crew-builder-ui] The chart's cell was only 156 px with the Advanced room gone f
- What: [crew-builder-ui] The chart's cell was only 156 px with the Advanced room gone from the pane because the pane host shared the spare height 1:1 with the chart => rule: when a chart is "squashed", read the row weights and the spare height first (the blank under the pane), then the requests.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-051701-b85f0c#5f147f31fa

## L-395 — 2026-12-18 — [crew-builder-ui] A shot helper that cycles both sizes left the window at the la
- What: [crew-builder-ui] A shot helper that cycles both sizes left the window at the last size and a later layout comparison read 2048 against 1920 => rule: after a helper that resizes, set the size again before measuring.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-051701-b85f0c#1622e66593

## L-408 — 2026-12-18 — [crew-builder-ui] A narrower side column to give the image 1100 px cut the sente
- What: [crew-builder-ui] A narrower side column to give the image 1100 px cut the sentences and the chart cell (test_lines_rest) => rule: when moving width between columns, run test_lines_rest and test_layout_stable at once, and give the sentences lines (3) rather than width.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-065618-a2f19f#716e306384

## L-415 — 2026-12-18 — [crew-builder-ui] A fixed side column cut buttons at 1280x775 that the pane's ow
- What: [crew-builder-ui] A fixed side column cut buttons at 1280x775 that the pane's own request had widened => rule: a fixed column is the widest pane's request, never a typed number.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#ad86d48ff4

## L-419 — 2026-12-18 — [crew-builder-ui] A note beside a Segmented was cut in the whole run only => rul
- What: [crew-builder-ui] A note beside a Segmented was cut in the whole run only => rule: a text that must stay whole gets its own full-width row, and the test reads the cut state (`cut == []`), not just the text.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#1ecb33b251

## L-420 — 2026-12-18 — [crew-builder-ui] A short window (525 px page) cannot hold the page of 560 px =>
- What: [crew-builder-ui] A short window (525 px page) cannot hold the page of 560 px => rule: decide the fold by the frame's own height (`_fit_short`), not by the screen size.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#f992356f5a

## L-427 — 2026-12-18 — [crew-builder-ui] A test after test_a inherited the 1280x775 window and read "cu
- What: [crew-builder-ui] A test after test_a inherited the 1280x775 window and read "cut" labels => rule: a test that asserts layout sets its own size first (1920x1080) and settles.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-124143-b96507#0a60441b6d

## L-450 — 2026-12-19 — [crew-builder-ui] My first Refine capture showed the new label cut to "Best poin
- What: [crew-builder-ui] My first Refine capture showed the new label cut to "Best point: peak top ..." (the word "(default)" the owner asked to see was the part cut), while all the tests passed on the whole text => rule: a text the owner must read in a fixed-room row is read in the 1920 x 1080 capture first and written short enough to be whole there, the long form in the tip.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-102227-b26744#7e5e226e85

## L-452 — 2026-12-19 — [crew-builder-ui] The Strip spinbox was cut for two runs because W11-ui-recipe f
- What: [crew-builder-ui] The Strip spinbox was cut for two runs because W11-ui-recipe fixed the side column's width (a pane takes what it is given) below the Refine row's request, and no test compa [cut here: 40 of 440 characters] => rule: a control in a fixed-width column is asserted inside its pane and given at least its request (`winfo_width >= winfo_reqwidth`, right edge <= pane's) at 1920x1080 and 2048x1152, in the empty state too.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-111743-3db7eb#cacbff37e1

## L-454 — 2026-12-19 — [crew-builder-ui] I widened a fixed layout constant (`SIDE_WIDE_MIN` 415 to 440)
- What: [crew-builder-ui] I widened a fixed layout constant (`SIDE_WIDE_MIN` 415 to 440) to fix one clipped row, read only the tests of the tab's own files as passing, and broke D-59's [cut here: 45 of 445 characters] => rule: before a change to a layout constant (a column width, a minimum) grep tests/ui for the number's owners, run those tests alone, read their printed sizes, and prefer making the content fit over growing the container.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-114514-3858df#5374a7524d

## L-455 — 2026-12-19 — [crew-builder-ui] The Strip spinbox was cut because W11-ui-recipe fixed the side
- What: [crew-builder-ui] The Strip spinbox was cut because W11-ui-recipe fixed the side column below the Refine row's request and no test compared a control's width with its request => rule: a control in a fixed-width column is asserted inside its pane and given at least its request (`winfo_width >= winfo_reqwidth`) at 1920x1080 and 2048x1152, empty state too.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-114514-3858df#4e7480c182

## L-460 — 2026-12-21 — [crew-builder-ui] The legend of `semlab.plot.LineChart` lists emphasised series
- What: [crew-builder-ui] The legend of `semlab.plot.LineChart` lists emphasised series only and draws them thick, so a thin named line needs a no-value emphasised series for its entry, and a legend name over 28 letters is cut => rule: check a new named series in the rendered PNG legend, not only in the series list, and keep its name under 28 letters.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-234847-79a615#e066741783

## L-484 — 2026-12-21 — [crew-builder-ui] The first fix put the contrast slider in a bar row and a row u
- What: [crew-builder-ui] The first fix put the contrast slider in a bar row and a row under the picture; both broke layout tests (a label cut to 53 of 130 px, the mean picture 89 px against 108) => rule: for a new control find the empty cell or flexible row first (the corner beside the x profile was an empty label), run `test_layout_stable` before the captures.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173053-06b960#b2422cada8

## L-487 — 2026-12-21 — [crew-builder-ui] A new row in the Lines pane squeezed the position plot to "Too
- What: [crew-builder-ui] A new row in the Lines pane squeezed the position plot to "Too small" at 1920x1080 and the first answer (a frame beside the counts lab [cut here: 17 of 417 characters] => rule: before adding a row to a pane in a fixed layout, list the existing blank slots (copy words 3 lines, a label's spare line) and take room from them, and measure `pos_plot` against `_min_plot` (about 160 px high at 125 %) in the layout test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-193434-8a23a1#951dd1dc31

## L-488 — 2026-12-21 — [crew-builder-ui] A sentence from the data layer listing 15 rows ("1st, 2nd, ...
- What: [crew-builder-ui] A sentence from the data layer listing 15 rows ("1st, 2nd, ...") cut the fixed-line label => rule: shorten data sentences for a fixed-line label (leave long lists to a tooltip) and run `measure` on the worst case (half ROI) before calling a label done.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-193434-8a23a1#8011236540

## L-490 — 2026-12-21 — [crew-builder-ui] A Treeview requests the sum of its column widths, so wide cont
- What: [crew-builder-ui] A Treeview requests the sum of its column widths, so wide content widened the pane and broke the layout tests => rule: build a content-fitted tree inside a host frame sealed to its build-time size (hscroll.host/seal), then check pane widths in the layout tests.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-210326-b209e5#a05b8fb92e

## L-491 — 2026-12-21 — [crew-builder-ui] `winfo_reqwidth` is valid straight after a build, with no upda
- What: [crew-builder-ui] `winfo_reqwidth` is valid straight after a build, with no update => rule: measure requested sizes that way instead of pumping the event loop.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-210326-b209e5#c7baca616e

## L-495 — 2026-12-21 — [crew-builder-ui] A tall plot was asked for and the room was a sum of blank slot
- What: [crew-builder-ui] A tall plot was asked for and the room was a sum of blank slots (the sentence row, a fixed three-line label, a one-line direction sentence that repeated its buttons, a two-line head [cut here: 3 of 403 characters] => rule: for a room request, list every row of the column with its height and what it says in the 1920x1080 capture before moving anything; the sentence that repeats a control or a tooltip goes first.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-225557-446b4b#647e2b99de

## L-497 — 2026-12-21 — [crew-builder-ui] A "120 dpi" subclass of OwnerApp printed the same sizes as the
- What: [crew-builder-ui] A "120 dpi" subclass of OwnerApp printed the same sizes as the 96 one, so it proved nothing about a second factor => rule: when a test class claims a display factor, print the factor in force in its say line, and drop the class when it is the same run (I dropped it and say 125 % only).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-225557-446b4b#dc3c26e3ce
