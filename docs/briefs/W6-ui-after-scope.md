# W6-ui-after-scope: what W6-ui-scope-rows and its acceptance left

Role: builder-ui. Answers E-430 (qa). After W6-data-where-tidy (integrated).

## What is asked

1. **Positions chart at the smallest window.** At 1280x775 at 120 dpi, with a rows condition kept
   and the amber notice shown, the Alignment tab's "3 Positions" chart reads "Too small" (your
   walk3 capture `1280x775_120/06-alignment-mark.png`). qa's probe at 1280x800 drew it, so the
   margin is a few pixels. The chart must draw data at 1280x775 at 96 and at 120 dpi with the notice
   shown. Test it at 120 dpi (your lesson: a bar-fit test at 96 dpi alone did not see it).
2. **The no-row note.** At 1280 wide the note of a condition that keeps no row covers the left
   82 px of the Candidates card and the start of its empty text, and the empty Positions card
   (qa's probe). The note stays inside one card and covers no other card's text, at both sizes.
3. **E31, "Every row" in Model and Predict.** With a condition that keeps no row, the Model tab's
   readiness line and the Predict page's refusal (fix "rows") offer "Change rows..." only. Both
   offer "Every row" too, as Features and Alignment do. Done when
   `tests.e2e.test_w_by_dataset.E_ModelTest.test_E31_model_and_predict_offer_every_row` passes
   (it is marked an expected failure: say so in Requests to qa, who removes the mark; do not edit
   tests/e2e).
4. **Predict passes `where=`.** `inference_output(..., where=)` now writes the kept rows only
   (contracts.md 1.6, "`where` (D-48, W6-data-where-tidy)"). Pass `where=acc.kept_where` at the call
   in `semlab/ui/predict_jobs.py` (about line 601), drop `_kept_rows` (about line 679), and read
   `out.attrs["rows_not_kept"]` if the note needs it. The numbers on the Predict page are those of
   before (19,860 rows under RECIPE = A on by_dataset, care area 500).
   The data calls now refuse facts of one condition given with another (`ConditionError`, a
   `DataError` and a `ValueError`). builder-data read every caller in semlab/ui and found none
   that meets it; if a path of yours does, it is a mistake in that path, not something to catch.
5. **A Rows change stalls the window for more than 100 ms inside the full suite. First in order.**
   `tests/ui/test_scope_rows.ScopeRowsApp.test_6` failed in two full runs of `checks/builder-ui.py`
   of four since it was written:
   - builder-data's run, while qa's suite ran too: max 130 ms (first paint 40, p99 41; care area
     p99 42, max 99), CPU 12/8 %;
   - main's run after both were integrated, nothing else running: max 125 ms (first paint 49, p99
     40; care area p99 36, max 84), idle Tk p95 6.1/6.2 ms, CPU 2/7 %. So it is not another suite's
     load. Log: main's scratch `data-where-tidy/main_ui_check2.log` (the check prints the summary
     only: the per-change lines the test writes to stderr are not in it).
   Alone, the class passes (max 68 ms; your check3 and the integration's run passed too). Find
   which change (tab, direction, round) makes the stall and why it is longer after the tests
   before it (what is warm or cold, what a Rows change does on the UI thread that a care-area
   change does not), and fix the cause: the budget of ui.md 9 stands, 100 ms is not loosened and
   the test is not made to skip. Prove it with the whole check run three times, each green, and
   say the three max values. Make the check's log keep the per-change lines when the test fails.
   `tests/ui/test_tabs.StallWithRealJobsTest` failed once in the same way (builder-data's run) and
   prints no p99 and no max when it fails: make it print what it measured.
6. **Alignment status on a TEM file that names a csv nobody has.** On by_dataset (six csv) the
   status line reads "0 of 7 wafers with TEM ready at DIE level": the seventh is the TEM file's
   `W07_LE`, which no member has (its row says so). Count the csv the collection has, and say the
   unknown one apart.

## Check

`checks/builder-ui.py` green at hand-back. Every test and probe in the background, no visible
window, nothing takes the foreground. Captures of 1, 2 and 3 at 1280x775 at 96 and at 120 dpi and at
2048x1152 at 120 dpi (the owner's display).
