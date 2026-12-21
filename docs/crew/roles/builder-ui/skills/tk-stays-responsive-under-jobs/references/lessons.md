# Lessons behind lessons-builder-ui-tk-stays-responsive-under-jobs

## L-10 — 2026-12-14 — [crew-builder-ui] `time.sleep(0)` "yields" in a worker loop made the Tk thread s
- What: [crew-builder-ui] `time.sleep(0)` "yields" in a worker loop made the Tk thread starve worse (178 ms vs 36 ms p50), because a GIL taken straight back counts as a switch => rule: never yield the GIL by hand in worker loops; the App's 0.5 ms switch interval does the job.
- Why: `time.sleep(0)` releases the GIL and the same worker takes it straight back, which resets the switch clock and gives the Tk thread fewer turns (p50 lateness 178 ms vs 36 ms)
- How to apply: leave worker loops plain; the App sets `GIL_SWITCH_INTERVAL_S = 0.0005` in `semlab/ui/app.py`; measure any change with `StallMonitor`
- Rule: Keep Tk responsive under worker threads through the App switch interval sys.setswitchinterval(0.0005), never by yielding the GIL by hand, and measure new thread-job work with StallMonitor before it ships
- Source: handoff-rule of run 20261214-204521-b54e61#b333ccb688

## L-11 — 2026-12-14 — [crew-builder-ui] A pure-Python worker thread under the default switch interval
- What: [crew-builder-ui] A pure-Python worker thread under the default switch interval made 10 ms Tk timers 100-200 ms late; 0.0005 s brought p99 to 7-12 ms => rule: the App runs with `sys.setswitchinterval(0.0005)`, and any new thread-job work is measured with `StallMonitor` before it ships.
- Why: under the default 5 ms switch interval a pure-Python worker holds the GIL long enough to make 10 ms Tk timers 100-200 ms late; 0.5 ms brought p99 to 7-12 ms
- How to apply: new thread jobs in `semlab/runtime/jobs.py` or tabs get a `StallMonitor` measurement (tests/ui/helpers.py `idle_lateness`) before hand-back; heavy numeric work goes to the process pool instead
- Rule: Keep Tk responsive under worker threads through the App switch interval sys.setswitchinterval(0.0005), never by yielding the GIL by hand, and measure new thread-job work with StallMonitor before it ships
- Source: handoff-rule of run 20261214-204521-b54e61#3764ef7547

## L-16 — 2026-12-14 — [crew-builder-ui] Other roles' tests drove the machine to 100 % CPU and my timin
- What: [crew-builder-ui] Other roles' tests drove the machine to 100 % CPU and my timing tests failed for that reason alone => rule: timing tests take an idle baseline and skip under load, and I claim a budget only from a run with a quiet baseline.
- Why: a timing test failing under another role's load says nothing about the code; repeated it trains everyone to ignore red timing tests
- How to apply: use tests/ui/helpers.py `check_budget` (fail on a quiet machine, skip under load) in every role's timing tests; same rule as L-8 and L-21
- Rule: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Source: handoff-rule of run 20261214-204521-b54e61#d2db29fcb5

## L-47 — 2026-12-14 — [crew-builder-ui] A VirtualTable rebuild of every canvas item on resize stalled
- What: [crew-builder-ui] A VirtualTable rebuild of every canvas item on resize stalled 50 ms only while a thread job ran => rule: count Tcl calls of any per-event redraw; under a running job each costs up to a GIL switch interval
- Why: idle, a few hundred Tcl calls cost little; while a thread job runs, the Tk thread waits up to the switch interval for the GIL on each call, so a full rebuild of every canvas item on resize stalled 50 ms only under a search
- How to apply: in `semlab/ui/widgets/virtualtable.py` and any `<Configure>`, scroll or hover handler, update only the items that changed (the incremental rebuild), count the canvas calls per event, and measure with `StallMonitor` while a real job runs (tests/ui/test_tabs.py `StallWithRealJobsTest`)
- Rule: Count the Tcl calls of any per-event redraw and make it incremental, because under a running thread job each call can wait a GIL switch interval
- Source: handoff-rule of run 20261214-213322-010603#d2262bd1b5

