---
name: lessons-builder-ui-tk-stays-responsive-under-jobs
description: Use when you add thread-job work, a redraw, a debounce, a draw in on_show, a stall fix or a timing test, and the Tk thread must stay responsive while jobs run, which is every run of this role.
---

# tk-stays-responsive-under-jobs

The Tk thread shares the GIL with every thread job. Code that is fast when idle stalls the UI while a job runs. A fix that looked right may not move the gap at all, and a timing taken while other roles load the machine says nothing about the code. The owner feels each miss as a frozen window, and the role's check goes red on it.

## Do first

- Plain worker loops, heavy numbers in the pool, incremental redraws; `test_state` fields O(1).
- Draw only the shown, sized page, one chart draw per Tk pass (`draw_turn`); busy words placed, line heights held; chain the next draw with `debounce`; profile first, encode PNGs in a job.
- Stall fix: coarse A/B first, ask after one round; `check_budget` + `SEMLAB_BUDGET_LOG`; a quiet miss counts.

## Rules

### Keep Tk responsive through the App's switch interval, never by yielding the GIL by hand

The App sets the GIL switch interval to 0.5 ms, and worker loops stay plain Python or numpy. Heavy numeric work goes to the process pool, not a thread job. Any new thread-job work gets a `StallMonitor` measurement before it ships.

Why: under the default 5 ms interval, a pure-Python worker made 10 ms Tk timers 100-200 ms late; 0.5 ms brought p99 to 7-12 ms. `time.sleep(0)` "yields" made it worse (p50 178 ms against 36 ms), because the worker takes the GIL straight back and the switch clock restarts.

Example: `semlab/ui/app.py` `GIL_SWITCH_INTERVAL_S = 0.0005`; `semlab/runtime/stall.py` `StallMonitor(schedule=root.after, interval_ms=10, cancel=root.after_cancel)`; tests/ui/helpers.py `idle_lateness(root)` for the baseline.

Lessons: L-10, L-11

### Count the Tcl calls of any per-event redraw and make it incremental

A handler that runs per event (resize, scroll, motion) touches only the items that changed. While a thread job runs, each Tcl call can wait a switch interval for the GIL, so the cost is the number of calls, not their work.

Why: VirtualTable rebuilt every canvas item on each resize. Idle that was quick; under an alignment search it stalled 50 ms. The incremental rebuild fixed it.

Example: `semlab/ui/widgets/virtualtable.py` `_layout` / `_rebuild_items`; the stall report of `StallWithRealJobsTest` (rescan, csv load, alignment searches and redraws while switching tabs 61 times): p95 13.9 ms, max 82.8 ms, none over 100 ms.

Lessons: L-47

### Draw only the page shown, only when its content changed and its charts have a size, and draw a result that lands on a hidden tab in on_show

Key each page's drawing by the content it shows, and skip the draw when that key has not changed. A draw in `on_show` waits until the page's shown charts have a size: a chart drawn at 1x1 is drawn again on `<Configure>`. A hidden tab draws nothing and catches up one event after it is shown. A job's on_done checks whether its tab is visible. If it is hidden, it keeps the result and `on_show` draws it through a 1 ms debounce, so the switch paints first. A debounced redraw checks `visible` again when it fires.

Why: the Model tab redrew every chart on each saved step and rebuilt hidden widgets, at 60-100 ms per event. Drawing only the page shown brought switches from 99 ms to 31-41 ms. In W3-ui-tabs-e a Features map job that finished while its tab was hidden drew 2 wafers' maps, 65-89 ms beside the next tab's paint. In W3-ui-tabs-f the Model result page was drawn at 1x1 and then again on `<Configure>` (scatter 44 ms, bars 30 ms), and the debounced parity redraw (40-50 ms) ran after a switch away. LatencyTest failed 1 of 3 before that fix and passed 3 of 3 after it.

Example: `semlab/ui/tabs/model.py` `_draw_page(force=False, tries=0)` keyed by `self._drawn` tries again while `_page_unsized(page)` (up to 20 x 5 ms); `_parity_resized` checks `visible` (`_parity_refold`); `semlab/ui/tabs/features.py` `_map_done` keeps `self._map_waiting = r` when hidden, and `on_show` calls `self.debounce("map_late", 1, ...)`.

