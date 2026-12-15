---
name: lessons-builder-ui-tk-stays-responsive-under-jobs
description: Use when you add thread-job work, a per-event redraw (resize, scroll, hover), a debounce or throttle, a job result that lands on a hidden tab, or a timing test, and the Tk thread must stay responsive while jobs run.
---

# tk-stays-responsive-under-jobs

The Tk thread shares the GIL with every thread job. Code that is fast when idle stalls the UI while a job runs, and a timing measured while four other roles load the machine says nothing about the code.

## Do first

- Leave worker loops plain; the App's `sys.setswitchinterval(GIL_SWITCH_INTERVAL_S = 0.0005)` keeps Tk served. Never `time.sleep(0)` to yield.
- Heavy numeric work goes to the process pool, not a thread job.
- In any `<Configure>`, scroll or hover handler, update only what changed; count the canvas calls per event.
- Draw only the page shown and only when its content changed; a job result that lands on a hidden tab is kept and drawn one event after `on_show`.
- Timers through `TabBase.debounce`; `app.release(key)` after any hand `after_cancel`; a continuous gesture also gets a throttle.
- A job the user did not just ask for (a status table, a summary) is debounced until no search or drawing job is busy.
- Measure with `StallMonitor` while a real job runs (`StallWithRealJobsTest`); timing asserts through `check_budget`, with a 2x margin.

## Rules

### Keep Tk responsive through the App's switch interval, never by yielding the GIL by hand

The App sets the GIL switch interval to 0.5 ms; worker loops stay plain Python or numpy. Any new thread-job work gets a `StallMonitor` measurement before it ships.

Why: under the default 5 ms interval a pure-Python worker made 10 ms Tk timers 100-200 ms late; 0.5 ms brought p99 to 7-12 ms. `time.sleep(0)` "yields" made it worse (p50 178 ms against 36 ms), because the worker takes the GIL straight back and the switch clock restarts.

Example: `semlab/ui/app.py` `GIL_SWITCH_INTERVAL_S = 0.0005`; `semlab/runtime/stall.py` `StallMonitor(schedule=root.after, interval_ms=10, cancel=root.after_cancel)`; tests/ui/helpers.py `idle_lateness(root)` for the baseline.

Lessons: L-10, L-11

### Count the Tcl calls of any per-event redraw and make it incremental

A handler that runs per event (resize, scroll, motion) touches only the items that changed. While a thread job runs, each Tcl call can wait a switch interval for the GIL, so the cost is the number of calls, not their work.

Why: VirtualTable rebuilt every canvas item on each resize; idle it was quick, under an alignment search it stalled 50 ms. The incremental rebuild fixed it.

Example: `semlab/ui/widgets/virtualtable.py` `_layout` / `_rebuild_items`; the stall report of `StallWithRealJobsTest` (rescan, csv load, alignment searches and redraws while switching tabs 61 times): p95 13.9 ms, max 82.8 ms, none over 100 ms.

Lessons: L-47

### Draw only the page shown, only when its content changed, and draw a result that lands on a hidden tab in on_show

Key each page's drawing by the content it shows and skip the draw when that key has not changed. A hidden tab draws nothing; it catches up one event after it is shown. A job's on_done checks whether its tab is visible: hidden, it keeps the result and `on_show` draws it through a debounce of 1 ms, so the switch paints first and the drawing gets a slice of its own. When a stall budget is close, time each Tk callback and profile the tab switch before guessing which part is slow.

Why: the Model tab redrew every chart on each saved step and rebuilt hidden widgets, 60-100 ms per event; tab switches took 99 ms and the Tk stall 106 ms during a run. Drawing only the page shown brought them to 31-41 ms and 46-63 ms. In W3-ui-tabs-e check2 failed `StallWithRealJobsTest` with a max over 100 ms on a quiet machine: a Features wafer-map job finished after the switch and drew the maps of 2 wafers while hidden, 65-89 ms beside the next tab's paint.

Example: `semlab/ui/tabs/model.py` `_draw_page(force=False)` keyed by `self._drawn`, and `on_show` through `debounce("show")`; `semlab/ui/tabs/features.py` `_map_done` returns with `self._map_waiting = r` when `not self.visible`, and `on_show` calls `self.debounce("map_late", 1, lambda: self._map_done(r))`.

Lessons: L-72, L-147

### Run timers through TabBase.debounce, release one you cancel by hand, and throttle a continuous gesture

`TabBase.debounce(name, ms, fn)` holds its key with `app.hold` until the timer fires, and `app.wait_idle` waits for every held key. Code that cancels such a timer itself (`after_cancel`) calls `self.app.release(self.key(name))` at once. Work that must follow a continuous gesture (scroll, drag, a slider) asks at least every N ms as well as on the debounce, because a debounce restarted by every event never fires while the gesture lasts.

Why: the Experiments notes flush cancelled the "save" timer by hand, the key stayed held, and `wait_idle` never became idle. On the Images tab a debounce restarted on each scroll event made few thumbnails during a long scroll; with a throttle, 252 thumbnails came from cell 12000 in 1.23 s with a longest Tk gap of 8.5 ms (20,000 names).

Example: `semlab/ui/tabs/experiments.py` `_flush_notes`: `self.frame.after_cancel(old)` then `self.app.release(self.key("save"))`; `semlab/ui/tabs/images.py` `_range_changed` debounces "thumbs" by 1 ms when `THUMBS_EVERY_MS` has passed since the last request, else by 40 ms.

Lessons: L-129, L-140

### Let a job the user did not just ask for wait until the search and its drawing are done

A thread job that only refreshes something (a status card, a summary, a count) is debounced and starts when no job the user is waiting for is busy. pandas in a thread holds the GIL in long stretches, so running it beside chart redraws costs the Tk thread directly.

Why: the Alignment status job running pandas beside the search's chart redraws pushed the Tk stall to 145 ms, over the 100 ms ceiling.

Example: `semlab/ui/tabs/alignment.py` `_refresh_status` looks for `BUSY_JOBS` ("Alignment search", "Wafer map", ...) in `self.app.jobs.active_jobs()` and, if any runs, calls `self.debounce("status", STATUS_DELAY_MS, self._status_when_quiet)`. Suggest (`suggest_main_feature`, W3-ui-flow) is asked for by the user, so it runs at once; the status refresh after it waits.

Lessons: L-88

### Claim a timing budget only from a quiet baseline, with check_budget

Take an idle baseline around the measurement and pass it to `check_budget`: it fails on a quiet machine and skips under load. Keep the measured time at or under half the budget, and say in the handoff whether the machine was quiet.

Why: other roles' tests drove the machine to 100 % CPU and timing tests failed for that alone. The idle Tk baseline also misses other programs on spare cores (45-70 % CPU with idle p95 6 ms, repaints 3x slower), so `check_budget` also skips when `cpu_pct` is over `CPU_LOADED_PCT = 30`.

Example: the VirtualTable repaint budget (max 32 ms) skipped at p95 10.1, max 43.6 ms with the machine at 47 % CPU, instead of failing. A test whose numbers sit at its limit has no margin: in W3-ui-tabs-e the tab-switch paint sat at the 50 ms limit, and `StallWithRealJobsTest` passed in the role's own last check and missed its budget at integration on a quiet machine.

Lessons: L-16

## Before hand-back

- New thread-job work or redraw paths have a `StallMonitor` number taken while a real job runs, quoted in the handoff.
- Every timing test uses `check_budget`; the handoff names any skip and the load it reported.
- The suite runs only through `checks/builder-ui.py` (background windows, D-18).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