## L-72 — 2026-12-15 — [crew-builder-ui] Redrawing every chart on each saved step and rebuilding hidden
- What: [crew-builder-ui] Redrawing every chart on each saved step and rebuilding hidden widgets cost 60-100 ms per event; the probe that timed each callback and profiled the switch found it => rule: draw only the page shown and only when its content changed, defer a hidden tab's redraw to one event after show, and time each Tk callback when a stall budget is close.
- Why: in the Model tab every saved step redrew all charts and rebuilt hidden widgets; tab switches took 99 ms and the Tk stall 106 ms during a run, and after drawing only the page shown they were 31-41 ms and 46-63 ms
- How to apply: key each page's drawing by its content (`model.py` `_draw_page` with `_drawn`), draw nothing for a hidden tab and catch up one event after `on_show` (`debounce("show")`); when a stall budget is close, time each Tk callback and profile the tab switch before guessing
- Rule: Draw only the page shown and only when its content changed; a hidden tab catches up one event after it is shown
- Source: handoff-rule of run 20261214-230924-74cf4c#5263592fb1

## L-88 — 2026-12-15 — [crew-builder-ui] The status thread job running pandas beside chart redraws push
- What: [crew-builder-ui] The status thread job running pandas beside chart redraws pushed the Tk stall to 145 ms => rule: a non-urgent thread job waits (debounced) until the search and its drawing jobs are done.
- Why: pandas in a thread job holds the GIL in long stretches; the Alignment status job running beside the search's chart redraws pushed the Tk stall to 145 ms, against a 100 ms ceiling
- How to apply: a job the user did not just ask for (a status table, a summary) is debounced and waits until no search or drawing job is busy (`alignment.py` `_refresh_status` waits for no `BUSY_JOBS`); measure with StallMonitor while the search runs
- Rule: A thread job the user did not just ask for is debounced until no search or drawing job is busy
- Source: handoff-rule of run 20261215-001958-0ebe4a#6681e8d9f2

## L-129 — 2026-12-15 — [crew-builder-ui] A debounce cancelled by hand stayed held, so `wait_idle` never
- What: [crew-builder-ui] A debounce cancelled by hand stayed held, so `wait_idle` never became idle => rule: whoever cancels a debounce timer by hand calls `app.release(key)`.
- Why: `TabBase.debounce` holds its key with `app.hold` until the timer fires; the Experiments notes flush (`_flush_notes`) cancelled the "save" timer by hand with `after_cancel`, so the key stayed held and `wait_idle` waited until its timeout (W3-ui-experiments, run 20261215-034331-9bc012)
- How to apply: run timers through `TabBase.debounce`; code that cancels one itself calls `self.app.release(self.key(name))` right after `after_cancel`, as `semlab/ui/tabs/experiments.py` `_flush_notes` does
- Rule: Run timers through TabBase.debounce: release a timer cancelled by hand with app.release(key), and give work that must follow a continuous gesture a throttle as well
- Source: handoff-rule of run 20261215-034331-9bc012#2b03343ff4

## L-140 — 2026-12-15 — [crew-builder-ui] A debounce restarted on every scroll event never fired during
- What: [crew-builder-ui] A debounce restarted on every scroll event never fired during a long scroll, so few thumbnails were made => rule: work that must follow a continuous gesture gets a throttle (at least every N ms) as well as the debounce.
- Why: each scroll event restarted the "thumbs" debounce, so during a long scroll of the 20,000-name grid it never fired and few thumbnails were made; with a throttle the test made 252 thumbnails from cell 12000 in 1.23 s with a longest Tk gap of 8.5 ms (W3-ui-tabs-d, run 20261215-045803-5c279a)
- How to apply: a handler of a continuous gesture (scroll, drag, slider) asks at least every N ms and debounces in between, as `semlab/ui/tabs/images.py` `_range_changed` does with `THUMBS_EVERY_MS` (debounce 1 ms when due, else 40 ms); the request before it is superseded
- Rule: Run timers through TabBase.debounce: release a timer cancelled by hand with app.release(key), and give work that must follow a continuous gesture a throttle as well
- Source: handoff-rule of run 20261215-045803-5c279a#e41dc2829b