A profile or page read carries the arguments it was asked with, and the page compares them with those in force whenever either the read or a late job arrives: a step among the Place steps re-ran `on_show`, which read the csv again and dropped the ROIs of a profile that a late record job then outlined (L-485; stub, run 20261221-173053-06b960).

Lessons: L-72, L-147, L-160, L-485

### Run timers through TabBase.debounce, release one you cancel by hand, and throttle a continuous gesture

`TabBase.debounce(name, ms, fn)` holds its key with `app.hold` until the timer fires, and `app.wait_idle` waits for every held key. Code that cancels such a timer itself (`after_cancel`) calls `self.app.release(self.key(name))` at once. Work that must follow a continuous gesture (scroll, drag, a slider) also asks at least every N ms. A debounce restarted by every event never fires while the gesture lasts.

Why: the Experiments notes flush cancelled the "save" timer by hand, the key stayed held, and `wait_idle` never went idle. On the Images tab a debounce restarted by each scroll event made few thumbnails during a long scroll. With a throttle, 252 thumbnails came from cell 12000 in 1.23 s, with a longest Tk gap of 8.5 ms (20,000 names).

Example: `semlab/ui/tabs/experiments.py` `_flush_notes`: `self.frame.after_cancel(old)` then `self.app.release(self.key("save"))`; `semlab/ui/tabs/images.py` `_range_changed` debounces "thumbs" by 1 ms when `THUMBS_EVERY_MS` has passed since the last request, else by 40 ms.

Lessons: L-129, L-140

### Let a job the user did not just ask for wait until the search and its drawing are done

A thread job that only refreshes something (a status card, a summary, a count) is debounced. It starts when no job the user is waiting for is busy. pandas in a thread holds the GIL in long stretches, so running it beside chart redraws costs the Tk thread directly.

Why: the Alignment status job, running pandas beside the search's chart redraws, pushed the Tk stall to 145 ms, over the 100 ms ceiling.

Example: `semlab/ui/tabs/alignment.py` `_refresh_status` looks for `BUSY_JOBS` in `self.app.jobs.active_jobs()` and waits through `self.debounce("status", STATUS_DELAY_MS, self._status_when_quiet)`; the Model tab's "Reading the dies with TEM of the SEM collection" job is in `BUSY_JOBS` too.

Lessons: L-88

### Keep a stall or load fix only when a probe timed from App(...) shows the gap shrink, and quote the numbers either way

Before you keep a fix for a stall or a slow load, measure the gap it targets before and after it. Time each Tk callback inside the gaps for a stall. For a load, start the clock before `App(...)` and print the context the App opened with, in one fresh process per measurement. Revert a fix that does not move the number, and put both numbers in the handoff either way. Write the probe again each run: the scratch folder goes at integration.

Why: in W3-ui-tabs-f a veil that hid heavy canvases on hidden tabs left the Alignment gaps at 51-62 ms (lat2-lat4) and was reverted. The moves that were kept (Features `_map_part`, Registry `_listed_rest`, Card `_PAINT_QUEUE`) each had a probe showing 24-54 ms of Python leave the gap. In W3-ui-few-dies the first load probe printed "context to ready 0.1 s" with a 2 GB peak: the workspace had restored the context, and the Model tab loaded its table before the clock started. Timed from `App(...)`, the load took 22.5 s before the change and 20.9 s after.

Example: a scratch `probe_gaps.py` that wraps each `after` callback in a timer beside a `StallMonitor`, run before and after moving the Registry collections into `_listed_rest`; a `measure_run.py` that sets the clock, then builds `App(...)`, prints `app.state.sem_dataset`, `tem_dataset` and `carearea`, and stops when the Model result is on screen.

Lessons: L-161, L-167

### Before a switch or stall fix, A/B the coarse premise first (cost per mapped widget, unmapped against mapped), and after one A/B round with no single cause report and ask

Before you change a tab for a switch or stall cost, measure the coarse premise in a scratch probe: the cost per widget (a bare frame with N children, mapped and mapped again) and the whole hidden tabs unmapped against mapped. Only when the coarse A/B moves the number, narrow it one widget kind at a time (charts, tables, canvases). If the first A/B round finds no single variant that explains the miss, write the readings (p95 / p99 / max per variant) to the main and ask whether the miss is worth more time before you start more variants.

