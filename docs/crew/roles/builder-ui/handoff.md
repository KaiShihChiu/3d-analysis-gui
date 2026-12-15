# builder-ui handoff

## as of
2026-12-15, W3-ui-tabs-f (inbox E-215, with E-217, E-218 and E-223 added during the run). Brief: docs/briefs/W3-ui-tabs-f.md. All numbers come from `.venv` (Python 3.8.20, pandas 2.0.3). Scratch S = <scratch>/crew/builder-ui/20261215-071635-d0fd7f

## did
- Section 0 and 3, the red role check (StallWithRealJobsTest): done. Five passes in a row on the final code (below, under checks).
  - Probes (S/probe_gaps.py, probe_lat.py, probe_e.py) time every Tk callback, job callback and chart redraw inside each gap. They found these Python costs beside the switch paint, and each was moved to a slice of its own:
    - Features, the multi-wafer map: 35-54 ms. It is now one wafer per slice (`_map_part`), after the first part is debounced and once the map has a width.
    - Registry `_listed`: 24-37 ms. Collections and the TEM combo now come in a second slice (`_listed_rest`).
    - Card first-map paint: 30 ms. Cards are now painted one per `after(1)` slice (`_PAINT_QUEUE`).
    - Model `on_show`: the result page was drawn while its charts were still 1x1. The scatter (44 ms) and bars (30 ms) were drawn, then drawn again on `<Configure>`. `_draw_page` now waits until the page's shown charts have a size (`_page_unsized`; up to 20 x 5 ms).
    - Model `_parity_resized`: the debounced parity redraw (40-50 ms) ran after a switch away from Model. It now checks `visible` (`_parity_refold`), and the page is drawn again on show.
  - The brief's three tries, each measured:
    - (1) Count widgets. Alignment has about 70 native widgets; its switch is about 33 ms of native paint when idle and 45-62 ms with jobs, with 0 ms of Python in it (Tk on Windows, about 0.4 ms per widget). A 600-point DieMap canvas paints in about 7 ms.
    - (2) Raise instead of map. place + tkraise went from 36 to 14 ms in a toy, but Alignment in the app stayed at 33 vs 33 ms. Not kept.
    - (3) Move on_show work after the first paint. Done for Features, Registry, Card and Model (above); kept.
    - Also tried: hiding heavy canvases (300 items or more) while their tab is hidden (a veil in tabs/base.py). The Alignment gaps stayed at 51-62 ms (lat2-lat4), so it was reverted.
- Section 1, the ten unreadable things: done for all ten, as follows.
  1. "Too small" at 1280x775: no "Too small" at 1280@100, 1280@150 or 2048 in walk2 and walk3.
     - Features gets a diagram minsize (`DIAGRAM_MIN` 230) and an 8-row list.
     - Registry Details gets a minsize (`DETAILS_MIN` 92).
     - At 1280@150, Alignment's DieMap is shown at 1.40 and its scatter at 1.20, through builder-plot's fallback (E-218). The others show at 1.50.
  2. Cut lines: the cut is now after a whole word, with " … more" (`ellipsize_words`). The baselines line is short: "GLR_FSW_L0 alone: RMSE 0.815; no feature: RMSE 1.85".
  3. Alignment's words: columns "Match" / "Random" / "Raw", each with a tooltip. The In use line reads "match 0.89 over 24 dies (by chance 0.04), 384 pairs". The grid tolerance went into a tooltip ("Positions of a die: ...").
  4. Internal keys: `readable_keys` turns "LOT01|W02" into the group label, in Model, Experiments and Predict notes.
  5. Plurals: `words.count` / `plural` give "1 row" and "1,250 dies", in VirtualTable, Predict, Experiments and summaries.
  6. Status-bar note: `collection_note_line` shows a short note whole, otherwise "name: N notes, click here to read them".
  7. "Enters as": the words are "at TEM position", "site average" and "site mean, align it", with tooltips (`ENTERS_TIPS`).
  8. 31 dropped image columns: one sentence (`dropped_words`): "The 31 columns of image set X have no value for 50 % of the rows: left out (a ... z)".
  9. Registry Details at 2048: Collections starts at 1 row and grows to at most 5, with a 0.5 split.
  10. Predict notes: `model_notes` drops a note that names only features the model does not use.
- E-215: done. `root.report_callback_exception` records "Tk callback <name>: <traceback>" in `App.errors` and sets the status to "Internal error (...)".
  - test_app `test_an_exception_in_a_tk_callback_is_recorded` raises in a binding and in an `after`, and reads both errors back.
  - Once (check1), it caught a real "Tk callback ?: TypeError: <lambda>() missing 1 required positional argument: 'e'". Since then, the name gives the wrapped function's file and line. It has not come back in any later run (2 checks, 20 module runs, 10 probes).
