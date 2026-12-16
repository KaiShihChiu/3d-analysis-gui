## as of
- run 20261216-230818-39e6f0 (written by the hook at the hand-back)
- 2026-12-16 (run started 23:08; the hook writes the run id at hand-back)

## did
- W7-qa-stall-ab (answers E-457; brief docs/briefs/W7-qa-quiet.md, its three sections in order). Part .1 (3 + 3 quiet runs, p99 and max compared, said whether the budget holds) is done, as five alone runs of each test plus the whole UI check. The tree before the tab stack was not rebuilt (the brief says so); the four quiet readings of W6-ui-after-scope are the reference.
- Section 1 (done): the expectedFailure mark of `tests.e2e.test_placed_fixture.PlacedInTheWorkspaceTest.test_folders_proposed_their_csv` is removed; its docstring now says met since W8-data-placement (`_reguess_folders`). The module reads `Ran 14 tests in 2.676s`, `OK`.
- Section 2 (done). The machine: per-process CPU over 5 s before the runs, the top three were Orca at 0.82, 0.74 and 0.53 % of the machine, everything else at or under 0.14 %; Win32_Processor load 8 %. OneDrive was not among the top ten. Each run's own baseline read CPU 1 to 14 % and idle Tk p95 6.0 to 6.6 ms, so every reading below is quiet (line 20.5 %). No other role and no other run of mine at work.
- StallWithRealJobsTest (budget p99 < 50 ms, max < 100 ms), each run alone, its own SEMLAB_BUDGET_LOG, under a scratch Watcher:
  - alone 1: p99 55.9, max 87.2, 6 over 50 ms: missed (CPU 4/4 %)
  - alone 2: p99 28.2, max 73.5: met (3/2 %)
  - alone 3: p99 33.0, max 65.6: met (8/9 %)
  - alone 4: p99 27.5, max 73.9: met (5/1 %)
  - alone 5: p99 26.8, max 68.6: met (7/3 %)
  - in checks/builder-ui.py: p99 53.3, max 77.0, 5 over 50 ms: missed (5/8 %)
  - Seven probe runs too. The first three had a sampler that died at its first sample, so they are close to plain runs: p99 26.9 / 36.7 / 36.7, max 70.3 / 120.4 / 108.5 (met, missed, missed). The last four had a sampler taking the stack every 2 ms, which changes the timing: p99 36.6 / 31.2 / 28.5 / 37.8, max 51.0 / 58.0 / 48.3 / 55.6 (all met).
  - Verdict: missed on a quiet machine. 4 of the 13 quiet readings fail, 2 of them on p99 and 2 on max. The met ones read p99 26.8 to 37.8 and max 48 to 74 ms; before the tab stack it was p99 21.9 to 26.8 and max 41.7 to 67.9. The distribution has moved up, and the budget does not hold run after run.
  - What the slow ticks were doing (probe, 2 to 4 stack samples per gap over 40 ms): `registry._fill_files` from `_listed` (a job's done handler: the file list refilled, then `VirtualTable.fit_columns` / `_place_items` / `repaint` itemconfigure); `VirtualTable._layout` -> `repaint` / `_resize_items` from a Configure binding; chart redraws (`wafermap._draw_plot` create_text, `_colorbar_width` font.measure, `diemap.typical_spacing` from `features._diagram_draw`, `_tklook.image`); `app._raise_frame` place_configure on a switch. About half the samples were inside `mainloop` with no Python frame, which is Tcl/Windows work (geometry and paint).
- TabsETest.test_three_jobs_and_30_switches ("Tk stall with the switches", max < 200 ms), each run alone:
  - alone 1 to 5, max with the switches: 64, 69, 64, 63, 73 ms, all met. Outside the switches: p99 49 / 62 / 43 / 58 / 45, max 64 / 69 / 44 / 63 / 73, all met (< 100 / < 200). Worst switch 42, 43, 42, 43, 43 ms (median 9 to 11), all met. Whole-run stall p99 57.8 / 60.8 / 61.4 / 59.6 / 63.0.
  - in checks/builder-ui.py: with the switches max 88; outside p99 49, max 57; worst switch 54 ms; all met.
  - Verdict: met in 6 of 6 quiet readings. The 1730 ms stall did not come back (worst 88 ms), so its cause could not be looked at. The test's own ui.md 9 line ("every switch under 50, p99 under 50, none over 100") prints `met: no` in every run because the whole-run p99 is 58 to 63. This is the gap W3-ui-tabs-e already named, and it is not this budget.
- checks/builder-ui.py whole, once, alone: `Ran 252 tests in 483.443s`, `FAILED (failures=1)` (the stall test above), `[background] 7757 window poll(s), 0 violation(s)`. Its BUDGET lines are under checks.
- Section 3 (done): checks/qa.py green, see checks.

## checks
- `.venv` `-m unittest tests.e2e.test_placed_fixture`: `Ran 14 tests in 2.676s`, `OK` (no expected failure left).
- Alone runs: `<scratch>/ab_runs.py` (logs `run_stall_N.log`, `run_tabse_N.log`, `budget_*_N.log`, summaries `stall_2_5.txt`, `tabse_1_5.txt`); every run `[background] 0 violation(s)`.
- Probes: `<scratch>/probe_stall.py` started by `<scratch>/run_probe.py` (logs `probe_N.log`, `probe2_N.log`), all 0 violation(s).
- `py -3.12 -I checks/builder-ui.py` (`<scratch>/builder_ui_check.log`), exit 1. Its BUDGET lines as printed:
  - StallUnderLoadTest [met] stall budget (p99 < 50 ms, max < 100 ms); CPU 9/7 %
  - unittest.case.TestCase.runTest [met] x; CPU 90 % / [missed] x budget; CPU 16/16 % / [not shown] x budget; CPU 10/25 % / [not shown] x budget; CPU 80 % (four lines of the helper's own self-test, not product budgets)
  - ExperimentsTest.test_6 [met] 2,000 runs: repaint and sort under 50 ms
  - LargeGridTest.test_scroll_20000 [met] making 250 thumbnails: Tk gap 8.7 ms; [met] scrolling 20,000 thumbnails: Tk gap 11.2 ms
  - LatencyTest [met] tab switch during a run (median 15, worst 25 ms); [met] Tk stall outside the switches (p99 28, max 28 ms); [met] with the switches (max 63 ms)
  - LargeOutputScrollTest [met] repaint of 240,000 rows under 50 ms
  - ScopeRowsApp.test_6 [met] a Rows change: first paint 17 ms, stalls p99 21, max 22 (a care-area change: p99 23, max 78)
  - StallWithRealJobsTest [missed] p99 53.3 ms, max 77.0 ms, 5 ticks over 50 ms, 0 over 100 ms, 61 switches in 8.2 s; CPU 5/8 %
  - TabsETest.test_three_jobs_and_30_switches [met] switch (median 10, worst 54 ms); [met] outside the switches (p99 49, max 57 ms); [met] with the switches (max 88 ms); CPU 4/6 %
  - VirtualTableTest [met] repaint (p95 < 16 ms, max < 32 ms); [met] stall during sort and filter
  - `OK desktop scan: 29 file(s)`, `OK shadow scan: 54 file(s)`, `OK groupby scan: 59 file(s)`, 0 finding(s) each.
- `py -3.12 -I checks/qa.py` from Bash (`<scratch>/qa_check.log`), exit 0:
  - `Ran 165 tests in 296.297s`, `OK (skipped=1, expected failures=1)` (the one left is G2/G3 for builder-ui).
  - `SKIPPED tests.e2e.test_e_few_dies.LargeFewDiesTest.test_E26_...: 'E26 large case ... set SEMLAB_SLOW=1'`
  - `[background] 4766 window poll(s), 0 violation(s)`, `OK (qa)`, `OK desktop scan: 55 file(s), 0 finding(s)`.

## left
- The stall budget with real jobs is missed on a quiet machine. Per the brief this stops the merge until builder-ui answers the request below.
- The 1730 ms stall of TabsETest did not come back in 6 quiet runs. If it shows again, take a stack probe like `<scratch>/probe_stall.py`.
- From before: the Alignment status head on by_dataset is not asserted. E28 to E31 were not walked at 2048x1152. W4-acceptance's open parts (D12 real pixels, E26 in the window, the strict run, D13, D11, G8) and the R-120 probes of SampleShapeTest, test_w_sample and the bench's restart rule are still open.

## Discovered
- tests/e2e/test_placed_fixture.py: `PlacedInTheWorkspaceTest.test_folders_proposed_their_csv` is a plain test now (no expectedFailure).
- A main-thread stack sampler (a thread reading `sys._current_frames()[main]` every 2 ms, matched to `StallMonitor.timed_samples()` (due, late)) shows what a slow tick was doing without touching semlab/. `StallMonitor` is patched at `stop` to catch the instance; take the one with the most samples, because `idle_lateness` makes its own.

## Requests
- to builder-ui: `tests.ui.test_tabs.StallWithRealJobsTest` misses its budget (p99 < 50, max < 100 ms) on a quiet machine in 4 of 13 runs (CPU 1 to 14 %, idle Tk p95 about 6 ms). Misses: p99 55.9 / max 87.2 and p99 53.3 / max 77.0 (in checks/builder-ui.py), max 120.4 and max 108.5. Met runs read p99 26.8 to 37.8 and max 48 to 74; before the tab stack it was p99 21.9 to 26.8 and max 41.7 to 67.9. A stack probe put the gaps over 40 ms in `registry._fill_files` from `_listed` (the job's done handler: refill, then `VirtualTable.fit_columns` / `_place_items` / `repaint`), in `VirtualTable._layout` -> `repaint` / `_resize_items` on Configure, in chart redraws (`wafermap._draw_plot`, `_colorbar_width` font.measure, `diemap.typical_spacing` via `features._diagram_draw`), and in Tcl-only `mainloop` time after `app._raise_frame`. Logs: qa's run 20261216-230818-39e6f0 scratch `run_stall_*.log`, `probe2_*.log` => done when: five alone runs of StallWithRealJobsTest on a quiet machine plus one in checks/builder-ui.py all read [met], with the budget unchanged.

## Lessons
- My first stall probe's sampler thread died at its first sample, because `os.path.relpath` raised across drives (fixture on C:, repo on E:), and it reported "0 slow ticks" from the wrong StallMonitor => rule: a probe prints how many samples it took and which instance it read, and keeps its sampler alive with a try around each sample, before its "nothing found" is believed.
- One alone run of the stall test missed and four met, but more quiet runs (the check, the probes) missed three more times => rule: judge a stall budget on its spread over five or more quiet runs, compared with the reference spread, not on the vote of the five.
