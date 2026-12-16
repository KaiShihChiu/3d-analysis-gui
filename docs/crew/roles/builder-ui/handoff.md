# builder-ui handoff

## as of
- run 20261216-233741-d16e4d (written by the hook at the hand-back)
- 2026-12-17, W7-ui-stall-stack, changed partway by the owner's rule of 2026-12-17 (the coordinator's message): stop looking for the cause, judge quiet misses by median + 5 sd, do the second part, run the check green once.
- All numbers come from Python 3.8 in `.venv`. S = the scratch folder of this run. Nothing is committed. The run-start copies of semlab/ui, semlab/runtime and tests/ui are in S/bak/start/.

## did
- **W7-ui-stall-stack**, 1 part (E-463): **done as re-scoped**. The cause was narrowed down but not fixed, and the product code is unchanged (all probes ran from scratch). The five alone runs are no longer asked for.
  - The stall and latency verdicts now go through `tests/_timing.judge_reading`:
    - `tests/ui/helpers.check_budget(..., readings=[(key, value, budget), ...])`;
    - a quiet miss inside median + 5 sd (or with fewer than 5 recorded readings) is "noted" and the test passes;
    - beyond that limit it fails as "outlier";
    - a loaded machine reads "not shown", as before;
    - quiet readings that meet the budget are recorded too.
  - Each number has a stable key:
    - `ui.stall_real_jobs.p99/.max`;
    - `ui.latency_model_run.switch_median/.switch_worst/.stall_p99/.stall_max/.stall_max_all`;
    - `ui.three_jobs.*` (TabsETest);
    - `ui.scope_rows_change.first_paint/.stall_p99/.stall_max`;
    - `ui.stall_demo_jobs.*` (test_app), `ui.startup.mapped_s`;
    - `ui.experiments_2000.*`, `ui.predict_output_240k.repaint_worst`;
    - `ui.images_thumbs_250.gap_max`, `ui.images_scroll_20000.gap_max`;
    - `ui.virtualtable_1m.*`, `ui.virtualtable_sort_filter.*`.
  - No budget number changed and nothing is skipped. A new test, `test_budget_rule.test_readings_go_through_the_owners_outlier_rule`, covers noted, outlier and not shown on a temporary history file.
- Second part:
  - **Captures, done.** 2048x1152 client at 120 dpi, in S/shots/; the readings are in S/shots/walk_2048x1152_120.txt. All four hashes (sha256, first 16 hex characters) differ:
    - model_radius `3c9e34b9d0ae2510`: Model results > Radius, chart 1296x661, n 24, title whole, nothing left out, legend and caption outside the plot;
    - experiments_parity `3532ce60c98e485f`: Parity page, chart 2008x532;
    - predict_radius_all `2686a0697cce2a0e`: view radius_all, 5 groups, 125 dies, title "Every wafer (5): ...";
    - predict_radius_one `e5376a8fbfd0e449`: view radius, 1 group, 25 dies, title "LOT01 / LOT01_grid:W01: ...".
    - The walk asserts each view before its shot (`p["view"]`), then idles and repaints, then captures.
  - **Model-results Radius at 2048, not reproduced on today's code.** The page fills its room (1296x661 of the results column). The title is whole, the 2-wafer legend is whole, and `left_out` is []. In the Predict captures the five legend names are whole too. Nothing was changed.
  - **test_meta_filter test_7, done.** The test sets the toast lifetimes (`toast.ACTION_MS`, `INLINE_MS`) to 10 minutes and restores them in cleanups, so `_settle`'s wait on a loaded machine cannot outlive the note. The module passes alone (12 OK).

## checks
- `checks/builder-ui.py` once on the final code: **OK**. 253 tests, 0 skipped, 0 window violations (7602 polls); the desktop, shadow and groupby scans found 0. Log: S/check_A.log; budgets: S/budgets_A.log.
  - StallWithRealJobsTest: p99 33.85 [met]; max 134.7 [noted] (one tick over 100 ms; under 5 quiet readings were recorded yet; CPU quiet).
  - LatencyTest switch: median 12.7, worst 21.2 [met] (features 21, alignment 8, model 16, ...). The W7 gain is kept.
  - TabsETest three jobs: switch median 10.4, worst 52.5 [met].
- tests.ui.test_budget_rule: 7 OK. tests.ui.test_meta_filter alone: 12 OK.
- No python process is left (Win32_Process: none).

## left
- StallWithRealJobsTest under the tab stack, for whoever picks it up again. Every reading below was quiet (CPU 0-14 %, idle Tk p95 6.0-6.6 ms) and came from S/probe_gaps.py with S/run_probe.py, using the `PROBE_MODE` variants:
  - `now` (the code), 11 runs: p95 19.0-25.8, p99 25-38, max 41-157. 2 of 11 missed: max 99 and 157 (the same miss qa saw).
  - `park` (hidden tabs unmapped after every switch, as the notebook had them), 9 runs: p95 13.6-15.5, p99 18-30, max 43-81 (once 155). This mode costs the switch gain: LatencyTest median 30-35 against 12-15 now (S/run_lat.out).
  - These did **not** help (p95 17-25): hidden charts and tables kept from drawing (`gate`, `gatechart`, `gatetable`); hidden frames moved off the stack, still mapped (`offside`); parking a hidden tab when one of its keyed jobs or debounces fires (`parkchg`, LatencyTest median 12-14 kept); parking a stale tab before it is shown (`stalepark`, `stalechg`).
  - What the probes show:
    - The extra lateness falls in the 40 ms after a switch and runs outside Python, about 10 ms per switch (S/analyse.py, S/analyse2.py).
    - The Python draws of hidden tabs are the same in both modes.
    - A micro probe (S/micro_display.py) shows that a mapped frame covered by a sibling still pays the whole Tk display: 37 ms for 2,000 canvas items, against 0 when unmapped.
    - With no job running (S/probe_switch.py), the stack switch is cheaper than a remap: painted 26-40 against 45-70 ms. That holds with a busy Python thread too.
  - Candidate cause, not proved: a raised frame's paint repeats the redisplay of what its `on_show` just changed. A remap paints once, after the changes.
- The audit's "Radius page small at 2048" did not reproduce. If qa still sees it, the capture's window size and dpi are needed.

## Discovered
- tests/ui/helpers.py: `check_budget(testcase, ok, what, baselines, readings=None)` and `_quiet_for_timing` (idle-Tk baselines in tests/_timing's form); the stable keys are listed under `## did`.
- tests/ui/test_budget_rule.py: `test_readings_go_through_the_owners_outlier_rule`.
- tests/ui/test_meta_filter.py test_7: toast lifetimes patched for the test.

## Requests
- none

## Lessons
- I probed the stall cause for 2 hours across 8 variants, and the owner's priority changed before a fix => rule: when a timing miss has no single-variant cause after the first A/B round, report the readings and ask whether the miss is worth more time before starting more variants.
- Gating hidden chart and table draws changed nothing, while unmapping the hidden tabs did => rule: before building a fix that keeps one kind of widget from drawing, A/B the coarse premise first (unmapped against mapped), then narrow it down one kind at a time.