- E-217: done. `onerender.py` uses `chart.batch()`. No code under semlab/ui touches `_title_text`, `_xlabel` or `_ylabel`; `title_of(chart)` reads the public `shown_title`.
- E-218: label done. Right-clicking a chart gives "Plot size for this chart (shown at N %)" when `drawn_scale() < effective_scale()` (`chart_size_label`). test_tabs_e test_1 asserts it. The Model DIE parity at 1280/150 % was not seen in a screenshot: the walk ran STR (see left).
- E-223, in the 1280 walk at 100 % and 150 %, by tab:
  - Features scatter and distribution: the chart titles name the features, so the axis titles are not the only place.
  - Alignment Fit: it was named only on the axis. The card head now reads "5 Fit: GLR_FSW_L0".
  - Experiments parity: not checked on screen. The walk made no Experiments charts; the parity there is TEM against predicted, so no feature is named.
- Section 4, walks (S/walk.py; expected numbers in walk1/shots.txt before the run; every step asserts its preconditions). walk2 (1280) and walk3 (2048 and 1280@150): every step passed, 0 errors, 0 violations, about 33 s each. Results:
  - sample_data, both folders: 2 x 125 images, 50 BSE. Set "bse-both": 50 images, 31 columns. "24 of 24 training dies have images".
  - Model STR LOWO auto with the set: RMSE 0.684, against "GLR_FSW_L0 alone: RMSE 0.815". This is not the 0.63 against 0.742 that main named; probably another scheme or target (see left).
  - D-36 shown: all 43 columns with selection None gave RMSE 0.83. The red line and "Use the main feature alone" are in shot 06, and step 07 ran it alone (RMSE 0.815).
  - Alignment: "Row 7, forward, offset +2", Match 0.887, Random 0.04.
  - Screenshots read: walk2 1280 01/02/03b/06; walk3 2048 01, 1280-150 03b/05, 1280 01.
- Section 2, Names... and Treat as SEM csv (B9, B10): not started. I gave the time to section 0, where the measurements took most of the run.

## checks
- `py -3.12 -I checks\builder-ui.py` on the final code (check_final3.log): "OK (builder-ui)", 148 tests OK in 289.0 s, the whole check 291 s (limit 360). No SKIPPED or NOT PASSED line. 4632 window polls, 0 violations. Desktop, shadow and groupby scans OK.
  - The run before it (check_final2, 292 s) was OK but skipped test_predict test_scroll_240000_rows: "other programs held the machine's CPU at 36 %", during builder-data's csv bursts. Not counted; that is why I ran it again.
  - check_final1 (279 s, all OK) came before the last two model.py edits.
- Five in a row on the final code. Every one is quiet: idle p95 6.1-6.8 ms.
  - test_tabs, StallWithRealJobsTest (last_tabs1-5): 5 of 5 OK.
    - p99: 34.6 / 31.1 / 30.7 / 34.1 / 31.9 ms
    - max: 64.5 / 39.8 / 48.5 / 53.2 / 66.3 ms
    - >100 ms: 0 each
  - test_tabs_e, three jobs and 30 switches (last_e1-5): 4 of 5.
    - e1-e4 OK: p99 90.3 / 81.7 / 86.6 / 74.9, max 109.6 / 114.1 / 110.6 / 110.1.
    - e5 failed: outside the switches p99 154, max 226 ms, with a quiet idle p95 6.3 / 6.1 ms (cpu 13 / 14 %).
    - Three probe runs (pe1-pe3) did not reproduce it. In them the largest Python callback was 45.5 ms (features map_part), and the 100-119 ms gaps were switch paints with under 15 ms of Python. The cause of the 226 ms tick is not found. builder-data's bursts ran at the time, but the baseline does not show load, so the run is counted as a miss.
  - A fresh five of test_tabs_e (last_e6-10): 5 of 5 OK.
    - p99: 87.8 / 81.9 / 91.9 / 92.3 / 79.0 ms
    - max: 108.1 / 111.8 / 119.7 / 111.9 / 106.4 ms
    - outside the switches, max: 61 / 51 / 55 / 56 / 51 ms
    - worst switch: 53 / 51 / 56 / 52 / 55 ms
    - idle p95: 6.4/6.2, 6.2/6.5, 6.2/6.2, 6.5/6.6, 6.2/6.3
  - The five before the last model.py edits (final_tabs1-5, final_e1-5) were all 10 OK. tabs p99 41.1 / 40.3 / 32.4 / 36.2 / 32.7, max 47.6 / 48.6 / 48.2 / 42.7 / 41.1.
- test_model LatencyTest, a timing test at its limit:
  - Before the model.py edits: final_model1-3 gave 2 OK and 1 FAIL. The fail was one tick of 70 ms outside the switches (Model drawing 1x1 charts, then the hidden parity refold).
  - After: final_model4-6 gave 3 of 3 OK. Outside the switches p99 43 / 33 / 25 ms; worst switch 46 / 42 / 44 ms.
  - Probes lat12-15 gave 4 of 4 OK, outside p99 36 / 24 / 38 / 21 ms.