Why: in W7-ui-fit-and-radius hiding canvases and no-op'ing Configure handlers left the Alignment switch at 36 ms; a micro-probe showed Tk 8.6 pays about 0.47 ms per mapped descendant on every notebook remap (70 widgets), and the fix was to stop remapping (`App.tab_stack`, a raised frame, 36 -> 9 ms). In W7-ui-stall-stack the narrow gates (`gate`, `gatechart`, `gatetable`) left p95 at 17-25 ms while unmapping the hidden tabs brought it to 13.6-15.5; then eight more variants over two hours found no single cause, the owner changed the rule (median + 5 sd), and the product code stayed as it was.

Example: `semlab/ui/app.py` `tab_stack`, `park_hidden_tabs()` and `shows(widget)` came from the per-widget probe. A probe that builds `ttk.Frame` with 10, 100 and 1000 `ttk.Label` children in a background root and times `select` plus `update_idletasks` gives the per-widget cost in one run; write it again each run.

Lessons: L-303, L-312, L-311

### Judge a timing only from a quiet baseline with check_budget, keep every verdict in the budget log, and count a quiet miss as a miss; run a one-off outlier alone first and the full check once more, and quote both results

Take an idle baseline around the measurement and pass it to `check_budget`. It fails on a quiet machine and skips under load. Keep the measured time at or under half the budget, and say in the handoff whether the machine was quiet. A miss while the baseline was quiet counts as a miss, even if probes do not reproduce it: report it with its numbers, probe for the cause, and start the five-in-a-row again from zero. Only a run whose baseline shows load is set aside. For a proof over several checks, set `SEMLAB_BUDGET_LOG` to one file per run in the scratch folder before `checks/builder-ui.py`, and quote p99 and max of each timing test from those files: a passing test leaves no number anywhere else.

Why: other roles' tests drove the machine to 100 % CPU, and timing tests failed for that alone. The idle Tk baseline also misses other programs on spare cores, so `check_budget` also skips when `cpu_pct` is over `CPU_LOADED_PCT` (since W4-ui-budgets tests/ui/helpers.py reads it from `tests/_timing.py`, 20.5 % on this 16-CPU machine; it was a fixed 30 before, and tests/ui/test_budget_rule.py keeps it from coming back). In W3-ui-tabs-f, test_tabs_e's run e5 had a 226 ms tick on a quiet baseline (idle p95 6.3 / 6.1 ms, CPU 13 / 14 %). Three probe runs did not reproduce it. It was counted, and a fresh five (e6-e10) passed.

In W6-ui-after-scope the proof of three green checks in a row needed each run's p99 and max, and the check's log held none for a passing test; with `SEMLAB_BUDGET_LOG` set the table of runs A-D came from the four logs.

A timing test that fails once in the full check is run alone first and the full check once more; the handoff quotes both results, never one of them (L-462, a stub lesson, written from its What: an Images-tab timing test failed once at 74 ms in the full check and passed alone and in the second full run).

Example: the VirtualTable repaint budget (max 32 ms) skipped at 47 % CPU instead of failing; `check_budget` prints `[budget met]` or `[budget not shown]` with both baselines (`baseline_text`) every time, so the log says which it was. In W3-ui-tabs-e the tab-switch paint sat at its 50 ms limit, passed in the role's last check, then missed at integration on a quiet machine: a number at its limit has no margin. tests/ui/helpers.py `_budget_log` appends every verdict, met ones too, to the file `SEMLAB_BUDGET_LOG` names; checks/_common.py sets it to a temp file when the caller did not (a caller's own is kept) and prints each verdict as a "BUDGET" line.

Before saying a stall is yours, run the test 7 or more times on the run-start tree and on yours on a quiet machine and compare the distributions, not one reading: two budget readings of one A/B were on different loads, and a single 110 ms was taken for a regression while HEAD's p99 was 65-100 here (L-494; stub, run 20261221-225557-446b4b).

Lessons: L-16, L-162, L-297, L-462, L-494

### Keep test_state to O(1) fields, and A/B the three-jobs stall test against a before tree when a listing path or test_state changes

A tab's `test_state()` is polled by the stall tests every few ms, so each field it builds is paid on the Tk thread under load. Keep it to fields read in O(1); anything that walks the rows or cells is a method of its own that a test calls once. When a listing path, a redraw on select or `test_state` changes, run TabsETest's three-jobs stall test on a before tree and on yours, in alternating rounds with the idle baseline noted, and quote max and the count over 100 ms of both: a single run under shared load does not show a rise of this size.