## L-147 — 2026-12-15 — [crew-builder-ui] check2 failed StallWithRealJobsTest because a Features wafer-m
- What: [crew-builder-ui] check2 failed StallWithRealJobsTest because a Features wafer-map job finished after the switch and drew while hidden (65-89 ms) => rule: a job's on_done for a hidden tab keeps the result and draws it in on_show, in its own slice.
- Why: in W3-ui-tabs-e check2 failed with max over 100 ms on a quiet machine: the maps of 2 wafers drawn hidden held Tk 65-89 ms beside the next tab's paint; after the fix the test gave max 41 ms run alone, twice, and passed check3 and check4, yet at integration it missed its budget again on a quiet machine (switch paint at the 50 ms limit)
- How to apply: a job callback checks `self.visible`; hidden, it keeps the result (`semlab/ui/tabs/features.py` `_map_done` sets `_map_waiting`) and `on_show` draws it one event later through `debounce("map_late", 1, ...)`, so the switch paints first
- Rule: Draw only the page shown and only when its content changed; a hidden tab catches up one event after it is shown
- Source: handoff-rule of run 20261215-054934-e2478c#fe38bc4959

## L-160 — 2026-12-15 — [crew-builder-ui] A Model result page was drawn in on_show's first slice while i
- What: [crew-builder-ui] A Model result page was drawn in on_show's first slice while its charts were 1x1, then drawn again on <Configure> (74 ms wasted) => rule: a draw in on_show waits until the chart has a size, and a debounced redraw checks `visible` before it runs.
- Why: in W3-ui-tabs-f the Model result page was drawn in on_show's first slice while its charts were 1x1: the scatter (44 ms) and the bars (30 ms) were drawn, then drawn again on <Configure>, and the debounced parity redraw (40-50 ms) ran after a switch away from Model; LatencyTest failed 1 of 3 with a 70 ms tick and passed 3 of 3 after the fix (run 20261215-071635-d0fd7f)
- How to apply: `semlab/ui/tabs/model.py` `_draw_page(tries=)` waits while `_page_unsized()` says a shown chart has no size (up to 20 x 5 ms) and draws once it has one; a debounced redraw such as `_parity_resized` checks `self.visible` (`_parity_refold`) and leaves a hidden page to be drawn again on show
- Rule: A draw in on_show waits until the page charts have a size, and a debounced redraw checks visible before it runs
- Source: handoff-rule of run 20261215-071635-d0fd7f#a640ad1715

## L-161 — 2026-12-15 — [crew-builder-ui] I added a canvas veil without a measure that showed its gain;
- What: [crew-builder-ui] I added a canvas veil without a measure that showed its gain; lat2-lat4 showed none and it was reverted => rule: a stall fix is kept only when a probe shows its gap shrink, and the numbers go in the handoff either way.
- Why: a veil that hid heavy canvases (300 items or more) of hidden tabs (tabs/base.py) left the Alignment gaps at 51-62 ms in lat2-lat4 and was reverted; the moves that were kept (Features `_map_part`, Registry `_listed_rest`, Card `_PAINT_QUEUE`) each had a probe showing 24-54 ms of Python leave the gap (run 20261215-071635-d0fd7f)
- How to apply: before keeping a stall fix, time each Tk callback inside the gaps with a scratch probe (write it again each run: StallMonitor plus a timer around each callback), before and after the fix; keep it only when the gap shrinks, and write both numbers in the handoff, a reverted try included
- Rule: Keep a stall or load fix only when a probe shows the gap shrink, timed from App(...) with the context printed at open; the numbers go in the handoff either way
- Source: handoff-rule of run 20261215-071635-d0fd7f#08d2483e11

## L-162 — 2026-12-15 — [crew-builder-ui] One quiet run of the three-jobs test had a 226 ms tick that th
- What: [crew-builder-ui] One quiet run of the three-jobs test had a 226 ms tick that three probe runs did not reproduce => rule: a timing miss with a quiet baseline is counted, probed, and the five in a row starts again from zero.
- Why: in W3-ui-tabs-f test_tabs_e's fifth run (e5) failed with p99 154 ms and a 226 ms tick outside the switches on a quiet baseline (idle p95 6.3 / 6.1 ms, CPU 13 / 14 %); three probe runs did not reproduce it, so it was counted as a miss and a fresh five (e6-e10) passed (run 20261215-071635-d0fd7f)
- How to apply: a timing test that misses while its idle baseline is quiet (check_budget did not skip) is reported as a miss with its numbers, probed for the cause, and the five passes in a row are counted again from the next run; only a run whose baseline shows load is set aside
- Rule: Count a timing miss with a quiet baseline as a miss: probe it, and start the five in a row again from zero
- Source: handoff-rule of run 20261215-071635-d0fd7f#b0946da182