- New tests: tests/ui/test_tabs_f.py (7) and test_app's Tk-callback test. Changed asserts:
  - test_tabs: the In use wording.
  - test_model: the baselines and enters wording.
  - test_tabs_e test_1: `_k_wanted` / `drawn_scale` after E-218. I did not loosen any budget.
- No python process of mine is left. Win32_Process shows only main's `crew integrate` of builder-data.

## left
- Section 2, Project > Names... and Treat as SEM csv (B9, B10): not started; it needs a run of its own.
- Walks not done:
  - the per_wafer Predict on LOT02_W02 / LOT03_W02, with Save output read against truth.json
  - D-35 on qa's per_wafer_edge (GLR_BSW_L0 "(5 empty)" in G1, LOWO about 0.85)
  - a screenshot of the Model DIE parity at 1280 / 150 % (E-218)
- sample_data D-36 numbers: the walk gives 0.684 against 0.815 (STR LOWO auto, set bse-both), not about 0.63 against 0.742. Main needs to say which scheme or target gave 0.742.
- G2/G3 (ui.md 9) is still not met with three jobs: p99 75-92 ms and one tick over 100 ms per run. These are the native switch paints of Registry, Alignment and Images (45-62 ms with no Python) plus the shown tab's first work.
- test_tabs_e e5: one 226 ms tick outside the switches, cause not found (see checks).
- The E-215 TypeError lambda (once, in check1): not found. With the new naming, its file and line will show if it comes back.
- Registry at 1280: the summary's second line is cut, and Details shows 1 role row.

## Discovered
- semlab/ui/words.py (new): `plural(word, n)`, `count(n, word)`.
- semlab/ui/widgets/tooltip.py: `ellipsize_words(text, width_px, font, more)`, `MORE`.
- semlab/ui/widgets/onerender.py: uses `chart.batch()`; `title_of(chart)`, `TITLE_ATTR = "shown_title"`.
- semlab/ui/widgets/card.py: first-map paint queue (`_PAINT_QUEUE`, `_arm`, `_paint_next`).
- semlab/ui/widgets/virtualtable.py: `Column(tip=)`, `VirtualTable.head_tip`, `head_tooltip`.
- semlab/ui/app.py: `_on_tk_error` (E-215), `chart_size_label(chart)` (E-218), `collection_note_line(name, notes)`.
- semlab/ui/tabs/model_jobs.py: `readable_keys(text)`, `dropped_words(dropped, image_set)`, and the new baselines words in `summary_lines`.
- semlab/ui/predict_jobs.py: `model_notes(notes, used, offered)`.
- semlab/ui/project.py: `ENTERS_WORDS`, `ENTERS_TIPS`.
- semlab/ui/tabs/alignment.py: `CAND_TIPS`, `IN_USE_TIP`, `grid_tip`, the Fit card head naming the feature.
- semlab/ui/tabs/features.py: `_map_part`, `DIAGRAM_MIN`.
- semlab/ui/tabs/registry.py: `_listed_rest`, `_start_summary`, `COLLS_MAX_ROWS`, `DETAILS_MIN`.
- semlab/ui/tabs/model.py: `_page_unsized`, `_draw_page(tries=)`, `_parity_refold`.
- tests/ui/test_tabs_f.py (words, cuts, baselines).
- Scratch probes in S: probe_gaps.py (callbacks in each gap), probe_lat.py (LatencyTest), probe_e.py (three-jobs test). Run them with PYTHONPATH=E:/3d-analysis-lab under watched.py.

## Requests
- to builder-plot: the Alignment DieMap (600 points, about 780 canvas items) adds about 7-15 ms to every switch paint of Alignment, which is at 45-62 ms with jobs => done when: the points are painted as one image or a cheaper item kind, and an Alignment switch measured with the DieMap shown costs at least 7 ms less.
- to main: section 2 (Names... and Treat as SEM csv, B9/B10) and the per_wafer / per_wafer_edge walks were not done in W3-ui-tabs-f => done when: a builder-ui run is planned for them.
- to main: the sample_data D-36 numbers (about 0.63 against 0.742) do not match the walk's STR LOWO auto with set bse-both (0.684 against 0.815) => done when: the scheme, target and image set behind 0.742 are named, so the walk can repeat them.

## Lessons
- A Model result page was drawn in on_show's first slice while its charts were 1x1, then drawn again on <Configure> (74 ms wasted) => rule: a draw in on_show waits until the chart has a size, and a debounced redraw checks `visible` before it runs.
- I added a canvas veil without a measure that showed its gain; lat2-lat4 showed none and it was reverted => rule: a stall fix is kept only when a probe shows its gap shrink, and the numbers go in the handoff either way.
- One quiet run of the three-jobs test had a 226 ms tick that three probe runs did not reproduce => rule: a timing miss with a quiet baseline is counted, probed, and the five in a row starts again from zero.
- The guard refused shell writes to "$S/..." because it reads the variable unexpanded => rule: write scratch paths in full in every shell command that writes.