Why: in W5-ui-registry `test_state()` built the Files table's path cells, 0.3 ms of Python per call, polled twice every 2 ms; the three-jobs max went to 188-204 ms against 104-126 ms on the before tree, and the gaps fell in no Tk callback, so no callback probe pointed at it. Only the A/B showed the rise, and then that moving the field out removed it (after 104/110/103 ms, before 125/113/119 ms).

Example: `semlab/ui/tabs/registry.py` `path_cells()` is a method and not a test_state key; RegistryPathTest calls it once. The A/B ran the run-start tree and the live one for 3 rounds each at CPU 8-20 %, idle p95 6.0-6.6 ms; write the A/B runner again each run.

Lessons: L-231, L-233

### When a stall shows only inside the full suite, time the collector and count live Apps before changing a tab

A timing test that passes alone and fails late in the suite points at what the suite piles up, not at the tab. Log `gc.callbacks` start and stop times and count the live App objects across the suite first; only when neither grows look at the tab's code. Every tests/ui class sets its class attributes (`cls.app`, `cls.tab`) to None in tearDownClass, and `App.close` keeps its `_drop_tcl_commands` and `gc.unfreeze` steps.

Why: a full collection walks every tracked object and holds the GIL from whatever thread starts it. In W6-ui-after-scope tkinter's Tcl commands held their callbacks and so every closed App, test classes kept `cls.app`, and the gen2 collection grew from 10 ms at the suite's start to 190 ms at its end; one of 124.7 ms ran in a worker thread during a Rows change and failed test_6 (p99 52.9 ms), which passed alone.

Example: `semlab/ui/app.py` `App._drop_tcl_commands` replaces every tkinter command (a name starting with a digit) with `_dropped_command` after destroy, and `App._freeze_heap` runs `gc.freeze` once every tab is built; after both and the tearDownClass fix, the heap stayed at about 135-152k objects and a full collection took 23-36 ms. Write the gc probe again each run.

Lessons: L-294

### Profile settle and wait_idle time first when a UI test class is slow and wait on the thing itself, never a fixed sleep; keep a timing class's quiet setup and rerun the module's timing tests alone three times after a setup change

When a tests/ui class is slow, first profile the time spent in `settle` and `wait_idle`, and wait on the thing itself (timers, jobs), not on a fixed sleep. A timing test's class keeps the setup that leaves the machine quiet: after any change to its setup, rerun every timing test of the module alone three times, because a setup that is busy makes `check_budget` skip.

Why: fixed sleeps in settle loops were 55 s of a 124 s class. Copying a ready workspace made a timing test's idle baseline read 30 % CPU (the new App's pool still spawning), and the test skipped three times in three.

Example: wait with `app.wait_idle` on the held keys instead of `time.sleep(0.5)` in a settle loop; after changing a class's `setUpClass`, run the module's timing tests alone with the check's runner three times and read each `[budget met]` or `[budget not shown]` line.