## L-167 — 2026-12-15 — [crew-builder-ui] My first measurement printed "context to ready 0.1 s" with a 2
- What: [crew-builder-ui] My first measurement printed "context to ready 0.1 s" with a 2 GB process peak. The workspace settings had restored the context, and the Model tab loaded its table while the project opened, before my clock started => rule: a probe times a load from `App(...)` and prints the context at open.
- Why: in W3-ui-few-dies the first measurement printed "context to ready 0.1 s" with a 2 GB peak, because the workspace settings restored the context and the Model tab loaded its table while the project opened, before the clock started; timed from App(...) the open to Model ready was 22.5 s before and 20.9 s after (run 20261215-090353-0f41d7)
- How to apply: a load probe starts its clock before `App(...)`, prints the context the App opened with, runs one fresh process per measurement, and stops the clock when the result is on screen
- Rule: Keep a stall or load fix only when a probe shows the gap shrink, timed from App(...) with the context printed at open; the numbers go in the handoff either way
- Source: handoff-rule of run 20261215-090353-0f41d7#4d5dc11205

## L-231 — 2026-12-15 — [crew-builder-ui] Adding a cheap-looking field (path cells) to test_state raised
- What: [crew-builder-ui] Adding a cheap-looking field (path cells) to test_state raised the three-jobs stall max from about 120 to 200 ms, because the test polls test_state every 2 ms; the gaps fell in no Tk callback => rule: test_state holds only O(1) fields; anything that walks the rows is a separate method.
- Why: in W5-ui-registry (run 20261215-155614-d17dc7) `test_state()` built `path_cells`, 0.3 ms of Python per call, and TabsETest's three-jobs test polls test_state twice every 2 ms: its max went to 188-204 ms against 104-126 ms on the before tree, and the gap-to-callback timeline put the big gaps in no Tk callback. With `path_cells()` a method of its own the A/B read 104/110/103 ms after against 125/113/119 ms before
- How to apply: keep each tab's `test_state()` to fields read in O(1); anything that walks the rows or cells (semlab/ui/tabs/registry.py `path_cells()`) is a method a test calls once; after adding a test_state key, A/B the three-jobs stall test against a before tree (L-233)
- Rule: Keep test_state to fields read in O(1); anything that walks the rows is a method of its own
- Source: handoff-rule of run 20261215-155614-d17dc7#128a3524ec

## L-233 — 2026-12-15 — [crew-builder-ui] A stall rise showed only in an A/B against a before tree, not
- What: [crew-builder-ui] A stall rise showed only in an A/B against a before tree, not in a single run => rule: A/B the three-jobs stall test against a before tree whenever a listing path or test_state changes.
- Why: in W5-ui-registry (run 20261215-155614-d17dc7) a single run's three-jobs max of about 200 ms read like noise under load; only the A/B against the before tree (3 rounds each, CPU 8-20 %, idle p95 6.0-6.6 ms) showed the rise was the run's (before 125/113/119 ms) and then that the fix removed it (after 104/110/103 ms)
- How to apply: when a listing path, a redraw on select or `test_state` changes, run TabsETest's three-jobs stall test on the before tree and on yours in alternating rounds with the idle baseline noted, and quote max and the count over 100 ms of both in the handoff
- Rule: A/B the three-jobs stall test against a before tree whenever a listing path or test_state changes
- Source: handoff-rule of run 20261215-155614-d17dc7#2c7549560b

