# builder-ui handoff

## as of
2026-12-15, W5-ui-meta-filter. Python 3.8 from `.venv`. S = <scratch>/crew/builder-ui/20261215-191058-7f5647. Not committed.

## did
- W5-ui-meta-filter. Status of each part:
  - part 1, the Model tab's Rows line (D-44): **done**.
    - "Rows: all" opens a panel with Column, the values and their row counts (`ws.meta_values`, no load), and Apply / Every row / Close. Several columns are joined by "and".
    - Applied, the line reads "Rows: RECIPE = A (19,860 of 63,552 rows)". Two columns are counted csv by csv and are exact on by_dataset (6,620).
    - The table is read with `where=`. Under a condition, TEM values on rows that were not kept leave the table, and a note says how many (`model_jobs.drop_unkept`). Without this, RECIPE = A failed with "every feature missing 64 %".
    - The record keeps `data["where"]` and `where_rows`. Details say "Rows kept: ...", and so does the model summary. Predict puts first the note that it does not apply the condition. Load settings restores it.
    - No rows kept, no die with TEM, or a missing column gives a readiness line with "Change rows...". Run stays off.
    - The collection role list comes from one `ws.sem_roles` call. A csv not yet read is shown "as scanned" and is settled by the background summary; Apply reads such csv first.
  - part 2, the Registry at both sizes: **done**.
    - Wide layout (>= 1500 px at 100 %): Sources | Files | Details, with Collections and TEM datasets below.
    - The summary goes under the buttons in both layouts. Sash places are remembered per layout: `registry.h` / `registry.h.wide`, and `registry.v` / `registry.v.roles` / `registry.v.wide`.
    - After a resize the sash fits again, unless the user placed it.
  - part 3, the small things: **done**.
    - Notes now sit in the status bar, one at a time: 6 s, or 12 s with an action, cut with a tooltip.
    - Alignment under Each csv assigns to a csv through TemAssignDialog.
    - `assign_said` matches a group by what it says (test with two groups on one die).
    - Images busy no longer writes words over the image (D-47).
  - Mid-run requests from main (builder-plot E-374/375/376): **done**.
    - E-374: AlignmentRoomTest now runs at 96 dpi, and AlignmentRoom125Test at 120 dpi. Every chart is "data". The diagram is 309x186 and draws on the current tree.
    - E-375: `card.chart_busy` shows "Updating..." in the card's title line. Alignment, Features and Images use it, with a test.
    - E-376: the Model parity drops its R2/RMSE/n caption, because the result line above already says it. The others keep theirs (see Discovered).

## checks
- `.venv/Scripts/python.exe checks/builder-ui.py` (S/check3.log): **OK (builder-ui)**, 204 tests in 437.4 s, 0 window violations, and 0 findings from the desktop, shadow and groupby scans.
  - One earlier run (check2) went over the 540 s limit while builder-ml's check ran at the same time.
- Timed suite (S/suite.log): 430.5 s. The tests themselves take 278 s and the class setups about 150 s.
  - Longest tests: test_images LargeGridTest scroll_20000 27.8 s, TabsETest three_jobs 12.3 s, NamesTest 4 10.8 s, StallUnderLoad 10.4 s.
- CPU baseline: AMD Family 25 Model 97, 16 logical CPUs. The machine was shared with other checks.
- tests/ui/test_meta_filter.py: 11 tests OK in 26.7 s.
  - RECIPE = A: r2 0.988156181950, rmse 0.461590091504, n 144.
  - No condition, before and after: r2 0.994188733246, rmse 0.326609463503, n 400, equal to the last digit.
  - The list shows in 0.126 s with 0 loads.
- Collection role list on 20 x 237,780 rows (S/probe_roles_large.log): 0.024 s as scanned (0 loads), 0.028 s once settled.
- Walks under the watcher, 0 violations, at both sizes (S/s1280_*.png, S/s2048_*.png; shots.txt was written first).
  - 1280x775 at 100 %: Files 10 rows with nothing selected; 5 rows and 6 role lines for a csv and for a collection.
  - 2048x1152 at 125 % (wide): Files 19 rows; 15 role lines for a csv, 17 for a collection.
- No process of mine is left.

## left
- 1280x775 at 125 % (not a target size): Files 3 rows and 1 role line. The low cards take the height.
- Model feature table at 1280x775 at 100 %: it shows 1 row. Showing 4 needs about 70 px. One option: put the Rows line into the Level title line (about 30 px) and show 2 rows of Training dies (23 px). This is a finding only.
- JobPopover (`widgets/jobs.py:173`) opens over content when the user asks for it. It is noted under D-47 and was not moved.

## Discovered
- semlab/ui/rows.py (new): words, `meta_columns`, `column_values`, `kept_counts` jobs.
- semlab/ui/project.py: `prepare_training(where=)`, `kept_rows`, `NoRowKept`.
- semlab/ui/tabs/model_jobs.py: `drop_unkept`.
- semlab/ui/tabs/model.py: `_build_rows`, the `act_*rows*` actions, and the readiness fix "rows".
- semlab/ui/tabs/registry.py: `_fit_layout`, `_low_fit`, `_roles_room` (loops up to 3 times), `_place_side`, `_collection_roles` from `sem_roles` with "proposed".
- semlab/ui/widgets/toast.py: `host=` inline in `status_bar.notes`.
- semlab/ui/widgets/card.py: `Card.set_busy`, `busy_text`, `card_of`, `chart_busy`.
- semlab/ui/widgets/temassign.py: `assign_said`.
- semlab/ui/tabs/alignment.py: `_csv_choices_job`, `_each_csv`.
- E-376 decisions, chart by chart:
  - Dropped: Model parity, which keeps only a compare cell's "n = ".
  - Kept: Alignment fit (chance and slope are said nowhere else), Experiments parity (no metrics line on that page), Features scatter (r and n of the pair), Images PC (n).
- tests/ui/test_tabs.py: `ProjectApp.DPI` patches `winfo_fpixels` for one class.

## Requests
- none

## Lessons
- RECIPE = A trained on nothing: TEM values on rows that were not kept stayed in the STR table as all-NaN features => rule: when rows are filtered before a join to TEM, drop the joined rows that have no SEM value, and test a run with the filter, not only the row count.
- The role list came out one line short after a single sash move, and the sash did not refit on resize => rule: measure again after each sash move (bounded loop), and refit on every <Configure> unless the user placed the sash.