Before you choose what a setUpClass shares, probe each step of it (scan, open, context, close) and let the table of the measurement decide (L-447: sharing a scanned workspace saved 1-2 s a class, not the 3 s expected, because opening a registered workspace costs 3.3 s of the App's own loading; a stub lesson, written from its What).

Lessons: L-348, L-349, L-447

### Keep a card's size while it is busy or reloading: place busy words, and hold a changing line's height until its new words come

What shows only while a job runs is placed, never packed or gridded, so the card does not change size for it. A line whose words change during a reload ("Care area 500" while the facts load, then three lines again) keeps its height until the new words come. A size change of one widget relays out the whole column, and every chart in it draws again at the new size and again at the old one.

Why: in W6-ui-after-scope "Updating..." packed after the Features "Die ... 600 points grid 30 rows x 20 cols" title widened the left column by 99 px, and the seven charts were redrawn at 649 px and again at 550 px, 50-70 ms of Tk each, on every care-area or Rows change. Model re-laid out its setup column twice per change (40-60 ms each) for its readiness line, training table and Rows line. After the fixes the Features change went idle in about 110 ms instead of 280-420 ms.

Example: `semlab/ui/widgets/card.py` `Card.set_busy` shows the words through `Card._place_busy` (`lab.place(x=..., rely=0.5, anchor="w")`); `semlab/ui/tabs/model.py` `_hold_ready` and `_hold_rows_line` set a row `minsize` to the line's height while it reloads. Count the relayouts per change in a probe before and after.

Lessons: L-295

### Run a deferred chart draw through TabBase.draw_turn, so one Tk pass runs at most one chart draw, and chain the next step of a draw sequence with tab.debounce after the fn, never by calling draw_turn again inside it

A chart draw that runs late (a job's result, a hidden tab catching up) goes through `self.draw_turn(name, fn)`. When another draw of any tab ended less than `DRAW_GAP_S` before, it waits for the next Tk pass (a 1 ms debounce, the latest wins), so Tk paints and runs its timers between the two. `draw_turn` sets `app.drawn_at` only after its fn returns, so a chain started inside the fn runs the next draw in the same pass: start the next chart or step with `tab.debounce(name, 1, ...)` after the fn.

Why: the main asked for this practice to stand on its own. In W6-ui-after-scope the Features late map and the die diagram's job result drew back to back in one Tk pass and held the Tk thread 117 ms in StallWithRealJobsTest, while each alone took 58 ms. L-449 (a stub lesson, written from its What): a chain started inside the fn ran the next export in the same Tk pass, max stall 106-132 ms instead of 50-68.

Example: `semlab/ui/tabs/base.py` `DRAW_GAP_S = 0.004` and `TabBase.draw_turn`; `semlab/ui/tabs/features.py` `_map_draw` and `_diagram_draw` run through it. A sequence of chart exports calls `self.debounce("export_next", 1, step)` as its last line, not `self.draw_turn("export_next", step)`.

Lessons: L-449

### Profile a per-call cost (cProfile, three calls) before deciding where it can run; render a chart on the Tk thread, encode and write in a job, and pin the stall with StallMonitor and check_budget in the test that saves

Before you move a slow call to a job or call it a render cost, run cProfile on three calls and read where the time goes. For a chart save, the render stays on the Tk thread and the encode and the file write run in a job. The test that saves holds `StallMonitor` and `check_budget` on the Tk thread's lateness while the job runs.

Why: `export_png`'s time was guessed as render time; cProfile showed 75 % of it in the PNG encoder. With the render alone on the Tk thread (about 20 ms) and the encoder in a job, the max tick lateness fell from 68 to 11 ms. L-451, L-453 and L-456 are stub lessons, written from their What (L-453 and L-456 say the same).

Example: a scratch `python -m cProfile -s cumtime probe.py` that calls the chart's export three times; then the save test wraps the job in `StallMonitor(schedule=root.after, interval_ms=10, cancel=root.after_cancel)` and `check_budget`, as in the stall report of `StallWithRealJobsTest`. Write the probe again each run.

Lessons: L-451, L-453, L-456

### To capture a running state, hold the job with an Event and draw with update() only, never settle

A walk or test that shows a job while it runs must not call `settle` or `wait_idle` while the job is held: they wait for the job, so a job held on purpose makes them wait their whole timeout. Hold the job on a `threading.Event` in the test, draw with `update()` only, take the shot (`shot(..., busy=True)`), then set the Event and wait.

Why: a job held on purpose made `settle` wait its whole timeout (a 400 s test), in two runs in a row.

Example: the job function waits on `release.wait()`; the test calls `app.root.update()` a few times, `shot(..., busy=True)`, then `release.set()` and only then `app.wait_idle()`.

Lessons: L-414, L-421

## Before hand-back

- New thread-job work, redraw paths and stall fixes have a number taken while a real job runs (`StallMonitor`), before and after, quoted in the handoff.
- Every timing test uses `check_budget`. The handoff names any skip with the load it reported, and any quiet miss with its numbers; a proof over several checks quotes p99 and max from each run's budget log.
- A new late chart draw runs through `draw_turn`; a new busy mark or reloading line leaves its card's size alone.
- The suite runs only through `checks/builder-ui.py` (background windows, D-18; `test_seconds=900`), with no walk or probe beside it.
- A change to a listing path or `test_state` has the three-jobs A/B against a before tree in the handoff. Long timing cases are `SEMLAB_SLOW=1` tests or scratch scripts, not new default tests.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