## L-294 — 2026-12-16 — [crew-builder-ui] A timing test failed only inside the full suite. The cause was
- What: [crew-builder-ui] A timing test failed only inside the full suite. The cause was a heap of closed Apps, kept by tkinter's Tcl commands and by test class attributes, whose gen2 GC grew to 125-190 ms => rule: when a stall shows only in the suite, log gc.callbacks times and count live Apps before changing a tab's code.
- Why: in W6-ui-after-scope (run 20261216-180211-3e81fb) test_scope_rows test_6 failed only in the full suite (Rows p99 52.9 ms). Tkinter's Tcl commands held their callbacks and so every closed App, test classes kept `cls.app`, and the gen2 collection grew from 10 ms at the start to 190 ms at the end; one of 124.7 ms ran in a worker thread during a Rows change. With `App._drop_tcl_commands`, `App._freeze_heap` and tearDownClass setting attributes to None, the heap stayed at about 135-152k objects and a full collection took 23-36 ms.
- How to apply: when a timing test fails only inside the suite, log `gc.callbacks` start and stop times and count the live App objects across the suite before touching any tab's code; every tests/ui class sets its class attributes to None in tearDownClass, and `App.close` keeps its `_drop_tcl_commands` and `gc.unfreeze` steps.
- Rule: When a stall shows only inside the full suite, time the collector and count live Apps before changing a tab's code
- Source: handoff-rule of run 20261216-180211-3e81fb#7bec374546

## L-295 — 2026-12-16 — [crew-builder-ui] "Updating..." packed in a card head widened the Features colum
- What: [crew-builder-ui] "Updating..." packed in a card head widened the Features column by 99 px and redrew seven charts twice on each change => rule: what shows only while busy is placed, never packed; a line whose words change during a reload keeps its height until the new words come.
- Why: in W6-ui-after-scope (run 20261216-180211-3e81fb) "Updating..." packed after the Features "Die ... 600 points grid 30 rows x 20 cols" title widened the left column by 99 px, and the seven charts were redrawn at 649 px and again at 550 px, 50-70 ms of Tk each, on every care-area or Rows change; Model re-laid out its setup column twice per change (40-60 ms each) because its readiness line, training table and Rows line changed height while the facts loaded. After the fixes the Features change went idle in about 110 ms instead of 280-420 ms.
- How to apply: busy words go through `Card.set_busy`, which places them (`Card._place_busy`), never pack or grid; a line whose words change during a reload keeps its height until the new words come (`semlab/ui/tabs/model.py` `_hold_ready`, `_hold_rows_line`); count the relayouts per change in a probe before and after.
- Rule: Place what shows only while busy, never pack it, and keep a reloading line's height until its new words come
- Source: handoff-rule of run 20261216-180211-3e81fb#cc79aff46a

## L-297 — 2026-12-16 — [crew-builder-ui] The check log kept no numbers of passing tests, and a proof of
- What: [crew-builder-ui] The check log kept no numbers of passing tests, and a proof of three runs needs them => rule: run proof checks with `SEMLAB_BUDGET_LOG` set, and quote the numbers from that log.
- Why: in W6-ui-after-scope (run 20261216-180211-3e81fb) a proof of three green checks in a row needed each run's p99 and max of test_6, StallWithRealJobsTest and LatencyTest, and the check's log kept the last 25 lines and no number of a passing test; with `SEMLAB_BUDGET_LOG` set, every verdict went to one log per run and the table of runs A-D came from them. Since then checks/_common.py sets the variable to a temp file itself (a caller's own is kept) and prints each verdict as a "BUDGET" line.
- How to apply: for a proof over several checks, set `SEMLAB_BUDGET_LOG` to one file per run in the scratch folder before `checks/builder-ui.py`, and quote p99 and max per timing test from those files or the check's BUDGET lines; tests/ui/helpers.py `_budget_log` writes every `check_budget` verdict there, met ones too.
- Rule: Run proof checks with SEMLAB_BUDGET_LOG set to a file per run and quote the timing numbers from it
- Source: handoff-rule of run 20261216-180211-3e81fb#d5f346c4bd

## L-303 — 2026-12-16 — [crew-builder-ui] The Alignment switch cost 36 ms before any paint, and hiding c
- What: [crew-builder-ui] The Alignment switch cost 36 ms before any paint, and hiding canvases or no-op'ing Configure handlers changed nothing; a micro-probe showed 0.47 ms per mapped widget on every notebook remap => rule: before changing a tab for a switch cost, probe the cost per widget with a bare frame of N children, and look for a way to switch without a remap.
- Why: in W7-ui-fit-and-radius (run 20261216-210834-3eeb71) the cost sat in the notebook's one idle layout event: Tk 8.6 on Windows pays about 0.47 ms per mapped descendant each time a pane is mapped again, and Alignment has 70 mapped widgets. Tab-level tries (hidden canvases, no-op Configure) could not reach it; the fix that did was to stop remapping: tab frames in `App.tab_stack`, a shown tab raised (about 4 ms). Select+idle per switch: Alignment 36 -> 9 ms, Features 22 -> 7, Model 17 -> 9.
- How to apply: before editing a tab for a switch or stall cost, write a scratch micro-probe (a bare frame with N children, mapped and remapped, N = 10/100/1000) to get the cost per widget, and A/B the coarse premise (mapped against unmapped) under the watcher; look for a way that avoids the remap or the mapped state (`semlab/ui/app.py` `tab_stack`, `park_hidden_tabs`) before trimming a tab's widgets.
- Rule: Before building a switch or stall fix, A/B the coarse premise first (cost per mapped widget on a bare frame, unmapped against mapped), then narrow it one widget kind at a time
- Source: handoff-rule of run 20261216-210834-3eeb71#f16f84b8a4

## L-311 — 2026-12-17 — [crew-builder-ui] I probed the stall cause for 2 hours across 8 variants, and th
- What: [crew-builder-ui] I probed the stall cause for 2 hours across 8 variants, and the owner's priority changed before a fix => rule: when a timing miss has no single-variant cause after the first A/B round, report the readings and ask whether the miss is worth more time before starting more variants.
- Why: in W7-ui-stall-stack (run 20261216-233741-d16e4d) eleven `PROBE_MODE` variants (now, park, gate, gatechart, gatetable, offside, parkchg, stalepark, stalechg) narrowed the StallWithRealJobsTest miss but found no single cause; the owner then changed the rule (judge quiet misses by median + 5 sd) and the product code stayed unchanged, so the probe hours bought no fix.
- How to apply: after the first A/B round of a timing miss (before tree against now, quiet machine), if no single variant explains it, write the readings (p95 / p99 / max per variant) in the handoff or to the main and ask whether the miss is worth more time before starting more variants.
- Rule: When a timing miss has no single-variant cause after the first A/B round, report the readings and ask whether it is worth more time before starting more variants
- Source: handoff-rule of run 20261216-233741-d16e4d#8e98a214b3

## L-312 — 2026-12-17 — [crew-builder-ui] Gating hidden chart and table draws changed nothing, while unm
- What: [crew-builder-ui] Gating hidden chart and table draws changed nothing, while unmapping the hidden tabs did => rule: before building a fix that keeps one kind of widget from drawing, A/B the coarse premise first (unmapped against mapped), then narrow it down one kind at a time.
- Why: keeping hidden charts and tables from drawing (`gate`, `gatechart`, `gatetable`) left p95 at 17-25 ms, while unmapping the hidden tabs (`park`) brought it to 13.6-15.5; a micro probe then showed a mapped frame covered by a sibling still pays the whole Tk display (37 ms for 2,000 canvas items, 0 unmapped). The narrow gates were built first and measured nothing (run 20261216-233741-d16e4d).
- How to apply: before building a fix that keeps one kind of widget (charts, tables, canvases) from drawing, A/B the coarse premise first in a scratch probe (all hidden tabs unmapped against mapped); only when the coarse A/B moves the number, narrow it down one widget kind at a time.
- Rule: Before building a switch or stall fix, A/B the coarse premise first (cost per mapped widget on a bare frame, unmapped against mapped), then narrow it one widget kind at a time
- Source: handoff-rule of run 20261216-233741-d16e4d#cc20335bb1

## L-348 — 2026-12-17 — [crew-builder-ui] Fixed sleeps in settle loops were 55 s of a 124 s class => rul
- What: [crew-builder-ui] Fixed sleeps in settle loops were 55 s of a 124 s class => rule: profile `settle`/`wait_idle` time first when a UI test class is slow, and wait on the thing itself (timers, jobs), never a fixed sleep.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-052341-47bf0a#c777f6499d

## L-349 — 2026-12-17 — [crew-builder-ui] Copying a ready workspace made a timing test's idle baseline r
- What: [crew-builder-ui] Copying a ready workspace made a timing test's idle baseline read 30 % CPU (the new App's pool still spawning) and skip three times in three => rule: a timing test's class keeps the setup that leaves the machine quiet; after a setup change, rerun every timing test of the module alone three times.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-052341-47bf0a#6ebf2a41bf

## L-414 — 2026-12-18 — [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout (a
- What: [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout (a 400 s test) => rule: to capture a running state, hold the job with an Event and draw with `update()` only (`shot(..., busy=True)`).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#fe75b2ffb6

## L-421 — 2026-12-18 — [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout =>
- What: [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout => rule: to capture a running state, hold the job with an Event and draw with `update()` only.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#f41c433594

## L-447 — 2026-12-19 — [crew-builder-ui] Sharing a scanned workspace saved 1-2 s a class, not the 3 s I
- What: [crew-builder-ui] Sharing a scanned workspace saved 1-2 s a class, not the 3 s I expected, because opening a registered workspace costs 3.3 s of the App's own loading => rule: probe each step of a setUpClass (scan, open, context, close) before choosing what to share; the table of the measurement decides, not the guess.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-024701-45cfd1#43d8430e51

## L-449 — 2026-12-19 — [crew-builder-ui] `TabBase.draw_turn` sets `app.drawn_at` after its fn returns,
- What: [crew-builder-ui] `TabBase.draw_turn` sets `app.drawn_at` after its fn returns, so a chain started inside the fn ran the next export in the same Tk pass (max stall 106-132 ms instead of 50-68) => rule: chain the next chart or step of a draw sequence with `tab.debounce(name, 1, ...)` after the fn, never by calling `draw_turn` again from inside it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-102227-b26744#0611f9461c

## L-451 — 2026-12-19 — [crew-builder-ui] `export_png`'s time was guessed as render time; cProfile showe
- What: [crew-builder-ui] `export_png`'s time was guessed as render time; cProfile showed 75 % of it in the PNG encoder => rule: profile a per-call cost (cProfile, three calls) before deciding where it can run.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-102227-b26744#1fbf8f65c7

## L-453 — 2026-12-19 — [crew-builder-ui] A Tk-thread stall I had put down to "export_png" was the PNG e
- What: [crew-builder-ui] A Tk-thread stall I had put down to "export_png" was the PNG encoder (cProfile, last run); with the render alone on the Tk thread (about 20 ms) and the encoder in a job, the max tick lateness fell from 68 to 11 ms => rule: render on the Tk thread, encode and write in a job, and pin the stall with `StallMonitor` + `check_budget` in the test that saves.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-111743-3db7eb#e00b82aac5

## L-456 — 2026-12-19 — [crew-builder-ui] A Tk stall put down to `export_png` was the PNG encoder; rende
- What: [crew-builder-ui] A Tk stall put down to `export_png` was the PNG encoder; render on the Tk thread and encode in a job dropped the max from 68 to 11 ms => rule: render on the Tk thread, encode and write in a job, and pin the stall with `StallMonitor` + `check_budget` in the test that saves.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-114514-3858df#ea230ac2b7

## L-462 — 2026-12-21 — [crew-builder-ui] A timing test of the Images tab failed once in the full check
- What: [crew-builder-ui] A timing test of the Images tab failed once in the full check (74 ms) and passed alone and in the second full run => rule: a one-off outlier is run alone first and the full check once more, both results quoted, never one of them.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-234847-79a615#26de081748

## L-485 — 2026-12-21 — [crew-builder-ui] A step among the Place steps re-ran `on_show`, which read the
- What: [crew-builder-ui] A step among the Place steps re-ran `on_show`, which read the csv again and dropped the ROIs of a profile that a late record job then outlined => rule: a profile read carries the arguments it was asked with and the page compares them with those in force whenever either arrives.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173053-06b960#aae75638e3

## L-494 — 2026-12-21 — [crew-builder-ui] Two budget readings of the same A/B were on different loads, a
- What: [crew-builder-ui] Two budget readings of the same A/B were on different loads, and one single reading of 110 ms was taken for a regression => rule: before saying a stall is mine, run the test 7 or more times on the run-start tree and on mine on a quiet machine and compare the distributions (p99 of HEAD was 65-100 here), not one reading.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-225557-446b4b#0fb7872ffd
