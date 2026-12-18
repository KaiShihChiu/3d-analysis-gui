# Problems met while building a tkinter application, and what stops each one

This is a catalogue of the problems one project met while building a tkinter + ttk desktop
application over several days: charts on `tk.Canvas`, background jobs in threads and a process
pool, tables of many rows, seven tabs. Every entry comes from that project's records (lessons,
decisions, specification notes, review findings). Nothing is invented. Where the records give no
cause, the entry says "cause not established".

How to read an entry:

- **Symptom** is what was seen, with the measured number. The numbers are the evidence.
- **Cause** is the mechanism in Tk, tkinter, CPython or Windows.
- **Rule** is what to do instead.
- **Kit** names the part of `tkkit` (or its tools and checks) that prevents or catches the
  problem. "none yet" means the kit as built has nothing for it (checked against the code; the
  last section lists every such id). "home:" names where a guard would belong.
- **Test that would have caught it** is one line.

Where the numbers were taken: Python 3.8, Tk 8.6 on Windows, a machine of 16 logical CPUs, a
display of 2048x1152 at 125 % (120 dpi). The smallest supported window was 1280x775. The real
data scale was 600 points per group, 50 groups, tables of 30,000 rows, and a large case of
20 files of about 238,000 rows each.

What the user asked of the GUI, in short: low latency first; tests that run in the background
and never show a window or take the foreground; nothing lying over a plot; a layout that does
not move when data comes in and is not crowded; plot text that does not feel small on a large
window; every number measured at the real scale.

The budgets every entry refers to: any Tk-thread stall p99 under 50 ms and never over 100 ms;
a control shows it was pressed in under 50 ms; switching to a built tab paints in under 50 ms;
the window is on screen in under 1.5 s.

## Contents by area

228 entries. Ids are stable: P-<area letters>-<n>.

| # | Area | Ids | Entries | What is in it |
|---|---|---|---|---|
| 1 | [Latency and the Tk thread](#1-latency-and-the-tk-thread) | P-LAT-1 to 14 | 14 | the GIL, C calls, per-event Tcl calls, late and double draws, done handlers, startup |
| 2 | [Background jobs and processes](#2-background-jobs-and-processes) | P-JOB-1 to 13 | 13 | the spawned pool, shutdown, cancel, debounce and throttle, keyed jobs, budgets given up |
| 3 | [Tab switching and hidden tabs](#3-tab-switching-and-hidden-tabs) | P-TAB-1 to 9 | 9 | notebook remap cost, the tab stack and its price, stale panes, shared scope |
| 4 | [Layout that moves with data](#4-layout-that-moves-with-data) | P-MOV-1 to 18 | 18 | busy words, growing lines, inserted rows, tables that grow, `<Configure>` loops, the geometry test |
| 5 | [Crowding and small windows](#5-crowding-and-small-windows) | P-CRW-1 to 15 | 15 | "Too small", weight-0 columns, the top bar, button rows, the action row, folds |
| 6 | [DPI, scaling and font sizes](#6-dpi-scaling-and-font-sizes) | P-DPI-1 to 10 | 10 | content against frame, 96 against 120 dpi, fonts and styles, one size factor |
| 7 | [Charts on Canvas](#7-charts-on-canvas) | P-CHT-1 to 30 | 30 | legend and caption placement, tick labels, grid lines, text cuts, raster, paint cost, "Too small" |
| 8 | [Tables with many rows](#8-tables-with-many-rows) | P-TBL-1 to 5 | 5 | virtual rows and columns, column sizing, selection re-entry |
| 9 | [Text that follows data](#9-text-that-follows-data) | P-TXT-1 to 5 | 5 | ellipsis, tooltips, fixed fields, labels with values, notes |
| 10 | [Notices, toasts, status bar](#10-notices-toasts-status-bar) | P-NTC-1 to 5 | 5 | toasts, sticky errors, notes that spill, warnings that cry wolf |
| 11 | [Dialogs and focus](#11-dialogs-and-focus) | P-DLG-1 to 5 | 5 | dialogs that flash, frame-replacing calls, dialogs under test |
| 12 | [Windows, focus and the foreground during tests](#12-windows-focus-and-the-foreground-during-tests) | P-WIN-1 to 13 | 13 | hidden test windows, the foreground, the watcher, child processes |
| 13 | [Captures and walk-throughs](#13-captures-and-walk-throughs) | P-CAP-1 to 11 | 11 | real pixels, identical captures, walk preconditions, looking |
| 14 | [Timing tests](#14-timing-tests) | P-TIM-1 to 25 | 25 | quiet and loaded machines, outliers, flaky budgets, how to measure, probes |
| 15 | [Test fixtures and simulated data with truth](#15-test-fixtures-and-simulated-data-with-truth) | P-FIX-1 to 15 | 15 | truth files, ambiguous fixtures, awkward data, cost, shared state |
| 16 | [Cleanup, leaks and shutdown](#16-cleanup-leaks-and-shutdown) | P-CLN-1 to 10 | 10 | close hangs, leaked applications and the collector, wrong-thread frees, handles |
| 17 | [Running the suite unattended](#17-running-the-suite-unattended) | P-RUN-1 to 4 | 4 | encodings, what the check prints, swallowed callback errors |
| 18 | [Process and working method](#18-process-and-working-method) | P-WRK-1 to 21 | 21 | measure before changing, what reviews found, the hand-back, tests that prove nothing |

At the end: [The twenty that cost the most](#the-twenty-that-cost-the-most) and
[Not covered by the kit yet](#not-covered-by-the-kit-yet).

---

## 1. Latency and the Tk thread

### P-LAT-1 A pure-Python worker thread makes the Tk thread late
- **Symptom**: With one pure-Python worker thread running, 10 ms Tk timers came 100 to 200 ms late. With `sys.setswitchinterval(0.0005)` the lateness p99 fell to 7 to 12 ms.
- **Cause**: The Tk thread takes the GIL again around every Tcl call. The default switch interval is 5 ms (about 15 ms on Windows), so each Tcl call can wait that long behind the worker.
- **Rule**: Set the switch interval to 0.5 ms while the application runs and restore it on close. Send CPU work to the process pool, not to a thread.
- **Kit**: `tkkit.runtime.StallMonitor` catches it. Prevention: `AppShell` sets the switch interval to 0.5 ms when it is made (`tkkit.runtime.jobs.fast_switch_interval()`) and `AppShell.close()` restores it; held by `SwitchIntervalTests.test_fast_switch_interval_sets_and_restores` and `Closing.test_close_leaves_no_after_no_command_no_interpreter`. `JobManager.submit(kind="process")` takes the CPU work.
- **Test that would have caught it**: Run a pure-Python thread job for two seconds under the stall monitor; assert p99 under 50 ms.

### P-LAT-2 `time.sleep(0)` in a worker loop starves the Tk thread more
- **Symptom**: With hand-written yields in a worker loop, Tk lateness p50 was 178 ms. Without them it was 36 ms.
- **Cause**: The worker releases the GIL and takes it straight back. CPython counts that as a switch and restarts the switch clock, so the Tk thread gets fewer turns.
- **Rule**: Keep worker loops plain. Never yield the GIL by hand.
- **Kit**: `StallMonitor` catches it; prevention: none yet (the `time.sleep` scan of `tkkit.testing.scans` covers the Tk thread, not worker loops).
- **Test that would have caught it**: The stall monitor run before and after the yield was added.

### P-LAT-3 One C call in a thread holds the GIL for tens of ms
- **Symptom**: Casting one key column of 119,000 rows from integer to text held the GIL 32 to 35 ms; a report that did this for several columns took 164 ms. Reading the text of a file of about 238,000 rows held the GIL 88 ms with all 22 columns and 21 to 24 ms with the 10 needed ones. Cutting the read into chunks only added 0.03 to 0.1 s and did not shorten the hold.
- **Cause**: One numpy or pandas C call holds the GIL for the whole column. A thread job then starves the Tk thread, whatever the switch interval.
- **Rule**: Work on integer codes and make each label once per distinct value (164 ms became 24 ms). Cut the columns and rows a call turns into Python objects first; chunk only if a hold over the budget remains. Wall time does not show a GIL hold: measure it.
- **Kit**: `StallMonitor` catches it in the application; a GIL-hold probe: none yet (home: `tkkit.testing.timing`). `JobManager.submit(kind="process")` avoids it.
- **Test that would have caught it**: A thread that sleeps 1 ms in a loop beside the call; its largest lateness (39.6 ms before, 14.9 ms after) is read against the 15 ms Windows timer tick.

### P-LAT-4 A per-event handler that rebuilds every canvas item stalls only under a job
- **Symptom**: A table rebuilt all of its canvas items (about 300) on each resize. Idle, it was quick. While a search job ran, it stalled the Tk thread 50 ms. After an incremental rebuild, a run with real jobs and 61 tab switches read p95 13.9 ms, max 82.8 ms, nothing over 100 ms.
- **Cause**: While a thread job runs Python, each Tcl call can wait up to one GIL switch interval. The cost is the number of Tcl calls, not their work.
- **Rule**: Count the Tcl calls of every handler that runs per event (resize, scroll, motion). Touch only the items that changed.
- **Kit**: `tkkit.widgets.VirtualTable` (draws only visible rows); `StallMonitor` catches it.
- **Test that would have caught it**: Resize the table in a loop while a thread job runs, with the stall monitor on.

### P-LAT-5 Everything is redrawn on every job step
- **Symptom**: A tab redrew every chart on each saved step of a long run and rebuilt widgets that were not shown: 60 to 100 ms per event. Tab switches took 99 ms. Drawing only the shown page brought them to 31 to 41 ms.
- **Cause**: Drawing was keyed neither by the content shown nor by visibility.
- **Rule**: Key each page's drawing by the content it shows and skip the draw when the key is unchanged. Draw only the page that is shown.
- **Kit**: `tkkit.blocks.TabBase` (`mark_stale()`, redraw on show); `ResultPages` (stacked pages).
- **Test that would have caught it**: Switch tabs during a multi-step job; assert each switch paints in under 50 ms and count draws per step.

### P-LAT-6 A chart is drawn at 1x1 when its tab is shown, then again on `<Configure>`
- **Symptom**: A result page was drawn while its charts were still 1 by 1 pixel, then drawn again when the size arrived: a scatter 44 ms and a bar chart 30 ms, 74 ms wasted on one tab. The latency test failed 1 run of 3 before the fix and 0 of 3 after.
- **Cause**: In the first pass of a tab's show handler the canvas has no size yet. It renders at its requested size, then Tk sends `<Configure>` and it renders again.
- **Rule**: A draw in a show handler waits until the page's charts have a size (the project retried up to 20 times, 5 ms apart).
- **Kit**: `TabBase.on_show()` with `draw_turn()`; `tkkit.plot.Chart.redraw()`.
- **Test that would have caught it**: Count chart renders per tab show; assert one.

### P-LAT-7 A late draw lands on a tab the user has already left
- **Symptom**: A debounced chart redraw of 40 to 50 ms ran after the user had switched away. A job that finished while its tab was hidden drew two charts, 65 to 89 ms. Both ran beside the next tab's paint and failed the stall test.
- **Cause**: The timer and the job's done handler drew without asking whether the tab was shown.
- **Rule**: A debounced redraw checks visibility again when it fires. A done handler on a hidden tab keeps the result and marks the tab stale; the show handler draws it after the switch has painted.
- **Kit**: `TabBase.mark_stale()` and redraw on show; `AppShell.shows(widget)`.
- **Test that would have caught it**: Finish a job on a hidden tab; assert no chart render until the tab is shown.

### P-LAT-8 Two late chart draws run back to back in one Tk pass
- **Symptom**: A late chart draw and another job's result drew in one Tk pass and held the Tk thread 117 ms. Each alone took 58 ms.
- **Cause**: Nothing let Tk paint and run its timers between the two draws.
- **Rule**: Run every deferred chart draw through one gate: when another draw ended less than 4 ms before, wait for the next Tk pass (1 ms debounce, latest wins).
- **Kit**: `TabBase.draw_turn()` (at most one chart draw per Tk pass).
- **Test that would have caught it**: Deliver two chart results in the same poll; assert max stall under 100 ms.

### P-LAT-9 A job's done handler does a frame's worth of work several times over
- **Symptom**: With real jobs running, the stall test read p99 55.9 and 53.3 ms (budget 50) and max 120.4 and 108.5 ms (budget 100) in some quiet runs. A stack sample every 2 ms put the ticks over 40 ms in: a done handler that refilled a file table, then the table's column fit, item placing and repaint; a table layout from `<Configure>`; chart redraws (text items, a font measure for a colour bar's width, a point image). About half the samples were in the Tk main loop with no Python frame.
- **Cause**: A done handler ran the whole refill, refit and repaint in one call on the Tk thread.
- **Rule**: Do not refit columns in a fill path. Cut done handlers and long draws into slices over several `after` calls. Sample the stack before guessing.
- **Kit**: `JobManager.poll(budget_ms=8)`; `VirtualTable.fit_columns()` is explicit; the `fit_columns` in a fill path scan of `tkkit.testing.scans`.
- **Test that would have caught it**: The stall test with real jobs, five quiet runs (see P-TIM-7).

### P-LAT-10 A test hook with an O(n) field raises the stall it measures
- **Symptom**: A state hook for tests gained a field that built a table's path cells, 0.3 ms of Python per call. A test polled it twice every 2 ms. The stall max under three jobs went to 188 to 204 ms, against 104 to 126 ms on the tree before. With the field moved out: 104, 110, 103 ms against 125, 113, 119 ms.
- **Cause**: The hook runs on the Tk thread under load. The gaps fell in no Tk callback, so a callback timer did not point at it.
- **Rule**: Keep `test_state()` to O(1) fields. A walk over rows or cells is a method of its own, called once. When a listing path or the hook changes, compare the stall test with the tree before, in alternating rounds.
- **Kit**: every `test_state()` of `tkkit.widgets` and `tkkit.blocks` is cheap by contract (fields of constant size, a large selection capped); `tests/kit/test_widgets_teststate.py` times each one and compares its length for a hundred rows and for a million (`CheapStateTests`, `EveryWidgetIsMeasuredTests.test_every_class_with_test_state_has_its_test_here`).
- **Test that would have caught it**: The stall test on the tree before and after, three rounds each, quoting max and the count over 100 ms.

### P-LAT-11 A view holds the whole stacked table of every file
- **Symptom**: Applying a model to 20 files of 238,000 rows by stacking them into one table peaked at about 5.2 GB and held the Tk thread up to 885.7 ms (1.3 s in another reading). One file at a time: about 0.5 GB and no tick over 100 ms. A training tab held 2,379,600 rows at a 3,019 MB peak; with only the rows it needed, 52,880 rows and 206 MB. Another tab opened the same set in 4.0 to 4.4 s at 0.23 GB instead of 12.6 to 13.2 s at 1.70 GB.
- **Cause**: The whole stack was loaded and kept where a summary, or one member at a time, was enough. The records do not establish what exactly froze the window.
- **Rule**: Never hold a whole stacked table for a view. Read stored facts, or process one member at a time, hand results over in pieces and free each member.
- **Kit**: `JobManager` (`on_progress`, results in pieces); `StallMonitor` catches the freeze; a memory peak check: none yet.
- **Test that would have caught it**: Stall monitor and peak memory of a child process during the action on the large preset.

### P-LAT-12 Heavy imports and whole-application builds before the window is mapped
- **Symptom**: The budget is a window on screen in under 1.5 s. Measured with 20,000 registered file names: window at 0.37 s, ready at 1.4 s, the same as with 277 files, because a restart does not rescan. One `scipy` import costs 110 ms; in a hover path that is felt.
- **Cause**: Importing pandas, scipy or scikit-learn at module level, building every tab at start, or rescanning files on restart.
- **Rule**: Map the window before the heavy imports. Import a tab's module when the tab is first built. No GUI module imports numeric packages at module level, and no data or job module imports tkinter.
- **Kit**: `tkkit/__init__.py` imports nothing heavy and numpy and Pillow are imported inside functions; the scan rule `no-tk` keeps tkinter out of the layers named in `no_tk` of `checks/config.json` (`ProductRuleTest.test_no_tk_layer`); a rule against numeric imports at module level in an interface module: none yet.
- **Test that would have caught it**: Start the application with an exit-when-mapped switch; assert the time and that no heavy module is in `sys.modules`. Import the data and job packages with `sys.modules["tkinter"] = None`.

### P-LAT-13 Stall gaps in which no Python ran
- **Symptom**: A timeline of the stall gaps showed gaps with 0 ms of Python callbacks in them.
- **Cause**: Tk's own geometry and paint work, about 0.4 ms per mapped widget on a tab switch (see P-TAB-1).
- **Rule**: Trace a gap to its callbacks before changing code. A gap with no Python in it is display cost: reduce mapped widgets and canvas items, not Python.
- **Kit**: `StallMonitor` report (worst ticks with their time); a per-callback timeline: none yet.
- **Test that would have caught it**: A probe that wraps each `after` callback in a timer beside the stall monitor.

### P-LAT-14 A burst of changes draws ten results and blanks the view between them
- **Symptom**: No failure was measured; the specification sets it: 20 context changes fired 10 ms apart must end in exactly one drawn result per view, the last one, and nothing blanks and flashes while it is recomputed.
- **Cause**: Every change submits a job and every result is drawn; the view is cleared when the request starts.
- **Rule**: Each view submits with its own job key, and a newer job with the same key supersedes the older one, which then calls nothing. Keep the old drawing and rows until the new result is ready.
- **Kit**: `JobManager.submit(key=...)` (latest wins); `Card.busy()`.
- **Test that would have caught it**: Fire 20 changes 10 ms apart; count draws per view (one, the last) and assert the canvas and the table are never empty in between.

---

## 2. Background jobs and processes

### P-JOB-1 A script without a main guard starts the application once per pool worker
- **Symptom**: A probe script hung with no output. Another, written by a second person later, opened four extra applications; they were hidden, so the window watcher saw 0 violations in 2,035 polls, but the probe's numbers were spoilt.
- **Cause**: On Windows the process pool spawns its workers. Each worker imports the main module again, so unguarded module code runs once per worker.
- **Rule**: Every script or test entry that can start the pool keeps its body under `if __name__ == "__main__":` and runs under a time limit (90 to 120 s).
- **Kit**: `checks/check.py` runs the suites in a child with a time limit, which catches the hang; the scan rule `main-guard` of `tkkit.testing.scans` finds a window, a process pool or `main()` started at module level (`EveryFileRuleTest.test_main_guard`).
- **Test that would have caught it**: Count the application's top-level windows across all child processes during a probe; scan scripts that name the job manager for a main guard.

### P-JOB-2 BLAS thread teams in pool workers
- **Symptom**: One 41 by 41 solve took 1.08 ms with BLAS threads and 0.01 ms with one thread, on a busy machine. A microbenchmark without a time limit ran for minutes and burned 2,400 CPU-seconds.
- **Cause**: The BLAS library wakes its whole thread team for every small call, in every worker.
- **Rule**: Set `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to 1 before numpy is imported, in the application and before the pool is made.
- **Kit**: `JobManager(blas_threads=1)` sets the three variables before the pool is made (a value already set wins); `tkkit.testing.watch.background_env()` sets them for the check's children. Held by `BlasThreadTests.test_pool_processes_get_the_blas_threads_asked_for`, which reads them back inside a worker.
- **Test that would have caught it**: Read the three variables back inside a worker.

### P-JOB-3 A Windows handle cut short by ctypes
- **Symptom**: Lowering the priority of pool workers failed silently.
- **Cause**: Without `restype` set to a handle type, ctypes cuts the 64-bit handle of `GetCurrentProcess()` to an int.
- **Rule**: Declare `restype` and `argtypes` for every ctypes call that takes or returns a handle. Test an operating-system side effect by reading the state back, not by the return value.
- **Kit**: `tkkit/runtime/jobs.py` declares `restype` and `argtypes` for the two calls that lower a pool worker's priority (`_win_kernel32()`, `_init_worker()`); a test that reads the priority class back inside a worker: none yet.
- **Test that would have caught it**: Read the priority class back inside a worker.

### P-JOB-4 The Python 3.8 process pool crashes when shut down with busy workers
- **Symptom**: Terminating busy workers after `shutdown(wait=False)` crashed the pool's management thread with `InvalidStateError`.
- **Cause**: The internals of `ProcessPoolExecutor` in Python 3.8.
- **Rule**: Drop the cancelled work items first, terminate the workers, then shut the pool down.
- **Kit**: `JobManager.shutdown()`, through `JobManager._pool_shutdown()`: the cancelled work items are dropped, the workers terminated, then the pool is shut down; held by `ProcessJobTests.test_shutdown_with_a_busy_pool_returns`.
- **Test that would have caught it**: Shut the pool down while a process job is busy; assert the process exits with no traceback.

### P-JOB-5 A process job that cannot be pickled
- **Symptom**: No failure is recorded; it was a convention from the start.
- **Cause**: A spawned worker imports the function by name and pickles its arguments and result.
- **Rule**: Process jobs are module-level functions that take and return picklable values. Fake jobs for tests live in a module, never a lambda. No Tk object (widget, variable, image, bound method of a widget) goes into a job's arguments or result.
- **Kit**: `JobManager.submit(kind="process")` (the spec: process jobs take picklable top-level functions).
- **Test that would have caught it**: Run each process function once through a pool with the spawn context; compare with a direct call.

### P-JOB-6 A job the user did not ask for runs beside the one they wait for
- **Symptom**: A status-refresh thread job ran pandas beside a search's chart redraws and pushed the Tk stall to 145 ms, over the 100 ms ceiling.
- **Cause**: pandas in a thread holds the GIL in long stretches (P-LAT-3), at the moment the Tk thread draws.
- **Rule**: Debounce a job the user did not ask for. Start it only when no job the user waits for is busy.
- **Kit**: `StallMonitor` catches it; a way to make a job wait for others: none yet (home: `JobManager`).
- **Test that would have caught it**: The stall monitor during the search with the refresh job enabled.

### P-JOB-7 The words shown at Cancel say less than the disk holds
- **Symptom**: After Cancel the page said "Cancelled: no file was written." A moment later one file was finished.
- **Cause**: The cancel callback runs at the click, on the Tk thread, while the worker may still be inside a file.
- **Rule**: A cancellable background writer and the page share a ledger. Each file is written under a staging name and put in place under the ledger's lock. Cancel closes the ledger, and the words come from what the close returns.
- **Kit**: `tkkit.runtime.ledger.WriteLedger` (`write()` under a staging name, `close()`, `summary()`); held by `CancelTests.test_cancel_inside_a_file_the_disk_holds_what_close_returned`.
- **Test that would have caught it**: Cancel inside a file, wait for the thread to end, compare the disk with the page's words.

### P-JOB-8 A debounce timer cancelled by hand keeps the application "busy" for ever
- **Symptom**: The test helper that waits for idle never returned after a notes field was flushed.
- **Cause**: The debounce helper held a key until its timer fired. A direct `after_cancel` left the key held.
- **Rule**: Run timers through one debounce helper. After a direct `after_cancel`, release the key at once.
- **Kit**: `tkkit.runtime.debounce.Debouncer`: `cancel()`, `flush()` and `cancel_all()` release the name they held (`DebouncerFakeTests.test_cancel_releases_the_name`); `tkkit.testing.harness.wait_for(..., timeout_s)` catches a hang.
- **Test that would have caught it**: Flush, then wait for idle with a timeout.

### P-JOB-9 Work on every keystroke; a debounce that never fires during a long gesture
- **Symptom**: The specification debounces input: a search reruns 150 ms after a change, a filter box after 120 ms, notes are saved 500 ms after the last keystroke. But a debounce restarted by every scroll event never fired during a long scroll, so few thumbnails were made. With a throttle, 252 thumbnails came in 1.23 s from row 12,000 of 20,000 names, with a longest Tk gap of 8.5 ms.
- **Cause**: Each event restarted the timer.
- **Rule**: Debounce input, then submit one keyed job. Work that follows a continuous gesture (scroll, drag, slider) is also throttled: ask at least every N ms. Make thumbnails in the process pool, the visible ones first, with a neutral placeholder until each arrives.
- **Kit**: `tkkit.runtime.debounce.Debouncer` for input and `Throttle` for a continuous gesture (`TabBase.debounce()` inside a tab); `JobManager` runs the keyed job. Held by `DebouncerFakeTests.test_ten_calls_in_a_burst_run_once_after_the_delay` and `ThrottleFakeTests.test_a_long_gesture_runs_every_interval_and_once_more_at_its_end`. Thumbnails made in the pool are application code.
- **Test that would have caught it**: Scroll without a pause for one second; assert thumbnails arrive during the scroll. Type 10 characters fast; assert one result is drawn.

### P-JOB-10 A worker touches a widget, or a tab switch disturbs a job
- **Symptom**: No failure is recorded; these conventions held. The acceptance test: 30 switches round the tabs during three jobs, and no job is cancelled, restarted or slowed.
- **Cause**: Tk is not thread-safe, and a tab that cancels its job when hidden loses the work.
- **Rule**: Every job callback runs inside the manager's poll on the Tk thread. A worker never touches a widget. Hiding a tab never cancels its jobs; their results are kept for it.
- **Kit**: `JobManager.poll()` from `after(15)`; `tkkit.runtime.call_in_tk()`.
- **Test that would have caught it**: Submit two jobs on one key and assert the first calls nothing; compare job ids and states before and after 30 tab switches.

### P-JOB-11 A job returns a note, or drops an input, and nothing says so
- **Symptom**: A job returned notes that no code displayed, so a warning was lost. In another case a run dropped every column of one kind because they were missing on more than 20 % of the rows, and the run said nothing.
- **Cause**: No reader existed for the result key; a threshold in the computing layer was not known to the page.
- **Rule**: Before adding a note to a job's result, find the code that shows that key; add the reader and a test in the same change. A readiness line states the share that is missing and what the run will do with it.
- **Kit**: `tkkit.blocks.FormRunPanel` (readiness list of fixed lines) is the place to say it; a check that every result key has a reader: none yet.
- **Test that would have caught it**: Assert the note is in the tab's `test_state()` after the job.

### P-JOB-12 A temp-folder cleanup prefix shared with the tests
- **Symptom**: The product removed its stale temp folders after 12 hours by prefix. The tests' temp folders used the same prefix, so a running test's folder could have been removed.
- **Cause**: Cleanup by name prefix in the shared temp directory.
- **Rule**: A temp folder the product cleans up gets a prefix that appears nowhere else. Search tests and product for it first.
- **Kit**: none yet.
- **Test that would have caught it**: Search the tree for the prefix; it appears only at its constant.

### P-JOB-13 A budget that cannot be met is kept on paper
- **Symptom**: An exhaustive scoring of 793 subsets took 1.65 s on 480 rows. On 30,000 rows it took 209.6 s, or 100.4 s over 8 workers, against a 10 s budget. It had been budgeted from a guess about its cost.
- **Cause**: The exact method needs one pass over the rows per parameter, subset and fold. Nobody had timed one fold at full scale before building against the budget.
- **Rule**: Time one unit of the exact computation at full scale before building against a budget. When exactness is worth more than speed, drop the budget in writing: say the count before the run, warn above 5,000 rows that it takes minutes, show the time left from the first batch, offer Cancel, save each finished part, and keep every other tab usable.
- **Kit**: `FormRunPanel` (Run, Cancel, `ProgressSlot`); `JobManager` (`on_progress`, `cancel()`).
- **Test that would have caught it**: Run it at 30,000 rows under the stall monitor; assert progress, cancel and tab switches work throughout.

---

## 3. Tab switching and hidden tabs

### P-TAB-1 Mapping a notebook pane again costs per widget
- **Symptom**: One tab's switch cost 36 ms before any paint. Hiding its canvases and turning its `<Configure>` handlers into no-ops changed nothing. A bare frame of N children showed the cost: about 0.47 ms per mapped descendant each time a `ttk.Notebook` pane is mapped again, so 35 ms for a tab of 70 widgets. Before the fix, 3 to 4 of 30 switches under load were over 50 ms, and the switch during a long run had a median of 53 ms against a 50 ms budget.
- **Cause**: `ttk.Notebook` unmaps the old pane and maps the new one with all its descendants on every switch (Tk 8.6 on Windows).
- **Rule**: Leave the notebook's panes empty. Put the tab frames in a stack placed over them and raise the shown one. Measured select plus idle per switch: 22 to 7 ms, 36 to 9 ms, 17 to 9 ms; the switch during a long run went from a median of 53 ms to about 19 ms.
- **Kit**: `tkkit.blocks.AppShell` (the tab stack: frames raised in place).
- **Test that would have caught it**: Time select plus idle for each tab; assert under 50 ms. Probe the cost per widget with a bare frame of N children before changing a tab.

### P-TAB-2 A covered but mapped tab still pays Tk's display
- **Symptom**: With the stack, a frame of 2,000 canvas items that is covered by a sibling still pays 37 ms of display; unmapped it pays 0. Under real jobs the stack read p95 19.0 to 25.8 ms, p99 25 to 38 ms, max 41 to 157 ms (11 runs, 2 missed at 99 and 157 ms). With hidden tabs unmapped: p95 13.6 to 15.5, p99 18 to 30, max 43 to 81 ms (once 155) over 9 runs. Before the stack, four quiet runs read p99 21.9 to 26.8 and max 41.7 to 67.9 ms. So the stack made the switch cheap (median 12 to 15 ms against 30 to 35 ms) and the stall under jobs worse: 4 of 13 quiet readings missed.
- **Cause**: A mapped frame under a sibling is still displayed by Tk. The extra lateness falls in the 40 ms after a switch, outside Python, about 10 ms per switch. The Python draws of hidden tabs were the same in both modes. Why a raise costs more there than a remap is not established.
- **Rule**: Know the trade before choosing. Measure both the switch and the stall under jobs, on both modes. When the plot size or the interface size changes, unmap ("park") the hidden tabs so that they redraw when shown.
- **Kit**: `AppShell` tab stack and `StallMonitor` (`--stall-report`); a tab that sets `TabBase.park_when_hidden` is unmapped while hidden, and `AppShell.park_hidden_tabs()` unmaps every covered tab before a change of all tabs at once (`TabStack.test_parked_tab_is_unmapped_while_hidden`, `TabStack.test_park_hidden_tabs`). The kit's rule "hidden tabs cost nothing" holds for Python draws, and for Tk's display only of a parked tab.
- **Test that would have caught it**: The switch latency test and the stall test under real jobs, each run on both modes, five quiet runs each.

### P-TAB-3 What a raised stack breaks
- **Symptom**: With a stack, hidden frames stay mapped. Four things change: `winfo_viewable` no longer answers "is it on screen"; hidden tabs keep their size; keyboard focus can sit in a hidden tab; nothing announces that a tab was shown.
- **Cause**: A covered frame is still mapped in Tk's eyes.
- **Rule**: Give the shell its own "is this widget shown" question. Keep focus out of hidden tabs. Publish an event when a tab is shown.
- **Kit**: `AppShell.shows(widget)`; `shell.bus` event `tab_shown`; `AppShell._focus_guard()` moves the focus out of a covered tab (`TabStack.test_focus_does_not_stay_in_a_covered_tab`).
- **Test that would have caught it**: After every switch assert the focus widget is in the shown tab; after a size change assert a hidden tab did no drawing and redraws on show.

### P-TAB-4 A tab switch repaints every canvas item
- **Symptom**: A chart of 600 points (about 780 items) cost 7 to 15 ms of each switch to its tab, with no Python render in it. At 900x600, 600 ovals took about 25 ms of paint; hiding one kind of item at a time showed the ovals were 14 of 26 ms.
- **Cause**: Showing the canvas renders nothing in Python, but Tk paints each item again.
- **Rule**: Only fewer or cheaper items make a switch faster. Drawing the points and the guide lines under them as one image took the paint from 25 ms to 11.5 ms.
- **Kit**: `tkkit.plot.style.ChartStyle` (raster threshold); the project also used an image for 1 to 1,000 points on charts that are switched to often, which the spec does not state: none yet.
- **Test that would have caught it**: The median of 20 switches to that chart, under 25 ms.

### P-TAB-5 A chart re-renders when its tab is shown, for no reason
- **Symptom**: No fault is recorded; the rule was built in after P-LAT-6.
- **Cause**: A map event can trigger a full render although nothing changed.
- **Rule**: On map, render again only when something changed while the chart was hidden (data, size factor). A new size goes through the debounced `<Configure>` path.
- **Kit**: `TabBase.mark_stale()`; `Chart.redraw()`.
- **Test that would have caught it**: Count renders over a plain tab switch: 0.

### P-TAB-6 A tab built before the project is open lists nothing
- **Symptom**: After the application was reopened with a stored workspace, a tab that read the store in its constructor listed nothing, and no event came later to fill it.
- **Cause**: Tabs are built before the first-paint step opens the project.
- **Rule**: A tab's reads of the store at build go through a "when ready" call that runs at once when the project is open and otherwise after it opens.
- **Kit**: `AppShell.when_ready(fn)` and `TabBase.when_ready(fn)`: at once when the application is ready, else after `AppShell.set_ready()` (`Ready.test_when_ready_waits_for_set_ready`).
- **Test that would have caught it**: Close and reopen the application with 2,000 stored records; read the list back.

### P-TAB-7 A tab that caches a table does not follow a setting change
- **Symptom**: After a setting that renamed the groups, one tab kept its old table and showed 0 matched rows. Every test passed. Only a walk of the sample data with each setting showed it.
- **Cause**: The tab re-read on one kind of the "data changed" event. The new setting published another kind.
- **Rule**: When a setting changes keys or names, list every tab's subscriptions. Every tab that caches a prepared table re-reads on that kind.
- **Kit**: `shell.bus` (`context_changed`) and `TabBase.on_context(ctx)` give one path; a check that every caching tab subscribes: none yet.
- **Test that would have caught it**: Walk the same data once with each setting and compare the counts on every tab.

### P-TAB-8 A pane keeps the numbers of the previous context
- **Symptom**: After the context was switched to a second dataset that had no reference data, the first dataset's item, candidates table, fit chart and "R2 here 0.88" stayed on screen. Only one small chart said there was no data. A person saw it in a walk; no test did.
- **Cause**: The panes had no state for "nothing can be computed here", so nothing cleared them.
- **Rule**: A pane never shows numbers of a context other than the one in the context bar. Each pane has an empty state that says in words why it is empty.
- **Kit**: `tkkit.widgets.EmptyState` (same size as the loaded panel); `TabBase.on_context(ctx)`.
- **Test that would have caught it**: Switch the context to a dataset with no reference data; assert every pane holds its empty sentence or values of the new dataset.

### P-TAB-9 A data filter that lives in one tab
- **Symptom**: A row condition set in one tab let other tabs search and plot rows that the first tab then left out, and one page ignored it. The user said they were not sure what the filter applied to.
- **Cause**: The scope of the data was kept as one tab's state.
- **Rule**: A condition that scopes the data belongs to the shared context bar and every tab obeys it. A stored result says the condition it was found under and offers to redo it when the scope differs; it is never redone or dropped silently.
- **Kit**: `tkkit.widgets.ContextBar`; `shell.bus` (`context_changed`).
- **Test that would have caught it**: Set the condition; assert every tab's row count equals the scoped count.

---

## 4. Layout that moves with data

An independent reviewer read the captures and the layout code after the user asked whether any
layout changes as data comes in. Nobody had looked. The review listed 28 findings; the entries
below that say "review" come from it. Some were seen in captures, some only read in the code.

### P-MOV-1 Busy words packed into a card's title line
- **Symptom**: "Updating..." packed after a card's title widened a left column by 99 px. Seven charts were redrawn at 649 px and again at 550 px, 50 to 70 ms of Tk each, on every context change. After the fix a change went idle in about 110 ms instead of 280 to 420 ms.
- **Cause**: A size change of one packed widget lays the whole column out again. Every chart in it draws at the new size and again at the old one.
- **Rule**: What shows only while a job runs is placed (`place`), never packed or gridded.
- **Kit**: `tkkit.widgets.Card.busy(text)` / `idle()` (the words are placed in the title line, never packed: no size change); `tkkit.testing.layout.LayoutProbe.assert_stable` catches it.
- **Test that would have caught it**: Record the card's geometry idle and busy; assert equal. Count chart renders per context change.

### P-MOV-2 A line whose height follows its words
- **Symptom**: A readiness line read one line while loading and three lines after. With a table and a row-count line that also changed height, a setup column was laid out twice per change, 40 to 60 ms each. Review: a readiness list and notes above the setup cards change height with the data; lines above a result chart appear after a run and the chart moves; an "in use" line wraps to 1 or 2 lines.
- **Cause**: A label's height follows its text. A row appears only when it has something to say.
- **Rule**: Give every line that follows the data a fixed number of lines from the start, the surplus behind "more...". Hold a changing line's height until its new words come. Never change a row's weight from the data.
- **Kit**: `tkkit.widgets.Slot(lines=...)`, `FixedLabel(lines=...)`; `FormRunPanel` (readiness list of fixed lines); `ResultPages` (fixed summary lines).
- **Test that would have caught it**: Record the column's geometry while loading, loaded and after a run; assert equal.

### P-MOV-3 A column's width follows a title built from the data
- **Symptom**: Review, seen in captures: a left column was 570 px wide with data and 390 px without, and the chart pane beside it was laid out again. A card's title was built as "<item> <n> points grid <size>", so the card asked its width from the data, and the column had no fixed width.
- **Cause**: A gridded column with no fixed width takes the requested width of its widest child, and that child's text came from the data.
- **Rule**: Give the column a fixed width. Keep a card's title short and constant; put facts that follow the data in a caption or tooltip.
- **Kit**: `Card` (never changes its outer size from content); `FixedLabel`; `LayoutProbe.assert_stable` catches it.
- **Test that would have caught it**: Compare the column's width between the empty and the loaded state.

### P-MOV-4 A notice gridded in as a new row pushes content out of its card
- **Symptom**: Review, seen: an amber or red notice was gridded into a row between a table and the rows under it. Its height followed its text and its 1 to 3 buttons. At 1280 wide the heading under it was cut and a list and a message were pushed out of sight; at 2048 the table was left 3 rows high.
- **Cause**: The notice had no reserved room, so showing it took the room of its neighbours.
- **Rule**: A notice has a fixed-height slot in its card, with its buttons on one row, or it lies over the content. It is never shown by inserting a row. The rows under it keep a minimum size.
- **Kit**: `Card.notice(text, kind, actions=())` (fixed-height slot); `Slot`.
- **Test that would have caught it**: Record the card's children with and without the notice; assert equal geometry and that no child ends outside its parent.

### P-MOV-5 A table whose height follows its row count squeezes its neighbours
- **Symptom**: A status table grew to 7 rows on a fixture with more groups and squeezed two charts to "Too small" at 1280x775. Every walk on the 4-group sample had passed. Review, seen: at 2048x1152 the same table took the height and left the chart beside it a plot of about 100 px.
- **Cause**: The table's host set its height from the row count; other code then folded and hid cards from the window height.
- **Rule**: Give the table a constant height (the project took 4 rows) with its own scroll. The charts' row keeps a minimum size for a plot. Walk a fixture with more rows than fit.
- **Kit**: `VirtualTable` in a fixed-size panel (`FilterTablePanel`, `MasterDetailPanel`); `LayoutProbe.assert_stable` catches it.
- **Test that would have caught it**: Geometry of the neighbours with 4 and with 7 rows.

### P-MOV-6 A grid weight or a column set chosen from the data
- **Symptom**: Review: a page gave a table column a fixed minimum of 450 px while its columns summed to 664 px, so the last column was cut while the chart side had room; and the split's weight was set from whether a row had a note, so the split flipped with the data. Elsewhere a table changed which columns it shows with the data, and a name column of 96 px cut the names.
- **Cause**: Layout options (`weight`, `minsize`, `displaycolumns`) were computed from the content.
- **Rule**: Fix weights and minimum sizes for the widest content the design allows. Never set a weight or the shown column set from the data.
- **Kit**: `VirtualTable` (columns sized once; where the columns must follow the data set, `set_table(columns, rows)` changes both in one step and the table's own size stays: `ColumnsAndRowsTest.test_set_table_replaces_columns_and_rows_together`); `LayoutProbe.column_widths` and `overflow` catch it; a scan for weights set in a fill path: none yet.
- **Test that would have caught it**: Column widths and pane widths equal between the empty state, the loaded state and a second data set with longer names.

### P-MOV-7 A line inserted above the tabs moves every tab
- **Symptom**: Review, read in the code: a line about the reference data was inserted above the tab area when that data changed, so every tab moved by 1 to 2 lines.
- **Cause**: A widget of the shell was gridded in and removed with the data.
- **Rule**: Reserve the row from the start, or show the text in the status bar.
- **Kit**: `Slot`; `tkkit.widgets.StatusBar` (message and note slots); `AppShell`.
- **Test that would have caught it**: Record the tab area's y and height with and without the line.

### P-MOV-8 A details pane and its sash move with the selection
- **Symptom**: Review: the details content and the sash moved with what was selected. Earlier, a list sized by moving a sash came out one line short after a single move, and after a resize the sash stayed where it was.
- **Cause**: The sash was placed from the content's size. The panes settle after a sash move, so one move is not enough.
- **Rule**: One fixed-height details pane with its own scroll. The sash stays where the user put it, remembered per layout. When code fits a sash, measure again after each move, in a loop bounded to 3 tries, and refit on resize unless the user placed it.
- **Kit**: `tkkit.widgets.Splitter` (a sash that stays where the user put it); `MasterDetailPanel` (fixed-height detail).
- **Test that would have caught it**: Select items with short and long details; assert the sash position and pane sizes are equal. Assert the visible line count after a fit and after a resize.

### P-MOV-9 A scroll bar that shows and hides makes a `<Configure>` loop
- **Symptom**: A scrolled column went 553 and 543 px wide and 584 and 601 px high in a 597 px canvas, for ever: about 7,000 Tk callbacks a minute. One test hung at its first idle wait, and nine runs of the check failed on their 900 s limit. Every targeted test and every walk had passed. Review found the same risk elsewhere: a scroll bar's appearing changed a canvas's width.
- **Cause**: The bar shows, the column gets narrower and wraps taller; the bar goes, the column gets wider and shorter. The `<Configure>` handler changes the size it reads.
- **Rule**: Always reserve the scroll bar's room: give its grid column a minimum size of the bar's width, so the content's width never depends on the bar (about 14 px at 96 dpi). After any change to a `<Configure>` handler, run the whole suite, not only the tab's tests.
- **Kit**: Rule 2 of the kit (a scroll bar's room is always reserved) in `VirtualTable` and the panel blocks; `checks/check.py` time limit catches the hang.
- **Test that would have caught it**: Map the column at the heights around the canvas height; assert the count of `<Configure>` callbacks settles.

### P-MOV-10 A hang in `update()` that stack dumps cannot name
- **Symptom**: Stack dumps of the hung test of P-MOV-9 showed only `update`.
- **Cause**: The loop is made of Tk callbacks that are each short.
- **Rule**: For a hang, count Tk callbacks per function and log the sizes the looping handler reads.
- **Kit**: `tkkit.testing.harness.ConfigureCounter` counts the `<Configure>` events per widget while the loop is pumped and lists the busiest first (`ProbeTest.test_the_configure_counter_names_the_widget_that_keeps_resizing`). A pump that fails by itself above a count: none yet.
- **Test that would have caught it**: A pump that fails when one handler runs more than N times in a second.

### P-MOV-11 A scrolled column gets no `<Configure>` when a part opens inside it
- **Symptom**: A list was squeezed to its header when a card opened inside a scrolled column.
- **Cause**: A canvas window item with a set height gets no `<Configure>` when a child grows inside it.
- **Rule**: Bind the inner cards' `<Configure>` to the function that fits the column.
- **Kit**: `tkkit.widgets.ScrollFrame`: `refit()` runs from the inner frame's `<Configure>` and from every widget given to `watch()` (`ScrollFrameTest.test_a_watched_child_that_grows_refits_without_a_configure_of_the_column`, `ScrollFrameTest.test_a_part_that_opens_inside_a_child_reaches_the_scroll_region_unwatched`).
- **Test that would have caught it**: Open the part; assert the list's height in lines.

### P-MOV-12 A container whose children all fold keeps its old height
- **Symptom**: A card whose list and filter row were both folded stayed 250 px high and empty.
- **Cause**: A grid master whose slaves are all removed keeps the size it last had.
- **Rule**: Keep one 1 px frame that never folds in any container whose children can all be removed.
- **Kit**: `Slot` (a fixed-size frame whose child appears and disappears); the `grid_remove` / `pack_forget` outside a Slot scan.
- **Test that would have caught it**: Fold everything; assert the card's height.

### P-MOV-13 Widgets packed in and out with the data
- **Symptom**: Review: a card grew with its message and its options; a "show failed" control and a note packed in and out. The project itself removed empty note labels (`grid_remove`) to win room on the short window, which is the opposite of a reserved slot.
- **Cause**: `pack_forget` and `grid_remove` were used to show and hide content that follows the data.
- **Rule**: Content that comes and goes has a slot of fixed size. Fold a part away only by the window's size class, never by the data, and say in the test which size class it is.
- **Kit**: `Slot` (`show`, `clear`); the `grid_remove` / `pack_forget` outside a Slot scan, with its allow comment for a size-class fold.
- **Test that would have caught it**: The set of mapped widgets is the same across states, except widgets declared as slots.

### P-MOV-14 Table columns fitted again on every fill
- **Symptom**: Review: the column fit ran after every fill of the rows, in five tabs. Column widths then follow each batch of data. The same call was in the slow ticks of P-LAT-9.
- **Cause**: The fit measures the content, so new content gives new widths, and each fit costs Tk calls.
- **Rule**: Fit when the column set changes, not on each fill.
- **Kit**: `VirtualTable.fit_columns()` (explicit, not per fill); the `fit_columns` in a fill path scan; `LayoutProbe.record` keeps every table's widths by column (`layout.column_widths()` returns `{column: px}` for a `VirtualTable`) and `compare()` names the column that changed (`TableAndChartTest.test_the_kit_s_table_gives_its_widths_by_column_and_a_widened_one_fails`); a table that cannot be read raises `ProbeError`.
- **Test that would have caught it**: Column widths equal between the empty and the loaded table and after a second data set with longer names.

### P-MOV-15 Status bar parts that change width with their text
- **Symptom**: Review, read in the code: the job indicator's label changed width between "No jobs" and "12 jobs"; the status message and the note competed for width.
- **Cause**: Labels sized by their text share one row.
- **Rule**: Cut the message to its room with a tooltip. Give the note slot and the job indicator fixed widths.
- **Kit**: `StatusBar` (message slot with ellipsis, note slot of fixed width, job indicator of fixed width); `JobIndicator`. Where the room is short the message is cut and the words that say there is more, "(click for all)", stay whole: `Slot.show(tail=)` (`StatusBarTest.test_the_words_that_say_there_is_more_stay_whole_and_the_message_is_cut`).
- **Test that would have caught it**: The status bar's geometry is the same with 0 and with 12 jobs and with a long message.

### P-MOV-16 A list whose height changes with the page shown
- **Symptom**: Review: a run list's height changed with the result page, and the detail card under it jumped.
- **Cause**: The page's content set a row's size.
- **Rule**: A constant list height; the filter row and the notes row stay in place on every page.
- **Kit**: `MasterDetailPanel`; `ResultPages` (stacked pages).
- **Test that would have caught it**: Record the list and the detail card on every page; assert equal.

### P-MOV-17 Chart titles and captions that switch with the neighbours' height
- **Symptom**: Review: chart titles and captions were switched on and off by a height that followed the data. Earlier, a chart read "Too small" (140 px high) only in the state where a selection was not in use, because its title followed the neighbouring card's height.
- **Cause**: The decision was taken from a size that the data changes.
- **Rule**: Decide once by the window's size class. A chart keeps or drops its title from its own height against a threshold of its own.
- **Kit**: `Chart.reserve()` keeps every band, so the plot rectangle depends on the canvas size and the scale only (`ReservedBands.test_the_plot_is_the_same_rectangle_in_every_state`); `tkkit.blocks.ChartPanel` reserves the chart it is given and has a reserved caption (`ChartPanelTest.test_a_chart_of_the_kit_keeps_its_plot_rectangle_through_every_state`); `LayoutProbe` records each chart's plot as `<name>.plot`; `Chart.layout()` reports `left_out`.
- **Test that would have caught it**: Loop over the tab's states at one window size; assert the charts' plot rectangles are equal.

### P-MOV-18 No check compared a tab's geometry between its states
- **Symptom**: After days of green tests the user asked whether layouts move with the data. The tests proved only that nothing lies over a plot, that nothing is cut at the smallest window, and the latency. The review then found 6 blockers and 22 other findings.
- **Cause**: No test recorded the place and size of a tab's parts in more than one state.
- **Rule**: Build the measurement before the fixes. For each tab and state record x, y, width and height of the named containers and assert they are equal: empty, loading, loaded, with a notice, with nothing kept, in error, after a run, and after a second data set with longer names. Do it at the smallest window and at the user's display, at 96 and 120 dpi. Also: column widths equal; no child ends outside its parent; no label wider than its room; the same set of mapped widgets. The test must be red on the findings a person saw before any fix.
- **Kit**: `LayoutProbe` (`record`, `diff`, `assert_stable`, `overflow`, `text_fits`, `column_widths`); `TabBase.probe_widgets()`; the layout step of `tools/walk/walk.py` and the HTML report. A state the probe cannot read is an error (`ProbeError`), never a silent pass (`StallTest.test_a_probe_that_cannot_read_a_table_is_an_error_of_its_step`), and the template's list of regions that may move (`ALLOW` of `tools/walk/steps.py`) is empty.
- **Test that would have caught it**: That test.

---

## 5. Crowding and small windows

### P-CRW-1 Each fix moves "Too small" to another chart
- **Symptom**: Each fix of a three-chart tab at 1280 px moved "Too small" to another chart; it took ten walks. Two runs later two charts (one of 228x148 px) still read "Too small". In later runs every test passed while the first walk showed "Too small" and a squeezed summary; five walks were needed.
- **Cause**: Each capture was read only for the chart just changed. A fix for one chart takes the room of another.
- **Rule**: List every chart of the tab. After a change read each one in every capture, at the smallest window at 96 and 120 dpi and at the large size. "Too small" at the reference size fails the walk and is fixed in the same run.
- **Kit**: `tkkit.plot.rules.check_chart` and `ChartLayout.too_small`; `tools/walk/walk.py` records every chart's rule check per step.
- **Test that would have caught it**: Per tab, loop over its states and assert no chart reports `too_small`.

### P-CRW-2 A state the walk did not reach
- **Symptom**: A chart read "Too small" at 1280x775 only when a selection was not in use. The walks had only reached the "in use" state. A later regression passed the suite because its test covered one state.
- **Cause**: States were not listed, so only the common one was walked.
- **Rule**: List every state of each touched tab (in use or none, options open or folded, table shown or hidden, note or none, each empty state) and walk each. The test loops over the same list.
- **Kit**: `tools/walk/steps.py` (the walk is a list of steps); `LayoutProbe.record(state_name, ...)`.
- **Test that would have caught it**: `for state in (...)`: assert no chart is too small.

### P-CRW-3 A weight-0 column pushes the right side off the window
- **Symptom**: Two suggestion buttons per line widened a column and cut every button on the right. In another run a row of buttons and two table columns were off the right edge while all 114 tests passed. ttk buttons added to it: they have a minimum width of 11 characters.
- **Cause**: A grid column of weight 0 grows to its widest child.
- **Rule**: Size what goes into a weight-0 column for the smallest window at 125 %: one button per line, `wraplength` on labels, `width=-4` or 0 on small buttons. A toolbar wider than the window gets a second row. Read the right edge of every capture.
- **Kit**: `LayoutProbe.overflow` catches it; `Segmented(variant="wrap")` for button rows; the ttk button minimum width in the theme's styles: none yet.
- **Test that would have caught it**: Every child ends inside its parent at 1280x775 at 120 dpi.

### P-CRW-4 A long free-text column hides the numeric ones
- **Symptom**: The short numeric columns the user reads were off the right edge of a table.
- **Cause**: The long text column came first and took the width.
- **Rule**: Put the long free-text column last.
- **Kit**: `LayoutProbe.column_widths` shows it; nothing prevents it: none yet.
- **Test that would have caught it**: The right edge of the last numeric column is inside the table at the smallest window.

### P-CRW-5 Four charts in one card on a short window
- **Symptom**: At the smallest window whole cards were pushed off the bottom and four result charts read "Too small", while every test passed.
- **Cause**: The charts shared one card, empty notes took rows, and buttons were wide.
- **Rule**: Lay out for the short window first. One chart per page behind a page switch. Options the user sets once fold behind a button or sit in a scrollable column. A list folds to its current line before a chart shrinks.
- **Kit**: `ResultPages` (`Segmented` + stacked pages); `ChartPanel`.
- **Test that would have caught it**: The capture at the smallest window and the "Too small" loop of P-CRW-1.

### P-CRW-6 Text under or beside a chart takes the chart's room
- **Symptom**: A two-line note under a bar chart left 2 of 3 bars in view at the smallest window; one line, with weight 0 on a hidden chart's row, gave 3 of 3 (which of the two mattered was not measured). At 1280x775 at 125 % a chart was 309 px wide: a line that took text moved out of the chart wrapped to two lines, took the caption's row, and the caption was left out again. A chart title that repeated the card's title took the caption's room as well.
- **Cause**: Wrapped lines and duplicated titles take height; a chart's caption is the first thing to give way.
- **Rule**: A line under a chart is one line on a short tab, cut with the whole text on hover. The row of a hidden chart gets weight 0. Drop a chart title that repeats the card's title. After moving text out of a chart, walk again at the tightest setting and read what the chart left out.
- **Kit**: `FixedLabel(lines=1)`; `ChartPanel` (reserved caption); `ChartLayout.left_out` says what did not fit.
- **Test that would have caught it**: Assert the caption is drawn and not in `left_out` at 1280x775 at 120 dpi.

### P-CRW-7 A fold threshold thought of as a window size
- **Symptom**: A list folded on the large window too.
- **Cause**: The threshold was a scaled length: 800 design pixels are 1000 real pixels at 125 %, and the tab there is about 915 px high (about 590 px at 1280x775).
- **Rule**: Set fold thresholds from the tab heights the walk measures at both sizes, and write both heights down. The project chose 640.
- **Kit**: `TabBase.fold_height_px` (default `theme.SIZE["fold_h"]`: 640 real pixels, never passed through `P`), `TabBase.size_class()` and `on_size_class()`; held by `Folds.test_size_class_follows_real_pixels_and_changes_only_at_the_threshold`, also at 125 %. The walk records the sizes.
- **Test that would have caught it**: Assert the list is open at the large size and folded at the small one.

### P-CRW-8 A minimum height grown by the full scale factor
- **Symptom**: A body minimum raised by the full plot-size factor pushed a notes line out of the 1280x775 tab at plot size 150 %. With 0.3 times the factor a canvas went from 533x215 to 533x290 and the notes line stayed.
- **Cause**: The minimum grew linearly with the zoom while the window did not.
- **Rule**: A minimum that grows with a scale grows by a share of the factor. Keep it only after a walk at the smallest window at the larger scale shows every line and chart.
- **Kit**: `ChartStyle` (minimum plot size) is the home; the share rule: none yet.
- **Test that would have caught it**: A walk at plot size 150 % on 1280x775.

### P-CRW-9 A new control makes the top bar take two rows at 120 dpi
- **Symptom**: One new control made the top bar ask 1355 px at 1280x775 at 120 dpi (996 px at 96 dpi). It took two rows, the tabs lost 36 px, and charts below read "Too small". The bar-fit test ran at 96 dpi only and passed. After the fix (fields from 14 to 9 and 18 to 15 characters, gap from 16 to 12 px) the five fields take 1,263 of 1,280 px: 17 px to spare.
- **Cause**: A row of labelled comboboxes grows with dpi and with each field. The fit was tested at one dpi.
- **Rule**: Every fit test (top bar, a room, a small window) has a 120 dpi class beside its 96 dpi one. Measure the bar's requested width each time a field is added.
- **Kit**: `ContextBar` (fixed widths); `tkkit.testing.harness.make_root(size, dpi=120)`; `LayoutProbe.overflow`.
- **Test that would have caught it**: The bar is one row with each control whole at 1280x775 at 96 and 120 dpi.

### P-CRW-10 A wrapping button row overflows its card, or one control lies over another
- **Symptom**: Review, seen: the last buttons of a page switch ran into the right edge of their card at 1280 px. In another tab a row of view buttons ran under a drop-down, which covered the last button.
- **Cause**: The reflow computed each row from its own buttons, but `grid` shares column widths between rows; and the card's padding was not subtracted from the room.
- **Rule**: Give each row of a wrapping control its own frame. Subtract the parent's padding. Let buttons give way to a second line or a drop-down under a width.
- **Kit**: `Segmented(variant="row"|"wrap")` (rows are measured, never overflow their parent).
- **Test that would have caught it**: At 120 dpi no two controls of the row intersect and each ends inside the card.

### P-CRW-11 The action button is under the fold, and pinning it clips what is above
- **Symptom**: At 1280x775 the card with Run, Cancel and the progress bar was cut at the bottom of its pane: the Run button was under the fold. After the row was pinned at the pane's bottom, review saw the card above it clipped under the pinned row. The pinned row's layout was also what started the loop of P-MOV-9.
- **Cause**: A scrolled setup column and a fixed action row share one pane height.
- **Rule**: Pin the action row outside the scrolled part. The part above ends over it and visibly scrolls. The readiness lines may scroll; the button may not.
- **Kit**: `FormRunPanel` (form rows, readiness list, Run/Cancel, `ProgressSlot`).
- **Test that would have caught it**: At the smallest window the Run button is inside the window and no card's bottom is under the action row.

### P-CRW-12 Panes side by side that do not fit, and lists of one row
- **Symptom**: Three panes side by side did not fit 1280x775: with the details under the table, the table shows 5 rows and the list 6 lines (10 rows with nothing selected); at 2048x1152 at 125 % it shows 19 rows and 15 to 17 lines. Elsewhere at the smallest window a feature table showed 1 row and a list 4 rows, and review saw a table of 3 to 4 rows above an empty details pane.
- **Cause**: A fixed arrangement of panes, and fixed-height neighbours that take a list's room.
- **Rule**: Switch the arrangement at a width threshold (the project took 1,500 px at 100 %). State a minimum row count per list at the smallest window and test it.
- **Kit**: `MasterDetailPanel`; `Splitter`; a width-class switch: none yet.
- **Test that would have caught it**: At both window sizes count the visible rows of each list and assert the minimum.

### P-CRW-13 A chart that does not use the room it has
- **Symptom**: Review, seen: a plot about 270 px wide in a card of 1230 px. A capture audit also reported a chart page as small at 2048x1152 with its title and legend cut although there was room; when the builder looked, that did not reproduce: the chart was 1296x661 with its title whole (see P-CAP-7).
- **Cause**: Not established in the records for each case; in one, fixed-size neighbours and an aspect rule left the room unused.
- **Rule**: A chart fills its room. Text is cut only when there is no room.
- **Kit**: `check_chart` flags cut text without an ellipsis; a check that a chart fills its panel: none yet.
- **Test that would have caught it**: The chart's width is at least a stated share of its card at the large size, and `left_out` is empty there.

### P-CRW-14 A large interface size on the smallest window
- **Symptom**: At interface size 150 % on 1280x775 not everything fits.
- **Cause**: Fonts and spacing are 1.5 times larger in the same pixels.
- **Rule**: Decide it in writing: 150 % is complete from 1920x1080. On 1280x775 it must stay usable: every control reachable (a folded card gives its room back, a toolbar wraps or scrolls, nothing is cut with no way to it). There a table need not show rows and a chart may say "Too small"; at 100 % it may not.
- **Kit**: `tkkit.theme.init(root, scale=...)`; `LayoutProbe.overflow`; `ChartLayout.too_small`.
- **Test that would have caught it**: At 150 % on 1280x775 every control is inside its parent or reachable by a fold or a scroll.

### P-CRW-15 A chart under a list loses its legend and caption on a short window
- **Symptom**: The first walk at 96 dpi showed a new chart without legend or caption under a run list; every test had run at the default size. The page then folded its list and notes under a window height of 760.
- **Cause**: Fixed-height neighbours take the chart's room, and the chart lets its legend and caption go first.
- **Rule**: Fold secondary panels under a height threshold so the chart keeps its legend and caption. Walk a new chart at the smallest window at 96 dpi too, and read what it left out, not only what it drew.
- **Kit**: `ChartLayout.left_out`; `tools/walk/walk.py` at given sizes and dpi.
- **Test that would have caught it**: At content heights 720 to 775 the chart's layout reports legend and caption present.

---

## 6. DPI, scaling and font sizes

### P-DPI-1 "1280x775" meant two different windows
- **Symptom**: A capture named 1280x775 was 775 px tall including the menu bar: a content area of about 750 px. At 120 dpi one chart read "Too small" only with that 750 px area (159 px under its title). The builder and the tester had looked at two different windows.
- **Cause**: `root.geometry("1280x775")` sizes the content. The menu bar comes on top, so the frame is about 800 px tall at 120 dpi. A capture or a person measures the frame.
- **Rule**: Say "content" or "frame" with every size. Define the smallest window as the content size Tk reports and test layouts down to a content height of 720. Each walk writes the root's `winfo_width` and `winfo_height` beside its captures.
- **Kit**: `harness.make_root(size, dpi)` gives a client area of exactly `size` real pixels (`MakeRootTest.test_size_and_dpi_scale_are_the_ones_asked` asserts `winfo_width` and `winfo_height`); `tools/walk/walk.py` writes the size and the dpi with every walk and in every capture's name.
- **Test that would have caught it**: Assert `(winfo_width, winfo_height)` after sizing; lay out each tab at content heights 720 to 775.

### P-DPI-2 Findings that show only at 125 %
- **Symptom**: The tester's "too small" charts did not show in the builder's walk at 1280x775 at 96 dpi. At 120 dpi six small charts were 161x237 px and a heat map 528x150 px, both too small. The tester's application ran at the machine's 125 %.
- **Cause**: The same window in pixels holds less at a higher dpi; it is the tightest case.
- **Rule**: Walk room fixes at the smallest window at 96 dpi, the smallest window at 120 dpi, and the large size at 120 dpi. Call a room finding fixed or not reproduced only after both dpi.
- **Kit**: `harness.make_root(size, dpi=96|120)`; `tools/walk/walk.py` (window sizes and dpi).
- **Test that would have caught it**: The room test as two classes, one per dpi.

### P-DPI-3 The option database overrides a ttk style's font
- **Symptom**: Every section title had always been plain; the bold title style did nothing. No test reads a font, so nothing failed.
- **Cause**: `option_add("*Font", ...)` wins over a font set in a ttk style.
- **Rule**: Pass `font=` on the widget itself. Check every style or theme change in a capture.
- **Kit**: `tkkit.theme` (`init` makes the named fonts `FONT` and the ttk styles); `ThemeTest.test_a_label_given_the_bold_font_as_an_option_really_is_bold` reads a label's font back.
- **Test that would have caught it**: Read the title label's font and assert its weight.

### P-DPI-4 Unstyled widgets inside a card
- **Symptom**: Under a card, a ttk frame, label, check button or radio button without a style turned white, and after a dynamic rebuild an explicit grey style had to be painted again. A person also saw a list with a black one-pixel border and plain tk radio buttons that did not grow on the 125 % display.
- **Cause**: The card's styles reached its children through the option database, which applies when a widget is made. Plain tk widgets do not follow ttk styles or the scale.
- **Rule**: After a dynamic rebuild under a card, apply the card's styling to the new widgets. Use ttk widgets with the theme's styles throughout.
- **Kit**: `tkkit.theme.init` puts the card styles in the option database, so a ttk widget made at any time under a `Card` gets them without being told (`CardTest.test_widgets_under_a_card_are_white_without_being_told`). The literal pixel numbers scan finds hand-sized widgets.
- **Test that would have caught it**: Every section is a card and no child of a card has the default background.

### P-DPI-5 Sections with no clear boundary
- **Symptom**: The user said the sections in some tabs had no clear card boundary. Two tabs had sections on the grey background with only a label; a third had boxes.
- **Cause**: Each tab built its own section frames.
- **Rule**: One shared card widget for every section of every tab and dialog: one surface colour, a one-pixel border, a title line with the section's buttons at its right, the same padding and gap everywhere. Nothing floats outside a card. A chart inside a card takes the card's surface colour as its background, so it does not look like a box in a box.
- **Kit**: `tkkit.widgets.Card`; `tkkit.theme.COLOR` and `SPACE`.
- **Test that would have caught it**: Every top-level section of every tab is an instance of the shared card.

### P-DPI-6 Chart text in a serif face
- **Symptom**: Chart text other than the title came out in a serif face in the real application. All tests passed; a person saw it in a capture.
- **Cause**: `tkfont.nametofont("TkDefaultFont", root=...)` raises `TypeError` on Python 3.8, which has no `root` argument. The except branch passed "TkDefaultFont" as a font family, and Tk falls back silently for a family it cannot resolve.
- **Rule**: Pick the family from `tkfont.families()`, or read the actual family of the default font. Never pass a named font's name as a family. Use pixel (negative) font sizes on a canvas.
- **Kit**: `tkkit.theme.FONT` (named fonts) and `ChartStyle`; `tkkit.plot.core.ui_family()` picks an installed family; the scan rule `font-family` and the chart rule `font family` find a named font passed as a family (`ProductRuleTest.test_named_fonts_as_families`, `Tokens.test_the_font_is_an_installed_family`).
- **Test that would have caught it**: Assert the actual family of the font of every canvas text item.

### P-DPI-7 Sizes written as bare pixel numbers
- **Symptom**: Charts tuned at 480x320 broke at a size factor of 2.0 and on a 125 % display: labels overlapped (P-CHT-13) and marks merged (P-CHT-17).
- **Cause**: Sizes were literals in draw paths, so they did not follow the scale.
- **Rule**: Every size that is not data geometry is a reference size times one factor: fonts, line widths, dashes, arrowheads, radii, offsets. Layout code reads the factor that was drawn, not the one that was asked for.
- **Kit**: `tkkit.theme.P(px)`, `SPACE`, `ROW_H`, `CONTROL_H`; `ChartStyle`; the literal pixel numbers scan.
- **Test that would have caught it**: A layout test at factor 2.0 for text overlap; the scan.

### P-DPI-8 On a large window the plot's text, dots and legend feel too small
- **Symptom**: The user, on a maximised window: the text, dots and legends of a plot feel too small.
- **Cause**: Chart sizes were fixed in pixels while the canvas grew.
- **Rule**: One factor: user x auto x display. The project's auto factor is clamp(sqrt(min(w/480, h/320)), 1, 1.8), on by default; the user factor runs from 80 % to 250 % and is remembered. Layout, label thinning, hit testing and image export all follow the factor. Acceptance: at 1,440x960 the title, tick labels, legend text and markers are at least 1.6 times their size at 480x320, and a size change never stalls the Tk thread over 50 ms.
- **Kit**: `ChartStyle` holds the sizes, and the kit decides the other way: they follow the display scale only, never the canvas (`Tokens.test_a_large_canvas_draws_the_same_sizes`). An automatic factor or a user factor: none.
- **Test that would have caught it**: Draw the same chart at 480x320 and 1,440x960; compare font and marker sizes.

### P-DPI-9 A font-size change leaves row heights and measured widths behind
- **Symptom**: No failure is recorded; the as-built rule.
- **Cause**: A table's row height fixed in pixels does not follow the font, and cached text widths belong to the old font.
- **Rule**: Tables recompute their row height from the font. A font-size change clears the text-measure cache and tells each table its font changed.
- **Kit**: `tkkit.theme.ROW_H`; `theme.init(root, scale)` drops the remembered text widths and `theme.row_h()` follows the font (`ThemeInitTest.test_init_at_125_scales_tk_the_fonts_and_the_lengths`). `VirtualTable.font_changed()` and `virtualtable.fonts_changed()` exist, but nothing calls them after a scale change and no test does: none yet for the table.
- **Test that would have caught it**: At each interface size assert row height is at least the font's line space and a column measured again fits its text.

### P-DPI-10 Text faults that show at one display scale or one size factor only
- **Symptom**: At display scale 1.25 a walk found two overlaps the walk at 1.0 had missed: a scroll hint over the first row label and a column name over the top tick label. Other faults showed only at the largest factor (P-CHT-21) or only at display scale 1.0 (P-CHT-22). The dense charts must hold at user factor 2.0: 600 points, a scatter of 30,000 points, a heat map of 72 by 40.
- **Cause**: Text widths and line widths do not scale in the same steps as positions, so a layout that clears at one scale touches at another.
- **Rule**: Every text-placement test runs at tk scaling 1.0 and 1.25. Run the chart rule check at the largest factor on the densest charts. Look at three exports each time drawing changes: small at reference, large at reference, large at factor 2.0.
- **Kit**: `check_chart` under `harness.make_root(dpi=96|120)`; `tkkit.gallery`.
- **Test that would have caught it**: The text-fault check on every chart class at both scalings and at factors 1.0, 1.5 and 2.5.

---

## 7. Charts on Canvas

Placement outside the plot: P-CHT-1 to 6. Ticks, grid and text: P-CHT-7 to 15. Marks, raster
and paint cost: P-CHT-16 to 24. Rendering and the legend: P-CHT-25 to 30.

### P-CHT-1 Legend, caption, names and notes lie over the data
- **Symptom**: The user: "some legends, or other things, cover the plot: move all of those outside". An audit of every chart found legends, a statistics caption, row and column names, "+N more", notes and the busy text inside the plot rectangle.
- **Cause**: Texts were placed "where there is room" inside the plot.
- **Rule**: Inside the plot: data marks, grid, axes, result lines, the selection, a value on its own mark. Outside: the legend and colour bar in the right margin or under the plot, statistics in a caption, names at the frame at their tick. Only the hover tip and a drag band may lie over the plot. The project put the legend right of the plot from a canvas width of 360 scaled px, else in rows under it.
- **Kit**: `tkkit.plot.Chart` (reserved bands; `set_legend(position="right"|"bottom"|"none")`, `set_titles(caption=...)`); `tkkit.plot.rules.check_chart` (legend inside plot).
- **Test that would have caught it**: Walk every chart from 320x260 to 1000x600 at 100, 150 and 250 % and at display scale 1.0 and 1.25; assert no legend, caption or note rectangle intersects the plot rectangle.

### P-CHT-2 A test that reads canvas items reports what is not there
- **Symptom**: The first audit counted a marker line and band ticks as "inside the plot" because their boxes touched the frame. Another test counted a colour bar's tick "-0.5" as a cell value (5 found, 4 expected) because it matched canvas texts by prefix.
- **Cause**: Tk's `bbox` of a line or a filled rectangle reaches a pixel or two past its edge, plus half a stroke. Other texts share the canvas.
- **Rule**: Give each item a kind on purpose and compare boxes with a tolerance (the project used 2 + 1.5 scaled px). Better: tests read a structured layout, not canvas items.
- **Kit**: `Chart.layout()` returns a `ChartLayout` with the rectangles; the spec: nothing reads canvas items by tag from outside.
- **Test that would have caught it**: The inside-the-plot check on a chart whose marker line runs to the frame.

### P-CHT-3 Moving the legend outside makes small charts say "Too small"
- **Symptom**: With legends and captions outside the plot, small charts would have said "Too small". Earlier, charts at 150 % on a 125 % display said "Too small" where a smaller drawing fitted.
- **Cause**: The outside bands take room from the plot, and nothing gave way.
- **Rule**: When the plot is under its minimum (40 scaled px in the project), lower the size factor in steps of 0.05 down to the display's factor. Then let outside items give way in a fixed order: legend entries, the legend, the caption, the chart's own labels. Say "Too small" only when all have given way. Name what gave way. Never move an item back inside the plot.
- **Kit**: `ChartLayout.left_out` (what did not fit, with the reason) and `too_small`; `ChartStyle` (minimum plot size); `check_chart` (plot under the minimum without "Too small").
- **Test that would have caught it**: Build a low canvas; assert the legend and labels gave way and `left_out` names them.

### P-CHT-4 A bar chart shows one bar of six
- **Symptom**: At 250 % bar charts of 320 to 480 px showed 1 bar of 6 and scrolled.
- **Cause**: The minimum plot size did not ask for a minimum number of bars.
- **Rule**: A bar chart counts as drawn only with min(n, 3) bars in view; otherwise it falls back to a smaller factor. As built: 320x260 at 250 % wanted 3.15, drew 1.60 and showed 3 bars. Value labels and a share column give way before the bars.
- **Kit**: `tkkit.plot.BarChart` is the home; a minimum of slots in view: none yet stated.
- **Test that would have caught it**: 72 fit cases asserting the bars in view and no text fault.

### P-CHT-5 The busy text covers the plot
- **Symptom**: The "Updating..." box covered the plot of a chart that had no title.
- **Cause**: The busy text was drawn over the data.
- **Rule**: Show busy as a thin line (3 px, amber) just above the plot's top edge, with the word in the title row where it fits; or put the word in the card's title line. The window puts no note, toast or busy text over a chart.
- **Kit**: `Card.busy(text)` writes the words in the card's title line (`where="head"`, the default), or shows a thin line at the card's top edge when there is no title line: nothing lies over the body (`CardTest.test_busy_on_a_card_without_a_title_never_lies_over_its_chart`, `ChartPanelTest.test_a_real_chart_is_never_under_the_busy_words`). `Chart.set_busy()` draws a line above the plot and a word in the title row. The kit follows the decision, not the specification's line. `Chart.show_message(text)` is for a chart with no data.
- **Test that would have caught it**: Set busy on an untitled chart; assert no busy item intersects the plot rectangle.

### P-CHT-6 An axis title far from its axis
- **Symptom**: The x title stood 248 px under its axis at 640x760 and 404 px at 300x700, on a square plot. Later the y title stood 5 px over its tick labels at 300x700.
- **Cause**: The title was anchored to the canvas edge, and every test used a plot that filled the canvas. The y title was placed from first-guess tick labels ("20") while the final plot drew wider ones ("20.0").
- **Rule**: Anchor a title to the plot rectangle it labels. Measure the tick labels a second time on the final rectangle before placing the title beside the widest one.
- **Kit**: `ChartLayout` (`plot`, `x_axis`, `y_axis`, `tick_labels`) gives the numbers; the rule `title far from plot` of `check_chart` reads them (`Rules.test_title_far_from_plot`, `Bands.test_axis_titles_stay_at_their_axis`).
- **Test that would have caught it**: The title-to-axis distance at five canvas sizes, tall and wide ones included.

### P-CHT-7 A mark drawn by index is shifted
- **Symptom**: A band's polygon began at 48 px instead of 159 px.
- **Cause**: The band took positions 0 to 3 under a line whose x ran 1 to 4. The gallery used only category positions, where index equals x.
- **Rule**: A mark tied to x takes the x of its series, never positions 0 to n-1.
- **Kit**: `LineChart.set_data()` places every mark at the x of its `Series`; held by `Ticks.test_marks_take_their_series_x` (`tests/kit/test_plot_layout.py`).
- **Test that would have caught it**: Series with x from 1, with uneven x, and with a missing x.

### P-CHT-8 A plot a few pixels lower loses most of its grid
- **Symptom**: After a layout change a plot dropped from 7 y ticks to 3. With 3 faint 1 px lines (colour 235,235,235) the chart read as having no grid, and it was reported as "the grid is gone".
- **Cause**: The tick count asked was the integer part of height / 42 scaled px. At 249 px the target 5.9 became 5 instead of 6, and one less can halve the ticks (step 2.5 became step 5).
- **Rule**: Take n or n + 1, whichever gives a tick count nearer the height's own target. After any layout change that makes plots smaller, compare tick and grid counts per chart with the tree before, on canvas and in the export, at display scale 1.0 and 1.25. The grid stays inside the plot.
- **Kit**: `tkkit/plot/ticks.py` (`nice_step()` never gives fewer than `min_count` ticks, and labels are thinned apart from them); the rules `too few ticks` and `grid not at ticks` of `check_chart`; held by `NumericTicks.test_a_plot_a_few_pixels_lower_keeps_its_grid` and `Ticks.test_a_small_parity_plot_keeps_its_grid`.
- **Test that would have caught it**: Per chart kind with a grid: one grid line per tick inside the plot, and a numeric y axis draws at least 0.6 of the lines its height asks for, at 480x360, 720x540 and 900x520.

### P-CHT-9 Text widths measured in a draw path
- **Symptom**: 95 font measures took 14 ms of a 26 ms chart build at 600 points. One measure costs about 0.14 ms.
- **Cause**: `font.measure` is a Tcl call each time.
- **Rule**: Keep one cached text-width function per chart. Allow no other measure call in the plot package.
- **Kit**: `Chart._tw()` is the chart's one cached text width; the scan rule `measure` finds `.measure(` outside the cache (`ProductRuleTest.test_measure_is_fine_inside_the_cache`, `Scheduling.test_text_is_measured_through_one_cache`).
- **Test that would have caught it**: Count Tcl font measures during one redraw; the source scan.

### P-CHT-10 Screen and export decide a fit with different text widths
- **Symptom**: A chart that fitted on screen at factor 2.15 with 1 px to spare said "Too small" in its exported image.
- **Cause**: The fit search measured with Tk's widths while the export drew with the image library's, which differ by a pixel or two.
- **Rule**: Take every width from the painter that will draw the text. An export runs its own fit search with its own widths.
- **Kit**: none yet (the kit has no chart export).
- **Test that would have caught it**: Export a chart at the size where the screen fit has 1 px of slack; assert the same shown state.

### P-CHT-11 A title cut in the middle
- **Symptom**: A title read "Pre...m)". The builder called it right, under a rule written for another kind of text; a reviewer caught it.
- **Cause**: One cut function was used for every kind of text.
- **Rule**: A chart title, axis title or colour bar title is whole, else cut after a whole word with "...", else left out. Never cut inside a word or a parenthesis. Legend entries and category names take an end cut that never ends inside a parenthesis. Judge every cut in a capture against the rule for its kind.
- **Kit**: `tkkit.widgets.ellipsize(text, font, width_px, where=...)` with `where="words"`; `Chart._cut()` cuts a title after a whole word and never inside a parenthesis (`Ticks.test_title_cuts`); `check_chart` (cut text without ellipsis).
- **Test that would have caught it**: A title-rule test on every chart class; a scan that allows a middle cut in one function only.

### P-CHT-12 Names cut at the end look the same
- **Symptom**: Two long column names with a shared prefix both read "<shared prefix>..." in a legend. Only the exported image showed it.
- **Cause**: An end cut removes the part that tells them apart.
- **Rule**: Cut names that differ at the end in the middle (a third of the kept characters from the start, two thirds from the end). Keep the full name on hover.
- **Kit**: `ellipsize(where="middle")`; `Tooltip`.
- **Test that would have caught it**: Two names with a shared 20-character prefix stay different after the cut.

### P-CHT-13 A text beside a mark is cut or lies over another text
- **Symptom**: A bar's value label "-1.24" read ".24". Colour bar ticks "-0.5" and "0.0" overlapped at 320x260.
- **Cause**: Labels placed in the plot were cut by the margin mask (P-CHT-23). No test compared a label's box with its area, and none covered every chart class.
- **Rule**: Draw a text beside a mark whole inside its area and over no other text, or not at all. Thin colour bar ticks when the gap is under a line height. A text rule gets a walk over every chart class, not only the chart the fault was seen in.
- **Kit**: `check_chart` (overlapping tick labels, text outside the canvas, cut text without ellipsis); `ChartLayout.tick_labels` (text + box).
- **Test that would have caught it**: The text-fault check on every chart class at 240 px wide, 320x260, 480x360 and 640x480.

### P-CHT-14 Slanted labels: the box is not the text
- **Symptom**: Overlap tests of 45-degree labels by `bbox` reported false overlaps. The export placed rotated labels at another place than the screen.
- **Cause**: In Tk 8.6 the `bbox` of rotated text is the box around the rotated text. Tk rotates text about its anchor point; the first export painter placed it by the rotated box.
- **Rule**: Test slanted labels by their spacing along the axis. Rotate about the anchor in every painter. When a painter feature is first used for real, compare its geometry with the canvas.
- **Kit**: the kit draws no slanted label: category names are thinned and cut (`tkkit.plot.ticks.category_labels`), held by `Ticks.test_tick_labels_are_never_turned`. For a project that adds slanted labels: none yet.
- **Test that would have caught it**: Compare the anchor positions of rotated labels between canvas and export.

### P-CHT-15 Label thinning tuned for 600 labels also thins 8
- **Symptom**: Thinning tuned for an axis of 600 positions also thinned the 8 labels of a small chart, the one the user reads.
- **Cause**: A rule tuned at one end of the scale runs at the other end too.
- **Rule**: Thin labels to a round stride (1, 2, 5, 10, 20, 25, 50) with the first and last always shown, more as the user zooms in; hover names any point. After tuning for scale, look at the small chart; after tuning the reference size, look at the largest factor.
- **Kit**: `tkkit/plot/ticks.py`; `check_chart` (overlapping tick labels).
- **Test that would have caught it**: No two tick-label boxes intersect at 600 categories, and all 8 labels are drawn on the small chart.

### P-CHT-16 Density shading changes colours that encode a value
- **Symptom**: Yellow value-coded points came out olive, which read as another value against the colour bar. Only the exported image showed it.
- **Cause**: Density shading darkens and blends colours.
- **Rule**: Never shade, blend or dim a colour that encodes a value. Shade only colours that name a group.
- **Kit**: the rule `value colours shaded` of `check_chart` (`ChartLayout.shaded`); `Raster.test_value_colours_are_never_shaded` compares a cell's pixel with the colour bar's colour.
- **Test that would have caught it**: Sample a pixel of a value-coded point in a dense raster and compare it with the colour bar's colour.

### P-CHT-17 Marks merge at a larger size factor
- **Symptom**: Rings grown by the factor chained into a solid band at user factor 2.0.
- **Cause**: A radius multiplied by the factor passed the spacing of its neighbours.
- **Rule**: Cap every mark that grows with the factor (points, rings, strokes) at half the on-screen gap to its neighbour.
- **Kit**: the rule `marks touch` of `check_chart` (`ChartLayout.mark_slot`, `mark_gap`) for bars and boxes (`Rules.test_grid_font_colours_and_gaps`); a line draws markers only where its points stand apart. A cap for scatter points: none yet (the kit has no user size factor).
- **Test that would have caught it**: At factor 2.0 neighbouring marks keep a gap.

### P-CHT-18 A heat map of 600 rows behind a scroll thumb
- **Symptom**: At a readable 18 px per row the chart showed 12 of 600 rows. Outlined "no value" cells about 10 px wide formed a heavy ladder pattern.
- **Cause**: Readable rows were kept at a size where reading each row is no longer the point.
- **Rule**: Above 120 rows draw an overview at about 3 px a row as a raster, thin the labels, and name the row on hover. Give "no value" cells a lighter outline below 16 px.
- **Kit**: `tkkit.plot.HeatmapChart` with the raster threshold of `ChartStyle`.
- **Test that would have caught it**: A 600 by 40 heat map draws every row in view.

### P-CHT-19 A sparse RGBA image on a canvas
- **Symptom**: A sparse RGBA `PhotoImage` of 5,000 points took 1.2 s to create. The opaque RGB one took 1.3 ms.
- **Cause**: Tk builds a clip region per transparent run.
- **Rule**: Paint the plot background and the grid into the array and hand Tk an opaque RGB image. Never show a sparse RGBA image.
- **Kit**: `tkkit.plot` raster path (`ChartStyle` raster threshold).
- **Test that would have caught it**: Time the creation of the raster for 5,000 points.

### P-CHT-20 One canvas item per point
- **Symptom**: 3,900 ovals took 360 ms to paint on screen. An outlined oval costs about 0.034 ms of paint in a mapped window, a rectangle about 0.013 ms. A line across thousands of ovals doubles their repaint. The budgets: 5,000 points drawn and redrawn on resize in under 100 ms; 200,000 points as a raster in under 150 ms; a hover tip in under 30 ms.
- **Cause**: Tk paints every item; cost grows with the item count and with outlines.
- **Rule**: The project drew ovals up to 1,000 visible points and outlines up to 300, then one opaque raster; a raster above 4,000 marks on other charts and above 1,500 heat map cells. Find the nearest point by a numpy scan of the drawn pixel positions (1 to 2 ms at 200,000 points), not by canvas item search.
- **Kit**: `ChartStyle` (raster threshold); `ScatterChart`. Above its point cap a scatter draws a seeded sample that keeps the extremes and says "showing N of M" itself; a job cuts the points with `sample_series(series, cap)` and hands them over with `set_data(series=..., total=...)` (`Sampling.test_a_chart_above_its_cap_draws_a_sample_and_says_so`, `Sampling.test_a_sample_made_in_a_job_is_named_by_the_chart`). A histogram of many values is binned in a job with `histogram_bins()` and shown with `set_counts()` (`HistogramCounts.test_600000_values_are_binned_inside_a_frame`).
- **Test that would have caught it**: A timing case per chart at 1,000, 5,000 and 200,000 points in a mapped window, paint included.

### P-CHT-21 Lines wider than one pixel
- **Symptom**: 50 lines of 600 points painted in 15 ms at 1 px and in 190 to 470 ms at 1.5 to 3.5 px. The timing at the reference size never showed it.
- **Cause**: Tk on Windows paints lines wider than 1 px with a slow pen, and widths grow with the size factor.
- **Rule**: Keep crowded context lines 1 screen pixel wide above 2,000 vertices. Time every drawing change at the largest size factor as well as at the reference.
- **Kit**: `LineChart` keeps crowded canvas lines 1 px wide and draws many vertices as one image (`Raster.test_without_pillow_tk_reads_the_image_itself` reads the widths); `BudgetsLargeDisplay` runs every drawing budget again at 2000 x 1100 and scale 1.25.
- **Test that would have caught it**: Every timing case again at 1600x1000 with the largest factor.

### P-CHT-22 Dashes and thin lines differ between canvas items, an image that stands for them, and the export
- **Symptom**: Dashed lines looked different on screen and in the export. An image drawn by the image library, standing in for canvas items, made dashed guide lines visibly heavier. Drawn with the system's own pen calls, a 1-pixel dashed pen painted its gaps: 94 pixels differed, and only display scale 1.0 showed it.
- **Cause**: Tk on Windows ignores a dash list: it uses a dot pen when the first dash is at most 4 times the pen width, else a dash pen, and rounds widths to int(w + 0.5). A 1 px dashed pen fills its gaps with the background unless the device context's background mode is transparent; wider pens are geometric and do not.
- **Rule**: Expect two dash styles on screen. An image that stands for canvas items is drawn with the same system calls Tk uses, and compared with the items pixel by pixel at display scale 1.0, 1.25 and 1.5. Always include 1.0.
- **Kit**: dashes: `Chart.polyline()` draws a dashed line as its own pieces (`raster.dash_segments()`), `raster.lines_photo()` draws the same pieces into an image, `Chart.line_width()` rounds a width the same way for both, and Tk's dash option is never used (`ResultLines.test_a_dashed_line_has_the_same_dashes_as_items_and_in_an_image`). A pixel by pixel comparison of an image with the items it stands for: none yet.
- **Test that would have caught it**: A same-pixels test of the items against the image; 0 differing pixels, about one rim pixel per outlined oval allowed.

### P-CHT-23 The canvas cannot clip
- **Symptom**: Marks outside the plot spill into the margins after a zoom.
- **Cause**: `tk.Canvas` has no clip region for items.
- **Rule**: Hide them with four background rectangles drawn after the plot's marks. Draw anything that must show in a margin after those rectangles.
- **Kit**: `tkkit.plot.Chart` core.
- **Test that would have caught it**: After a zoom, no data item's visible part lies outside the plot rectangle.

### P-CHT-24 A hover tip that jumps repaints a third of the chart
- **Symptom**: A hover over a chart of 680 ovals took 12 ms. The hit test took 0.03 ms and showing the tip 0.2 ms. Over 24 moves at 900x600: 11.5 to 17.8 ms before, 7.4 to 7.6 ms after.
- **Cause**: Tk repaints one rectangle per idle pass, the union of all damage. A tip that jumps far repaints every mark between the old and the new place.
- **Rule**: When the tip moves far, paint the old place first, then the new one. Profile a hover by phase (hit test, item changes, paint) and with one kind of item hidden at a time.
- **Kit**: `Chart._show_tip()` paints the old place first when the tip jumps far; `Budgets.test_hover_over_canvas_items` times 24 hover moves against 30 ms. A test that fails without the two steps: none yet.
- **Test that would have caught it**: Time 24 hover moves across the chart.

### P-CHT-25 A chart in a withdrawn window never draws
- **Symptom**: A chart in a withdrawn root stayed empty.
- **Cause**: A withdrawn root sends no `<Configure>`.
- **Rule**: Schedule one idle draw at construction. Draw at once on the first real `<Configure>` and debounce later ones (30 ms in the project).
- **Kit**: `tkkit.plot.Chart` core; `harness.make_root` gives a mapped root.
- **Test that would have caught it**: Build a chart in a withdrawn root, pump idle tasks, assert items exist.

### P-CHT-26 Every setter renders the chart again
- **Symptom**: Several setters in a row rendered the chart several times; a change of selection rendered everything again. Callers in the GUI also wrote the chart's private attributes to avoid it.
- **Cause**: Each setter rendered at once.
- **Rule**: Offer a batch that renders once at its end. A selection setter repaints only the overlay. Set title, labels and data through the public calls only.
- **Kit**: `Chart.set_data` / `set_titles` / `set_legend` only mark the chart: any number of them in one Tk pass cost one draw, and a change of text repaints the texts only (`Scheduling.test_many_requests_in_one_pass_are_one_draw`, `States.test_setting_a_title_keeps_the_marks`).
- **Test that would have caught it**: Wrap the render function and count: one render per batch, 0 renders over 24 selection moves.

### P-CHT-27 A search for the size factor that fits is slow on the first draw
- **Symptom**: A bisection over factors took 7 layouts and 8 to 22 ms. In a fresh process the search took 11.3 to 16.7 ms, and a bar chart that newly fell back went from 2.4 ms to 16.0 ms on its first draw. A warm draw is 0.13 to 0.22 ms. A first report called 1.7 to 4.3 ms "cold" when the fonts already existed.
- **Cause**: Each try makes new font sizes; creating a Tk font is the cost.
- **Rule**: Guess linearly from both ends (3 to 5 layouts). Count the tries in a test (at most 8 layouts, one render). Time the first draw in a fresh process and say which "cold" a number is.
- **Kit**: none yet.
- **Test that would have caught it**: Count layout calls during one redraw.

### P-CHT-28 The legend cannot name result lines
- **Symptom**: A fitted line (solid) and y = x (dashed) had no legend entry, so the reader could not tell them apart or read the fit.
- **Cause**: The chart's legend held marker series only.
- **Rule**: Name result lines outside the plot: in the reserved caption until the legend takes line entries. The project's caption reads "fit: slope 0.98, intercept +0.46 (solid)   y = x (dashed)".
- **Kit**: `Chart.set_titles(caption=...)`; `ChartPanel` (reserved caption).
- **Test that would have caught it**: The caption holds the slope and intercept equal to the chart's least-squares values.

### P-CHT-29 Legend names cut where there is room, and legends without end
- **Symptom**: Review, seen: legend names cut to "<name>_gri..." at 1280 px and also at the large size where room existed.
- **Cause**: The legend's width was fixed while the names came from the data.
- **Rule**: Shorter legend names with the whole name in a tooltip, or the legend wraps under a narrow plot. Cap a legend (12 entries in the project) with "+N more".
- **Kit**: `Chart.set_legend(position="right"|"bottom")`; `ellipsize` and `Tooltip`; `check_chart` (cut text without ellipsis).
- **Test that would have caught it**: At the large size no legend entry is cut while the legend band is narrower than the room.

### P-CHT-30 A chart export runs on the Tk thread
- **Symptom**: Listed as open in the records; no number.
- **Cause**: Cause not established.
- **Rule**: None was reached. Treat an export as a job and measure it.
- **Kit**: none yet.
- **Test that would have caught it**: The stall monitor during an export of the largest chart.

---

## 8. Tables with many rows

### P-TBL-1 One widget item per row
- **Symptom**: No failure is recorded; the table was virtual from the start. The budgets: a table of 1,000,000 rows repaints in under 16 ms per scroll step (the test allows a max of 32 ms); typing in a filter over 10,000 rows delays no keystroke over 50 ms and shows the result within 200 ms.
- **Cause**: A widget that holds one item per row does not scale, and sorting on the Tk thread stalls it.
- **Rule**: Draw only the rows on screen over a row source of any length. Sort and filter a large source in a job. Rebuild items incrementally on resize (P-LAT-4).
- **Kit**: `tkkit.widgets.VirtualTable` (whole visible rows only; a sort, a filter or a copy of more than `SYNC_CELLS` cells, 10,000, or the table's own `sync_cells`, runs as a job, counted in cells and not in rows: `CellLimitTest.test_19999_rows_of_34_columns_are_filtered_sorted_and_copied_as_jobs`, `CellLimitTest.test_what_is_done_in_the_call_at_the_limit_is_inside_a_frame`); `FilterTablePanel`.
- **Test that would have caught it**: Repaint time at 1,000,000 rows; keystroke lateness over 10,000 rows.

### P-TBL-2 600 columns, 600 check boxes, a list of 400 lines
- **Symptom**: No failure is recorded; the specification sets it: an editor grid and a mapping dialog must work with 600 columns, and a list of 400 lines "scrolls as 20 do".
- **Cause**: One widget per column, or one check box per item.
- **Rule**: Virtualise columns as well as rows. Replace a row of 600 check boxes by a searchable list with "select all" and range selection.
- **Kit**: `tkkit.widgets.SearchList`; column virtualisation in `VirtualTable`: none yet stated.
- **Test that would have caught it**: Open the dialog with 600 items; time to open, and the stall monitor while scrolling.

### P-TBL-3 Cut headers and cells beside empty room
- **Symptom**: A person saw a header cut to "Pai...", values to "+0.4..." and a mark to "in u..." while half of the table's width was empty. Review saw a status column cut to "S" at 2048 px beside an empty pane, and a name cell cut while a second cell that said the same thing had free room to its right.
- **Cause**: Columns had fixed widths with no minimum for their content, and the spare width went to one fill column.
- **Rule**: Columns take the width their header and typical content need, once. A status column has a minimum width; a path column may shrink (middle cut, tooltip) and takes the rest. Drop a column that repeats another.
- **Kit**: `VirtualTable.fit_columns()` (explicit); `LayoutProbe.column_widths`; `FixedLabel` and `Tooltip` for cut cells.
- **Test that would have caught it**: Every header fits its column at both window sizes.

### P-TBL-4 `select()` called from inside its own handler
- **Symptom**: Infinite recursion on the first test run. In another place two after-idle `select()` calls, meant to keep a row in view, ran the click handler again and re-selected each other: the CPU stayed busy and a test hung.
- **Cause**: The table's `select` fires its selection callback, which led back to the action.
- **Rule**: Set the state the handler compares before calling `select`; the handler returns when nothing changed. To keep a row in view scroll to it; never select again.
- **Kit**: `VirtualTable(variant="selectable")` is the home; a re-entry guard: none yet stated.
- **Test that would have caught it**: Select once through the action and once through a click; count handler calls.

### P-TBL-5 A picker that loads the data to count it
- **Symptom**: As built: a list of a column's values with their row counts (43,692 and 19,860 of 63,552 rows) shows in 0.126 s with no load. The first facts under a new condition are a job of about 3.1 s, which was not measured at the largest scale.
- **Cause**: Counting by loading the table would put a load behind every opening of the picker.
- **Rule**: Fill pickers from stored facts. Compute new facts in a job. Say when a number was not measured at full scale.
- **Kit**: `JobManager`; a facts cache: none yet (application code).
- **Test that would have caught it**: Open the picker with the table cache empty; assert no load call and a time under 200 ms.

---

## 9. Text that follows data

### P-TXT-1 A long path cut at its end
- **Symptom**: A long path in a list was cut at its end, so the part that matters was lost. Two files of the same name in different folders could not be told apart.
- **Cause**: The path was not shown, or shown with an end cut.
- **Rule**: Cut a path in the middle (the drive and the last folders stay). Put the whole text in the tooltip and in the details title.
- **Kit**: `tkkit.widgets.FixedLabel` (ellipsis in the middle or at the end, whole text in a tooltip); `ellipsize(where="middle")`; `Tooltip`.
- **Test that would have caught it**: The cell text fits the column and the tooltip equals the full path.

### P-TXT-2 A field narrower than the values it shows
- **Symptom**: Review: a context-bar combobox was 18 characters wide for names of 22. A field that shows a filter condition must hold a text of any length.
- **Cause**: Widths were chosen for the first sample's names.
- **Rule**: A fixed-width field sized for the longest name the design allows; the whole value and its counts go in the tooltip. The bar's geometry does not change with the value.
- **Kit**: `ContextBar` (labelled comboboxes and fields of fixed widths); `Tooltip`; `LayoutProbe.text_fits`.
- **Test that would have caught it**: Set a long condition; the bar's geometry is unchanged and the tooltip holds it whole.

### P-TXT-3 A label wider than its room, or shifted by a prefix
- **Symptom**: Review: a selection line shifted sideways when a prefix that depends on the data was put before it. A list of feature names showed 4 rows at the smallest window.
- **Cause**: One label held two texts, so the second moved with the first. A label without `wraplength` takes the width of its text.
- **Rule**: Two labels in two cells. A label that follows the data has a fixed room: cut a one-line text in the middle, or after a whole word with a "more" mark, with the whole text on hover.
- **Kit**: `FixedLabel(width_chars, lines)`; `Slot`; `LayoutProbe.text_fits(label)`.
- **Test that would have caught it**: No label without `wraplength` is wider than its room, measured with the font.

### P-TXT-4 A bare value shown outside its box
- **Symptom**: A category that is usually a number read as "500" alone in a status sentence and could be taken for something else. The loader had also kept `1`, `1.0` and `01` as three values, sorted as text.
- **Cause**: Values shown without their label; a text sort of numeric labels.
- **Rule**: Outside its own combobox write the label with the value ("Category 500"). List numeric labels by value. Show a blank as "(blank)". Build counts through one helper ("1 row", "1,250 rows").
- **Kit**: `tkkit.widgets.words`: `labelled()`, `numeric_order()`, `blank()`, `count()` (`tests/kit/test_widgets_words.py`).
- **Test that would have caught it**: The list order is numeric, and every status sentence that holds the value holds its label.

### P-TXT-5 A note about everything copied into every row
- **Symptom**: A warning about a whole set filled the Note cell of every row of a files table and would have changed the saved summary. A rule that rewrote notes per member turned 2 notes into 21 on a set of 20 files, while the small fixtures showed nothing.
- **Cause**: The per-row note matcher took a note that named every file.
- **Rule**: A note about the whole set stands once in the page's notes, never in each row. A row shows its first note with "(+N more in Notes)". A long detail list shows at most 3 lines, then "... and N more".
- **Kit**: `tkkit.widgets.words.OnceNotes` and `AppShell.note_once()` say a note about a whole set once; `words.join_more()` and `tkkit.blocks.panels.fold_lines()` end a long list in "+N more" (`OnceNotesTests.test_a_note_of_a_whole_set_is_said_once`, `Messages.test_note_once_says_a_thing_once`).
- **Test that would have caught it**: Assert the note list's length on a 20-file set against the code before.

---

## 10. Notices, toasts, status bar

### P-NTC-1 A floating toast lies over controls and plots
- **Symptom**: The first design was a small floating note. As built, the note sits in the status bar, left of the jobs area, one at a time, for 6 seconds (12 with an action), cut with a tooltip when long. It lies over no control and no plot.
- **Cause**: A floating note has no reserved room.
- **Rule**: Show toasts in a fixed slot of the status bar. A toast never takes focus. The status message fades to a neutral colour after 6 seconds; a size message such as "Plots 130 %" reverts after 2 seconds.
- **Kit**: `Toast` shown in the `StatusBar`'s note slot.
- **Test that would have caught it**: Show a long toast; its rectangle is inside the status bar and focus did not move.

### P-NTC-2 One failure holds the status bar for the whole session
- **Symptom**: "Summary failed: <file> has no usable row ..." stayed in red in the status bar for the whole session, while the file's own status cell said "ok".
- **Cause**: The failure was written to the shared message and not to the row it belongs to.
- **Rule**: A failure belongs in its item's row and details. The status bar is free again after the next message. Finished and failed jobs stay listed for a while (30 seconds in the project), a failed one with its traceback in a box that can be copied.
- **Kit**: `StatusBar` (message slot: the next `set_message()` replaces it); a failed job has its own row in `JobPopover` with a Details button, `show_details()` gives the traceback in a box that can be copied, and `JobManager.jobs()` lists ended jobs for 30 seconds (`JobPopoverTest.test_rows_say_the_state_and_offer_the_right_button`). A failure of an item in a table of the application is application code.
- **Test that would have caught it**: After a failed item and one more message, the status bar shows the new message and the row shows the failure.

### P-NTC-3 A notice that spills over other cards, says its message twice, or leaves stale words behind it
- **Symptom**: At 1280 px the note of a filter that keeps no row covered the left 82 px of the neighbouring card and the start of its empty text, and a second empty card. Review: the note showed its message twice, because the chart under it drew the same message. In the same state the tables were cleared and the state said "no rows", yet the capture showed the earlier chart title and chart words half covered by the note.
- **Cause**: The note was placed over a host wider than one card. The code that showed it did not clear the titles and captions around it.
- **Rule**: Every tab names the one card that hosts such a note. The note stays inside that card and carries its own action buttons. The code that shows it clears every pane behind and around it; the chart does not repeat the message.
- **Kit**: `Card.notice(...)`; `EmptyState`; `LayoutProbe.overflow` catches the spill.
- **Test that would have caught it**: The note's rectangle is inside one card; read each pane around it in the capture of every empty state.

### P-NTC-4 A warning that fires on normal data
- **Symptom**: A range warning fired on 46 % of a normal table.
- **Cause**: The threshold was never measured on ordinary data.
- **Rule**: Measure how often a warning fires on normal data before shipping it. One that fires often is a plain note.
- **Kit**: none yet (`tools/synth` presets give the normal data to measure on).
- **Test that would have caught it**: Run the warning's condition over the standard fixtures and assert its rate.

### P-NTC-5 A test reads a toast that has already gone
- **Symptom**: A test depended on a 12-second toast outliving its settle wait. On a loaded machine the wait outlived the toast.
- **Cause**: Toast lifetimes are real time; a test's waits stretch with load.
- **Rule**: A test that reads a toast sets the toast lifetimes long (10 minutes in the project) and restores them in cleanup.
- **Kit**: `tkkit.widgets.toast.set_lifetimes(inline_ms, action_ms)` returns the values before, for the cleanup (`ToastTest.test_set_lifetimes_is_read_when_a_note_is_shown_and_can_be_restored`).
- **Test that would have caught it**: The test itself, run under load.

---

## 11. Dialogs and focus

### P-DLG-1 `update_idletasks()` between making a dialog and placing it
- **Symptom**: The window watcher saw a dialog visible at screen position (77, 77) during a walk. With the size computed first, the next walk had 0 violations.
- **Cause**: Any `update` after `tk.Toplevel(...)` and before the call that places and hides it maps the Toplevel as Tk made it: visible.
- **Rule**: Compute a dialog's size from the root's width and height before the Toplevel exists. Then make it and place it at once.
- **Kit**: `tkkit.blocks.dialogs`: `dialog_geometry()` gives the whole geometry before the window exists and `Dialogs.open()` places the window before it is shown (`OrderTest.test_withdrawn_then_transient_then_placed_then_shown`); `tkkit.testing.watch` catches it.
- **Test that would have caught it**: Open each dialog under the window watcher.

### P-DLG-2 `transient` and other window-manager calls give a window a new frame
- **Symptom**: Full-size probe windows flashed a child window at screen position 0,0. A Toplevel made transient before its master was mapped got a new, visible frame at the first `update()`.
- **Cause**: Tk 8.6.12 on Windows gives a mapped window a new frame window on `transient`, `resizable`, `overrideredirect(False)`, `attributes(...)` and a menu bar set after mapping. The new frame has none of the hiding that was applied to the old one.
- **Rule**: Background Toplevels go through a guard that records the master instead of calling `wm transient` and applies the hiding again to any new frame before it is shown. Probe such calls only on a 4x4 window under the watcher.
- **Kit**: `harness.make_root` hides roots; `tkkit.runtime.background.make_background()` routes the frame-replacing calls through a withdrawn state and `follow()` does the same for every Toplevel (`BackgroundRootTests.test_a_toplevel_that_follows_is_a_background_window`, `MakeRootTest.test_frame_changing_calls_keep_the_window_in_the_background`); `tkkit.testing.watch` catches it.
- **Test that would have caught it**: After building the whole application and opening every dialog, every top-level window of the process is hidden.

### P-DLG-3 System dialogs under test
- **Symptom**: No failure is recorded; the as-built rule.
- **Cause**: A native file, directory or confirm dialog blocks a test and shows on the user's screen.
- **Rule**: In test mode these dialogs return a given answer and open nothing. One dialog service per application.
- **Kit**: `tkkit.blocks.dialogs.Dialogs`, one service per application (`shell.dialogs`): in test mode every `ask_...` returns the answer queued with `answer_next()` and opens nothing (`AsksTest.test_every_ask_returns_its_answer_and_opens_nothing`).
- **Test that would have caught it**: Any dialog test, run under the watcher.

### P-DLG-4 A dialog field that never took its value
- **Symptom**: A test gave a dialog's file field a name without its extension. The field stayed empty with no error, the import matched nothing (6 rows, 0 matched), and that read like a product failure.
- **Cause**: The field accepts only a listed value and drops anything else silently.
- **Rule**: After setting a dialog field in a window test, read the dialog's state back and assert the value before pressing the confirm button.
- **Kit**: `test_state()` on widgets and blocks gives the read-back; a dialog driver that asserts it: none yet.
- **Test that would have caught it**: That assert, in every dialog helper.

### P-DLG-5 A dialog that cannot be completed does not say why
- **Symptom**: A person saw a combobox with no label floating beside a list in a details pane. The specification asks: the confirm button stays disabled until the form is valid, with the missing fields named and a live count line, in red when wrong; a delete asks once and names the items; closing with unsaved edits asks.
- **Cause**: Controls added without a label or a message slot.
- **Rule**: Every control has a label and a fixed place for its message. A disabled confirm button always has a visible reason.
- **Kit**: `tkkit.widgets.FormRow` (label + control + fixed message slot).
- **Test that would have caught it**: Open the dialog with a bad input; the button is disabled and the reason line is not empty.

---

## 12. Windows, focus and the foreground during tests

### P-WIN-1 Test windows appear on the user's screen
- **Symptom**: Test windows mapped at +40+40 and the application under test appeared on screen while the user worked. The user: the tests "keep jumping to the foreground and disturb my work". Earlier, two `deiconify()` calls and resizes with a position had done the same.
- **Cause**: Tests made ordinary Tk roots. A mapped Tk root is a visible window and Windows may activate it.
- **Rule**: Every test, bench, probe and child process makes its roots through one helper: mapped and painting, hidden from the desktop, unable to activate, with no taskbar button. Never call `deiconify`, `lift`, `focus_force`, `-topmost`, `grab_set`, a screen grab, or `geometry` with a position; a size-only geometry is fine. Never call `mainloop()` in a test; pump `update()` in a bounded loop.
- **Kit**: `tkkit.testing.harness` (`make_root`, `pump`, `wait_for`, `close`, `HeadlessCase`); `tkkit.testing.watch` beside every run of `checks/check.py`; the `deiconify` / `lift` / `focus_force` in tests scan.
- **Test that would have caught it**: A watcher that polls the visible and foreground windows of the test's process tree every 40 ms; the run ends with 0 violations (7,602 polls in one check).

### P-WIN-2 A window outside the screen paints nothing
- **Symptom**: The first remedy put test windows outside the screen (at -32000). That stopped the disturbance, and every capture came out black: 0.000 of the drawn pixels. Nobody could look at the application any more, and layout faults went unseen. A window inside the screen that is cloaked gave 0.998 of the drawn pixels.
- **Cause**: Windows paints only the part of a window that lies on a screen.
- **Rule**: Cloak the window (`DwmSetWindowAttribute` with the cloak attribute, plus the no-activate and tool-window styles) and map it inside the screen. Go off screen only when cloaking fails; the capture function then refuses.
- **Kit**: `harness.make_root`; `tkkit.testing.capture.capture` (a PNG of a window that is not visible).
- **Test that would have caught it**: Capture a known widget; assert the image has more than one colour.

### P-WIN-3 Window styles set in the wrong order do not take
- **Symptom**: At first the no-activate styles did not take.
- **Cause**: The styles were set on a window that was already shown.
- **Rule**: Withdraw, `update_idletasks`, set the styles and the cloak on the withdrawn frame, then deiconify.
- **Kit**: `harness.make_root`.
- **Test that would have caught it**: Read the extended styles and the cloaked state back.

### P-WIN-4 A process's first window takes the foreground
- **Symptom**: On one day the user's windows lost focus 4 and then 9 times to probes; one probe that made its own Tk root from a shell script took the foreground 9 times. Of 52 logged launches after the fix, one took the foreground: a copy of an older tree that did not have the fix. With the foreground locked while the window is made, 18 later launches took it 0 times.
- **Cause**: Tk activates the first frame window a process makes. That reaches the real foreground when Windows has just granted the new process the right.
- **Rule**: Lock the foreground (`LockSetForegroundWindow`) while the frame is made, unlock in `finally`, and give a taken foreground back. An older copy of the tree gets the current helper before its first launch. Count launches, lock lines and takes from stderr: a watcher that polls every 40 ms misses a take of a few ms.
- **Kit**: `harness.make_root` (never takes the foreground); `tkkit.testing.watch` (misses very short takes).
- **Test that would have caught it**: Read the foreground window around the first map of a fresh process.

### P-WIN-5 A remedy built on a premise nobody probed
- **Symptom**: `wm attributes -disabled 1` looked like a fix for the first-window activation. A probe showed the disabled wrapper still became the active window.
- **Cause**: The assumption was not measured.
- **Rule**: Before building a window or foreground remedy, write the smallest probe of its premise and read the state back.
- **Kit**: `tkkit.testing.harness.premise()` makes one background root and reads its state back from the system; `prove_watcher` of `checks/check.py` proves the watcher before its count is believed (`ProbeTest.test_the_premise_is_read_back_from_the_system`).
- **Test that would have caught it**: The probe.

### P-WIN-6 The scan runs only in the full check
- **Symptom**: A deliberate `tk.Toplevel` in a test was flagged at the end of a long run instead of when it was written.
- **Cause**: The scan ran late.
- **Rule**: Run the source scan on a new test file at once. Mark a deliberate exception on its line, with a reason.
- **Kit**: `tkkit.testing.scans` (functions that return findings; the allow comment `# tkkit: allow <rule> - <reason>`); `checks/check.py --only scans`.
- **Test that would have caught it**: The scan.

### P-WIN-7 A test reads the system clipboard
- **Symptom**: A test read the clipboard and got another program's text.
- **Cause**: The clipboard is shared with everything on the machine.
- **Rule**: Copy actions go through a method a test can replace; the test swaps it for a list's `append`.
- **Kit**: `VirtualTable.to_clipboard` and `tkkit.widgets.jobindicator.to_clipboard()` are the hooks a test replaces (`VariantTest.test_selectable_selects_copies_and_activates`); the scan rule `test-clipboard` finds a test that reads the clipboard.
- **Test that would have caught it**: Assert on the captured text; scan tests for clipboard calls.

### P-WIN-8 Stopping processes by a command-line pattern
- **Symptom**: A filter meant for the builder's own stress processes also matched the command line of every pool worker on the machine and may have stopped other people's work.
- **Cause**: A kill by pattern.
- **Rule**: Keep the PID of each process you start and stop only that PID's tree.
- **Kit**: the scan rule `kill-pattern` (`EveryFileRuleTest.test_kills_by_name_in_every_form`); `tkkit.testing.runner.kill_tree()` ends a process tree by its pid.
- **Test that would have caught it**: A scan for pattern kills in tests and scripts.

### P-WIN-9 The watcher blames a program that is not yours
- **Symptom**: A violation named an unrelated program of the user.
- **Cause**: The watcher adopted a process whose dead parent's PID a suite worker had reused.
- **Rule**: For a violation, read the flagged process's start time and parent before suspecting your own windows. The watcher should check creation time as well as the parent PID.
- **Kit**: `tkkit.testing.watch`: `created()` and `alive(pid, made)` tell a process from a later one with its id, and the watcher takes into its tree only what was made after the root and not before its own parent, and drops an id that now names another program, so that program's children are never taken in. This matters twice: the watcher ends by pid what its tree still holds after a run, so a stranger in the tree would be ended (`ProcessTest.test_a_process_older_than_the_root_is_not_taken_into_the_tree`, `test_an_id_given_to_another_program_brings_none_of_its_children`, `test_a_child_older_than_its_parent_in_the_tree_is_not_ours`, `test_the_roots_id_given_away_adopts_nothing`).
- **Test that would have caught it**: A process tree with a reused parent PID is not adopted.

### P-WIN-10 A test asserts a window position
- **Symptom**: A test asserted the off-screen position and went red when the background mode became a cloak inside the screen, although the window stayed invisible. A resize helper also moved roots off the screen, where a capture is refused.
- **Cause**: The test pinned an implementation detail.
- **Rule**: Assert the state ("is in the background", and which mode), reported by the process itself. Never assert coordinates. Resize by size only.
- **Kit**: `tkkit.runtime.background.is_background(win)` and `mode_of(win)`; `harness.window_state(win)`; `HeadlessCase.assert_unseen()`; `harness.resize()` changes the size only (`BackgroundRootTests.test_a_test_root_is_a_background_window`).
- **Test that would have caught it**: The child prints its background state when mapped and when closing; the parent reads it.

### P-WIN-11 Child processes of a test open a console or an active window
- **Symptom**: A child process started by a test opened a console window or an active window.
- **Cause**: Default process creation flags, and a child that does not know it is under test.
- **Rule**: Start every child with a background environment variable, show-no-activate and no-console flags. The application honours the variable. The watcher follows child PIDs too.
- **Kit**: `checks/check.py` (runs the suites in a child process with the watcher beside it); `tkkit.testing.watch` (windows of the test processes).
- **Test that would have caught it**: The watcher beside a test that starts the application in a child.

### P-WIN-12 The interactive gallery opens on the user's screen
- **Symptom**: Running the chart gallery without its export option opened a window.
- **Cause**: The default mode was interactive.
- **Rule**: In unattended work run a gallery only in a mode that shows nothing.
- **Kit**: `python -m tkkit.gallery --background` (or `TKKIT_BACKGROUND=1`) makes the window a background window through `make_app_root`; no test runs that entry point. `python -m tkkit.plot.gallery` has no such mode: none yet.
- **Test that would have caught it**: The watcher beside the gallery run.

### P-WIN-13 A watcher that sees nothing may be blind
- **Symptom**: No failure is recorded; the guard was asked for in the decision. In P-JOB-1 the watcher honestly reported 0 violations while four extra applications ran hidden.
- **Cause**: "0 violations" does not prove the watcher works, nor that nothing extra ran.
- **Rule**: Prove the watcher on three cases: a visible 3 by 3 pixel window in a screen corner is reported; a window far off the screen and a cloaked window on the screen are not. A test that runs last asserts that no window of the test process is on the screen.
- **Kit**: `tkkit.testing.watch` with its own tests in `tests/kit/test_testing_*.py`.
- **Test that would have caught it**: Those three cases.

---

## 13. Captures and walk-throughs

A walk drives the real application through a script of steps on sample data and saves a
capture and the state at each step. Most layout faults in this catalogue were found by a
person reading walk captures, not by tests.

### P-CAP-1 The capture is cut by the height of the menu bar
- **Symptom**: In every capture the status bar was cut off at the bottom, by the height of the menu.
- **Cause**: The capture asked for the frame window but sized its bitmap from the content area (`winfo_width`, `winfo_height`).
- **Rule**: Size the bitmap from the frame window. Crop a widget by its box in the window. The capture function raises when the window cannot give pixels.
- **Kit**: `tkkit.testing.capture.capture(widget_or_root, path)`.
- **Test that would have caught it**: The capture's height equals the frame's height, and its bottom rows hold the status bar's colours.

### P-CAP-2 Three captures of different pages are byte-identical
- **Symptom**: Three captures handed back as three different pages at the large size were byte-identical: all three showed one page. One new page was therefore never proved at that size.
- **Cause**: The walk did not assert which page was shown before it captured.
- **Rule**: The walk asserts each view before its capture, then idles and repaints, then captures. Hash every capture and compare the hashes of everything handed back.
- **Kit**: `tkkit.testing.capture.sha256(path)` and `same_images(paths)`; captures with hashes in the walk's report.
- **Test that would have caught it**: The report fails when two captures of different steps have the same hash.

### P-CAP-3 A walk step runs on the wrong input
- **Symptom**: The application offered "All (8 groups)" where the script chose "All", so a step ran on 8 groups instead of 2. The sample had become two folders, the script selected one, and a run got 25 images of 50. The numbers then missed the expected ones with no error.
- **Cause**: The walk did not assert its preconditions.
- **Rule**: Before each capture assert what the step needs (the label offered, the count selected, n). A step whose precondition fails is written as failed, with no capture.
- **Kit**: `tools/walk/walk.py` takes a capture only after the step's preconditions held: the tab asked is the one shown, a probe widget is on the window, every value of `expect` was read back (`PreconditionTest.test_a_view_that_did_not_switch_is_an_error_and_takes_no_picture`).
- **Test that would have caught it**: The asserts in the walk script.

### P-CAP-4 Expected numbers written after the walk
- **Symptom**: Numbers written before the first capture found three real faults that every test had passed: a list showing 3 of 12 columns on a multi-file set, a group that needed a setting of its own, and a position found one row off. Written after the walk, each would have read as "as expected".
- **Cause**: A capture is read against what one expects to see.
- **Rule**: Write the numbers each step should show before the first capture. Read each capture against them.
- **Kit**: a step's `expect` in `tools/walk/steps.py`, read back by `check_expected()` of `tools/walk/walk.py` before the capture and shown in the report as expected against got (`PreconditionTest.test_expected_values_are_read_back_before_the_capture`).
- **Test that would have caught it**: The walk's expected-values file, compared by the report.

### P-CAP-5 The evidence folder is cleared before a new run
- **Symptom**: Clearing the captures folder before a new run deleted the captures from which eight layout fixes had been made.
- **Cause**: New files overwrote old ones.
- **Rule**: Name every capture by walk, step, window size and dpi. Write new ones beside the old. Never clear the folder.
- **Kit**: `tools/walk/walk.py` writes each run into a capture folder of its own (`new_run_id()`), with the size, dpi, step number, tab and state in each file name, and removes no earlier folder (`CaptureTest.test_a_later_run_never_writes_over_the_pictures_of_an_earlier_one`).
- **Test that would have caught it**: None; a naming rule.

### P-CAP-6 The tests pass while the window is wrong
- **Symptom**: 11 new tests passed while the walk showed a "Too small" chart and a table with no rows. Another tab's tests passed while the walk found five faults: a digit under an image, a stale selection frame, a list of one row, a size not restored, a cut title. At the smallest window a walk showed cut titles, a cut hint and a cut note that all tests had passed.
- **Cause**: Tests assert state on one fixture, not what the window looks like.
- **Rule**: A new tab or page is done only after its captures at both sizes have all been read. Each fault the walk finds becomes a test or a state key.
- **Kit**: `tools/walk/walk.py` and `tkkit.testing.report` (per tab and state: capture, layout table, chart rule violations).
- **Test that would have caught it**: The walk; then the layout probe and `check_chart` for each kind of fault found.

### P-CAP-7 A finding from a capture with no window size and dpi
- **Symptom**: An audit's "page small at the large size" did not reproduce: the chart was 1296x661 px with its title whole and nothing left out. The capture's window size and dpi had not been recorded, so the two readings could not be compared.
- **Cause**: Cause not established.
- **Rule**: Every finding from a capture carries its window size (content or frame) and its dpi.
- **Kit**: `tools/walk/walk.py` (given window sizes and dpi; a layout snapshot per step).
- **Test that would have caught it**: A state file beside each capture with the root's size and the scale.

### P-CAP-8 The gallery is not the application
- **Symptom**: A serif fallback font and a colour bar with the single tick "1" were visible only in the application. The gallery's images looked right. The first gallery itself showed one-tick axes, a hidden band and overlapping labels while every test passed.
- **Cause**: The gallery uses demo data and, in the project, another painter with its own font. The application uses the screen painter, its own fonts and real-shaped data. Tests checked tick lists and item counts, not pictures.
- **Rule**: After any drawing change look at every gallery chart, and at the charts inside the real application on real-shaped data, at the smallest window and the user's display. Check the font, the colour bars, the labels at the frame, the legends and captions.
- **Kit**: `tkkit.gallery`; `tools/walk/walk.py` on the application with a `tools/synth` preset.
- **Test that would have caught it**: A walk that saves each step at both sizes; P-DPI-6 for the font.

### P-CAP-9 A scaled-down look hides faint marks
- **Symptom**: Three 1 px grid lines of colour (235,235,235) did not show in a scaled-down capture and were reported as "gone" (P-CHT-8).
- **Cause**: Downscaling blends a faint 1 px line into the background.
- **Rule**: Before taking "gone" from a picture of a faint 1 px mark, read the pixels or count the items of that kind.
- **Kit**: `ChartLayout.grid` holds the number of grid lines per axis and the rule `grid not at ticks` of `check_chart` reads it; `Ticks.test_a_small_parity_plot_keeps_its_grid` counts the canvas items.
- **Test that would have caught it**: Count the grid items per chart.

### P-CAP-10 Pictures that nobody opened
- **Symptom**: Faults stayed in exported images that nobody had read.
- **Cause**: Exporting was taken for looking.
- **Rule**: A picture you did not open counts as not looked at. A contact sheet is fine if each chart in it is read. A hand-back names every picture and what it showed, not that it exists.
- **Kit**: `tkkit.testing.report` puts the captures in one page a person can read; nothing can check that they were read.
- **Test that would have caught it**: None.

### P-CAP-11 A walk reads the results before acting on the warnings
- **Symptom**: A walk read a model error of 1.71 against the truth, then 0.69, until one file's status row that said "to check" was acted on.
- **Cause**: The script went straight to the result page; a user would have read the status first.
- **Rule**: In a walk, read every status row that asks for a check and act on it as the user would, before reading the numbers.
- **Kit**: none yet.
- **Test that would have caught it**: A walk step that asserts no status row says "to check" before results are read.

---

## 14. Timing tests

Quiet and loaded machine: P-TIM-1 to 5. Outliers and flaky budgets: P-TIM-6 to 10. How to
measure: P-TIM-11 to 14. What a verdict means: P-TIM-15 to 17. Probes and reports: P-TIM-18 to 25.

### P-TIM-1 Timing tests fail for machine load alone
- **Symptom**: Other test suites drove the machine to 100 % CPU and timing tests failed for that reason alone. Timings varied 3 to 5 times with load. The idle Tk baseline looked quiet while other programs held 45 to 70 % CPU on spare cores. A 32 ms repaint budget was skipped at 47 % CPU instead of failing.
- **Cause**: A timing on a shared machine measures the machine as well as the code. An idle Tk baseline does not see load on other cores.
- **Rule**: Take a baseline before and after the timed part: machine CPU and the lateness of the idle Tk loop. On a loaded machine the verdict is "not shown", with the measured load. It is neither a pass nor a failure. Claim a budget only from a quiet run.
- **Kit**: `tkkit.testing.timing` (`quiet_baseline`, `is_loaded`, `check_budget`); a third baseline, the load of other programs during the measurement, from `LoadSampler` (`LoadDuringTest.test_a_burst_between_two_quiet_baselines_is_load`).
- **Test that would have caught it**: The timing helper's own test with fake baselines: met, missed, not shown.

### P-TIM-2 A quiet machine is read as loaded
- **Symptom**: The first baseline without a window called every quiet sample loaded, so every budget would have been "not shown".
- **Cause**: The default Windows timer tick is 15.6 ms. A 1 ms sleep comes back about 15 ms late even at 2 % CPU, and the bar was one tick.
- **Rule**: Call a machine loaded above min(30, 8 + 200 / logical CPUs) % CPU (20.5 % on 16 CPUs), or above 32 ms of sleep lateness p95 (two ticks), or when the idle Tk p95 is over 15 ms.
- **Kit**: `tkkit.testing.timing.is_loaded`.
- **Test that would have caught it**: Run the baseline on an idle machine; it must say quiet.

### P-TIM-3 A loaded machine is read as quiet
- **Symptom**: A chart budget failed "on a quiet machine" at 0.21 s and 0.22 s against 0.20 s, at baseline CPU 22 and 25 %, while another suite ran beside it. Six repeats took 25 to 82 ms and the next check passed.
- **Cause**: One single-thread suite is only about 6 % of 16 CPUs. A baseline of 0.5 s can read quiet between another process's bursts.
- **Rule**: When a case fails in a path the change does not reach, repeat it alone several times with the baseline beside it, then run the whole check. Report it as a spike with the numbers and what else ran. Change no budget and no code for it. A machine-wide CPU figure is not proof of quiet on a many-core machine: look at per-process CPU first.
- **Kit**: `tkkit.testing.timing` gives the baseline, and its quiet line follows the number of CPUs, so one busy core reads as load (`LoadTest.test_the_quiet_line_follows_the_number_of_cpus`); `RunLock` names another check on the project. `timing.LoadSampler` reads what other programs take of the CPU while the measurement runs (the machine's use less the test's own process tree, `watch.TreeCpu`), judged by its worst half second, so a burst between two quiet baselines is seen (`LoadDuringTest.test_a_burst_between_two_quiet_baselines_is_load`, `LoadDuringTest.test_the_measurement_s_own_work_is_not_load`). Which program it was: none yet.
- **Test that would have caught it**: None; the report must carry the repeats.

### P-TIM-4 Two places hold the "loaded" threshold
- **Symptom**: One test helper kept its own fixed threshold of 30 % CPU a day after the shared module had made it depend on the CPU count (20.5 % on 16). A written guide quoted the stale number too.
- **Cause**: The constant was copied instead of read.
- **Rule**: One place holds the rule. Every timing test reads it from there. Only the Tk-loop baseline lives with the window code, since only a window can take it.
- **Kit**: `tkkit.testing.timing` (the one place).
- **Test that would have caught it**: A test that the threshold a GUI test uses is the shared module's.

### P-TIM-5 A number at its limit has no margin
- **Symptom**: A tab-switch paint sat at its 50 ms limit, passed in the builder's last check and missed at integration on a quiet machine. A search took 1.95 s against a 2 s budget under load and 0.57 s after a real fix.
- **Cause**: No margin; timings vary 2 to 3 times on a shared machine.
- **Rule**: Keep the measured time at or under half the budget. Say in the report whether the machine was quiet.
- **Kit**: `tkkit.testing.timing.budget_log` shows each number against its budget; nothing enforces the margin: none yet.
- **Test that would have caught it**: The budget log read for margins under 2 times.

### P-TIM-6 A budget missed by a few ms on a quiet machine holds everything up
- **Symptom**: The stall budget with real jobs was missed in 4 of 13 quiet runs, by p99 up to 56 ms against 50. One run had a single tick of 226 ms that three probe runs did not reproduce; another a max of 134.7 ms with p99 33.85 ms; one a stall of 1730 ms that did not come back in 6 quiet runs (worst 88 ms). The first rule ("a quiet miss counts; start the five green runs in a row again from zero") held a merge.
- **Cause**: Cause not established for the single ticks. Tk lateness varies from run to run more than a package timing does.
- **Rule**: Budgets stay the targets and are printed with every check. A reading over budget on a quiet machine is "noted" and fails nothing while it is inside the median + 5 standard deviations of that measurement's own quiet readings (at least 5 readings, kept per machine under a stable key). Beyond that it is an "outlier" and fails. Quiet readings that meet the budget are recorded too. Work on outliers only; features come first.
- **Kit**: `tkkit.testing.timing.judge_reading` with the history file named by `TKKIT_BUDGET_HISTORY`; verdicts met / noted / outlier / not shown.
- **Test that would have caught it**: A test of noted, outlier and not shown on a temporary history file.

### P-TIM-7 A budget judged by a vote of five runs
- **Symptom**: A stall test met its budget in 4 of 5 runs alone, but more quiet readings missed three more times. The met runs themselves had moved: p99 26.8 to 37.8 ms and max 48 to 74 ms, against 21.9 to 26.8 and 41.7 to 67.9 before the change.
- **Cause**: A vote hides a distribution that moved.
- **Rule**: Take five or more quiet readings, alone and inside the whole check. List every p99 and max with its baseline, beside the range from before the change.
- **Kit**: `budget_log` and the history of `judge_reading`; timing verdicts in `tkkit.testing.report`.
- **Test that would have caught it**: Five runs alone plus one in the whole check, each listed.

### P-TIM-8 A timing test leaves no number behind
- **Symptom**: A proof of three green checks in a row needed each run's p99 and max, and the check's log held none for a passing test. A failing stall test printed no p99 and no max, and the per-change lines a test wrote to stderr were not in the check's summary.
- **Cause**: Verdicts were printed only on failure, and the check kept only the last 25 lines.
- **Rule**: Append every verdict, met ones too, to a budget log named by an environment variable. The check sets it and prints each as a BUDGET line. A failing test prints what it measured.
- **Kit**: `tkkit.testing.timing.budget_log` (`TKKIT_BUDGET_LOG`); `checks/check.py` prints the BUDGET lines and every FAIL and ERROR block whole. The whole check and each part check count them in a `timing:` line, the budgets of the kit's own tests included: their helpers write to the same log (`KitBudgetLinesTest`, `PartsTest.test_a_part_counts_the_budgets_its_kit_tests_hold`).
- **Test that would have caught it**: The log has one line per timing test after a green run.

### P-TIM-9 A timing test passes alone and fails late in the suite
- **Symptom**: A stall test passed alone (max 68 ms) and failed in 2 of 4 full runs: max 130 ms while another suite ran, and max 125 ms with nothing else running (CPU 2 to 7 %, idle Tk p95 about 6 ms). So it was not load. Another read p99 52.9 ms late in the suite.
- **Cause**: The process state the earlier tests left behind: see P-CLN-2 (closed applications kept alive made the garbage collector slow).
- **Rule**: Measure a stall inside the whole suite, not only alone. When a stall shows only in the suite, log the garbage collector's times and count live application objects before reading your own code.
- **Kit**: `checks/check.py` runs the whole suite and prints the BUDGET lines; a collector-time log: none yet.
- **Test that would have caught it**: The stall test as the last test of the full suite.

### P-TIM-10 A walk or a probe runs beside the suite
- **Symptom**: The suite with walks beside it took 1154.9 s with 1 failure and 1 error (a 60 s idle wait timed out; a field read empty). The same 21 tests passed alone in 88 s. A probe beside a check pushed the check past its time limit.
- **Cause**: The walk loaded the machine that the suite was timing.
- **Rule**: Run no walk, probe or second suite while the suite or the check runs. Name what else ran beside a run.
- **Kit**: `tkkit.testing.runner.RunLock`: `checks/check.py` refuses to start beside another check or walk on the project (exit 2) unless `--beside`, and a part's own check warns (`LockTest.test_a_second_whole_check_is_refused_while_one_runs`).
- **Test that would have caught it**: None.

### P-TIM-11 `time.sleep(0.002)` sleeps about 15 ms on Windows
- **Symptom**: Short sleeps in a timing loop took about 15 ms each.
- **Cause**: The Windows timer resolution.
- **Rule**: Spin on `perf_counter` in timing loops.
- **Kit**: `harness.pump` and `wait_for` wait inside Tk's event loop and never call `time.sleep`; a spin wait for a timing loop: none yet.
- **Test that would have caught it**: Time 100 short waits.

### P-TIM-12 A withdrawn window is never painted
- **Symptom**: 3,900 ovals took 19 ms in a withdrawn window and 360 ms on screen.
- **Cause**: Tk does not paint a withdrawn window, so a timing there leaves the paint out.
- **Rule**: Time in a window that is mapped and hidden by cloaking, never withdrawn. Pump idle tasks before reading the clock. Over 66 timing cases the median ratio of cloaked to off-screen times was 0.94, so the cloak costs nothing.
- **Kit**: `harness.make_root` (a mapped root that is never visible).
- **Test that would have caught it**: The timing harness asserts the root is mapped.

### P-TIM-13 One sample is not a measurement
- **Symptom**: A chart draw read 37 to 121 ms on a quiet baseline, depending on what ran before it. One sample of 108.6 ms failed the check. Medians of 3 were 47 to 59 ms.
- **Cause**: The scheduler, and garbage collection of the previous scenario's data.
- **Rule**: Time a draw of a few tens of ms as the median of 3, with `gc.collect()` before each. Print every sample. Drop the previous scenario's cached data first.
- **Kit**: `tkkit.testing.timing.median_of()` collects before each of three samples and prints every sample (`MeasureTest.test_median_of_measures_three_times_and_prints_every_sample`).
- **Test that would have caught it**: The timed-draw helper returns every sample.

### P-TIM-14 A budget check stands before the correctness asserts
- **Symptom**: After budgets moved to a helper that can skip, 4 tests checked a budget before their correctness asserts and 3 checked several budgets in a loop. One "budget not shown" skip hid the rest.
- **Cause**: A skip ends the test.
- **Rule**: Take one baseline pair around all the timed calls of a test. Check every budget together as the test's last statement. Never assert on a raw duration.
- **Kit**: `tkkit.testing.timing.check_budget`; the scan rule `budget-last` (`TestRuleTest.test_a_budget_check_must_end_its_test`).
- **Test that would have caught it**: That scan.

### P-TIM-15 A skipped timing is counted as a pass
- **Symptom**: A check skipped a timing under load and stayed green. Its tail read `skipped=1`; a rerun outside the check skipped nothing, so the skipped budget was never named.
- **Cause**: "Skipped" reads like "ok" in a summary, and the skip depended on the run.
- **Rule**: A skipped timing is a budget not shown. The check prints one line per skip with its reason. A strict switch turns the skip into a failure.
- **Kit**: `TKKIT_STRICT`; `checks/check.py` prints the BUDGET lines and every skip with its test and its reason (`tkkit.testing.runner.skipped_tests()`, `RunnerTest.test_every_skip_has_its_test_and_its_reason`).
- **Test that would have caught it**: Force a skip; the check's output names it.

### P-TIM-16 A stub keeps a latency line green
- **Symptom**: The stall line and the tab-switch line of the acceptance bench were stubs ("needs a test hook") for two rounds of work. Once measured, they failed on a quiet machine: p99 63 to 77 ms against 50, max 129 to 136 against 100, and 3 to 4 of 30 switches over 50 ms.
- **Cause**: A stub measures nothing and reads green.
- **Rule**: Count a stub as "no test". Turn it into a measurement in the same run its hook lands. A line the product cannot meet yet gets a test of its own marked as an expected failure, with a note on who must fix it; it is reported as not met.
- **Kit**: `tkkit.testing.timing.not_measured()` gives the verdict "not measured", which the check and the report count apart from met, and fails under `TKKIT_STRICT` (`MeasureTest.test_not_measured_is_a_skip_with_its_own_verdict_and_never_met`). An expected-failure line reported as not met: none yet.
- **Test that would have caught it**: Any stub line left prints "not measured" and fails a strict run.

### P-TIM-17 One budget mixes the ticks of the switches with all other ticks
- **Symptom**: A test's line "every switch under 50, p99 under 50, none over 100" printed "not met" in every run because the whole-run p99 was 58 to 63 ms, while the stall outside the switches met (p99 43 to 62, max 44 to 73).
- **Cause**: The budget did not say whether it covers the ticks of the switches themselves.
- **Rule**: State each stall budget for a named window: outside the switches, and with the switches. Report both numbers.
- **Kit**: `StallMonitor` (`start()`, `stop()`); `timed_samples()` and `report(late_ms)` give the report of a chosen part of the ticks, so both numbers can be printed (`FakeScheduleTests.test_reset_and_a_report_over_chosen_samples`).
- **Test that would have caught it**: The test prints both numbers apart.

### P-TIM-18 A probe that read nothing
- **Symptom**: Three stall probes reported "0 slow ticks". The sampler thread had stopped at its first sample, and the probe read the wrong stall monitor.
- **Cause**: A relative-path call raised across two drives inside the sampler. A helper for idle lateness made a monitor of its own.
- **Rule**: A probe prints how many samples it took and which monitor it read. Wrap each sample in a try and count the errors. Use absolute paths.
- **Kit**: every reading says what read it and how many samples: `source` and `n` in a `TickSampler` report and in a walk step's stall, `StackSampler.describe()` with its error count (`ProbeTest.test_readings_say_what_read_them_and_how_many_samples`).
- **Test that would have caught it**: The probe fails when its sample count is 0.

### P-TIM-19 The probe changes the timing
- **Symptom**: With a sampler taking the main thread's stack every 2 ms, the stall max read 48 to 58 ms. Plain runs read 70 to 120 ms.
- **Cause**: The sampler thread changes how the threads are scheduled.
- **Rule**: Use a stack sampler to see what a slow tick was doing. Never use its runs to judge the budget; label them apart.
- **Kit**: `tkkit.testing.harness.StackSampler`; its `describe()` line says that a run with the sampler on does not judge a budget (`ProbeTest.test_readings_say_what_read_them_and_how_many_samples`).
- **Test that would have caught it**: None.

### P-TIM-20 A bench line misreads a keyed job as a restart
- **Symptom**: A bench line failed once in a 453.9 s check with "restarted: Saving settings", on unchanged code.
- **Cause**: The job is keyed. A second save after a finished one was counted as a restart, from a name seen twice.
- **Rule**: Count a restart only when a job seen before did not end "done".
- **Kit**: none yet.
- **Test that would have caught it**: Run a keyed job twice in a row; assert 0 restarts.

### P-TIM-21 Headroom quoted from the wrong run
- **Symptom**: A step read 0.83 s in a fresh process and 0.96 s inside the suite, against a 1 s budget. A request for headroom went to another builder and was repeated unmeasured. On a quiet machine the same test printed 0.54 s alone and 0.55 s in its module, with no code change.
- **Cause**: The number was taken under load, which a baseline checked only on a miss does not show.
- **Rule**: Quote headroom from the suite's own run with nothing else at work, and say so. Measure a reported slow budget again on a quiet machine, split by step, before changing code or repeating a request.
- **Kit**: `budget_log` (every verdict, a met one too, with its baselines before and after and the load of other programs during the measurement: `LoadDuringTest.test_the_line_says_the_load_during_beside_the_baselines`).
- **Test that would have caught it**: None; the request must carry the baseline.

### P-TIM-22 A timeout that was load, or a file half written by someone else
- **Symptom**: A suite timed out at 540 s while another builder rewrote a module; the next run passed in 134 s. A check timed out at 300 s with every test passing (318.8 s at CPU 20 to 54 %); the rerun took 254.7 s, and the changed tests were 12.2 s against 11.8 s.
- **Cause**: Load, or code edited under the run.
- **Rule**: Rerun a timeout once. Compare the modification times of the code under test with the run's start. Time the changed tests' share, old build against new, before cutting anything.
- **Kit**: `checks/check.py` (time limit) prints the seconds used against the limit for every child (`TestsPartTest.test_a_passing_suite_is_ok_and_leaves_its_numbers`); the CPU baseline and the load of other programs during the measurement stand in each BUDGET line of `tkkit.testing.timing`; `RunLock` names another run on the project. A comparison of modification times with the run's start: none yet.
- **Test that would have caught it**: None.

### P-TIM-23 A before and after that differ in two things, or were taken under load
- **Symptom**: Runs in hidden windows read 30 to 100 % slower than earlier runs on screen (a scatter of 200,000 points 29.5 ms against 66 to 77 ms; startup 311 ms against 415 ms). The tester could not separate the window mode from a chart change made in the same hour. Later, whether the tab stack costs stall time under jobs was "not judged": every reading had been taken on a loaded machine.
- **Cause**: Two variables changed between the readings, or the machine did.
- **Rule**: Settle a timing difference only with a quiet measurement of a single change: the two trees in turn on one machine. Otherwise record it as not judged.
- **Kit**: `judge_reading` marks loaded readings "not shown"; an A/B runner for two trees: none yet.
- **Test that would have caught it**: An alternating run of the two trees.

### P-TIM-24 A timing on a table far below the real scale
- **Symptom**: The user, on reading a timing made on 400 rows: nowhere near enough. The real scale was 600 points by 50 groups, 30,000 rows.
- **Cause**: The test's data was a convenient size.
- **Rule**: Every latency and acceptance number is measured on the real-scale preset. A number from a smaller table does not count. When a budget names a data set, say which part of it the call reads and time that part at full scale.
- **Kit**: `tools/synth/make_dataset.py --preset real|large`. The kit's own table limit is held at a wide table's scale, 19,999 rows of 34 columns (`CellLimitTest`); its repaint budget is held on a narrow table only (three columns, 20 rows on screen: `MillionRowsTest.test_repaint_of_a_million_rows_is_inside_a_frame`), which says nothing of a wide page or of Tk's own painting.
- **Test that would have caught it**: A timing test asserts its input's row count before it times.

### P-TIM-25 The clock starts after the work has run
- **Symptom**: A load probe printed "context to ready 0.1 s" with a 2 GB peak. Timed from the application's construction, the load took 22.5 s before the change and 20.9 s after.
- **Cause**: Restored settings set the context, and the shown tab loaded its table while the project opened, before the clock started.
- **Rule**: Start a load probe's clock before the application is constructed, in one fresh process per measurement. Print the context the application opened with.
- **Kit**: none yet.
- **Test that would have caught it**: The probe prints the state at clock start.

---

## 15. Test fixtures and simulated data with truth

### P-FIX-1 Tests compare the application with its own output
- **Symptom**: No failure is recorded; it was the base from the start, because no real data file existed.
- **Cause**: A test that compares the product with the product proves nothing.
- **Rule**: A generator that imports nothing of the product writes the data and a truth file. An independent check verifies each generated folder against its truth. Tests assert against the truth.
- **Kit**: `tools/synth/make_dataset.py` with `truth.json`; `tools/synth/verify.py`.
- **Test that would have caught it**: The generator's own tests and the verify step.

### P-FIX-2 A fixture whose right answer is not the only good one
- **Symptom**: Wrong answers scored nearly as well as the true one: 0.73, then 0.95 against the true one, a margin of 0.07. Random designs reached about 0.57. A "same score one step off" check read 0.02 to 0.39, because a quarter of the shifted positions fell off the fixture's pattern.
- **Cause**: The planted pattern was not unique among the answers the product may try, and it ended at the fixture's edge.
- **Rule**: Score every kind of answer the product may try in the independent check. Choose the design by its worst wrong score without noise (the best of 24 random draws in the project) and record that score in the truth file (0.47 and 0.14 as built). Draw a pattern on past the positions a check will move to.
- **Kit**: `tools/synth` (truth file, `verify.py`); an identifiability figure in the truth file: none yet stated.
- **Test that would have caught it**: The gap between the true answer and the runner-up, asserted per fixture.

### P-FIX-3 A new effect or column in the fixture moves old bars
- **Symptom**: After an effect was added to one feature and the target only, a recovery score on the other features fell to 0.879, below its old bar. A new condition column, split by parity, left four of six files with no target row for one value, so a filter on that value would have found nothing.
- **Cause**: The bars were set before the effect. The condition column was not crossed with the target rows.
- **Rule**: When a fixture gains an effect or a condition column, run every recovery bar again and write the target rows per file and per value into the truth file.
- **Kit**: `tools/synth` (`truth.json` holds what the generator knows).
- **Test that would have caught it**: Every condition value has target rows in every file a test needs.

### P-FIX-4 Fixtures with only tidy columns and clean cells
- **Symptom**: A text column that was empty in its first 50 rows became an all-missing numeric feature, and the output lost the file's text. On real-shaped data, 5 error-text cells in one column of one file of eight changed how the column was grouped, and a result read 0.177 for a true 0.8.
- **Cause**: The loader guessed column types from a 50-row sample. Only one fixture had such a column, and the fixtures were clean.
- **Rule**: Give fixtures the columns a first-rows guess misreads: text on a few late rows, codes with leading zeros, a timestamp, numbers on the first 600 rows then words, a few error cells, sentinel values. Record the expected role of each in the truth file. Keep an awkward fixture for each case the present data does not show.
- **Kit**: `tools/synth` (a missing-value sentinel, extra and renamed columns, awkward cases: empty file, one row, a column of text, duplicate keys, huge file).
- **Test that would have caught it**: Load the awkward fixture; the result equals the truth and the count of unreadable cells is said once.

### P-FIX-5 A fixture's shape changes and nobody walks the default flow
- **Symptom**: With a new file layout in the sample, the default flow gave a wrong result (0.463 instead of 0.8965) with no warning. A bench scenario moved to one new file could not start its run: a check run of 474 s was lost.
- **Cause**: The shape changes what the product reads with no option touched. The old sample never showed it.
- **Rule**: After a shape change, walk the default flow in the hidden window with nothing touched and compare with the truth file. Move every scenario of an old file to a group of the new ones, never to the first new file.
- **Kit**: `tools/walk/walk.py` on a `tools/synth` preset.
- **Test that would have caught it**: A window walk of the default flow on the main preset.

### P-FIX-6 A shared fixture folder regenerated under running tests
- **Symptom**: Another suite was reading the shared sample folder when it had to be extended.
- **Cause**: A moved or deleted folder fails the other run for a reason not its own.
- **Rule**: Generate in a scratch folder, compare every old file by hash (416 files equal as built), copy in only the new files, and replace the truth file last, atomically.
- **Kit**: `extend_dataset()` of `tools/synth/generate.py` and `make_dataset.py --extend`: the set is generated in a scratch folder, compared file by file by SHA-256, only new files are put in and `truth.json` is replaced last by one rename (`ExtendTest.test_a_folder_that_is_right_is_not_touched`, `ExtendTest.test_a_changed_file_stops_the_extension_before_anything_is_written`).
- **Test that would have caught it**: The hash compare.

### P-FIX-7 Every test generates its own fixture
- **Symptom**: One suite reached 233 s of its 240 s limit because 6 tests each wrote a 7 s fixture.
- **Cause**: Fixture generation inside each test.
- **Rule**: Generate each preset once per test process in a temp folder and remove it at exit. Keep the small preset for shape tests. Time the suite before adding a heavy test.
- **Kit**: `tools/synth` presets (`small` under 1 s); a once-per-process fixture helper: none yet stated.
- **Test that would have caught it**: The suite's seconds against its limit.

### P-FIX-8 New helper code first runs inside the slow large case
- **Symptom**: The first slow run of the large case (20 files of about 238,000 rows, about 620 MB, about 80 s) failed only after 60 s of generation, on an untested ctypes call in a child process. A 2-file set would have shown it in 10 s.
- **Cause**: New code was first run in the slowest case.
- **Rule**: Put the large case behind a slow switch and name its skip. Smoke a new child or helper on a small set first. Measure a memory peak in a child process of its own, never in the test process. Import a platform-only module inside the function that needs it.
- **Kit**: `tools/synth` (`--preset large`); a slow switch in `checks/check.py`: `--quick` is the nearest.
- **Test that would have caught it**: The small smoke run.

### P-FIX-9 Tests run on one file while the user works on a set of files
- **Symptom**: A list showed 3 of 12 columns on a multi-file set while every test passed, because the tests used one file. Another walk on the set showed phantom groups and a band one position off that no test saw.
- **Cause**: The test fixture has one file shape; the real sample has a set, awkward files and more.
- **Rule**: Use the small fixture for unit tests and the real-shaped sample for the walk. Walk the multi-file case after any change of data shape.
- **Kit**: `tools/synth` (csv files, one per group; presets `real` and `large`); `tools/walk`.
- **Test that would have caught it**: The walk on the multi-file preset, read against numbers written first (P-CAP-4).

### P-FIX-10 A truth formula read wrongly
- **Symptom**: The truth formula as the builder read it gave an error of 2.09 on one file while the fixture's own target gave 1.87 from it: the reading was wrong, not the model. Read rightly, the formula matched the generator to 2.8e-14.
- **Cause**: The formula was used without being checked against the fixture.
- **Rule**: Before scoring against a truth file's formula, compute it from the fixture's own values and compare with the fixture's own target rows.
- **Kit**: `tools/synth/verify.py`.
- **Test that would have caught it**: The verify step.

### P-FIX-11 A test changes shared state: the class's workspace, or the user's settings
- **Symptom**: A test that changed a project-wide setting leaked into the next test of its class.
- **Cause**: The tests of one class share a workspace. Without a redirect, tests would also write the user's own settings folder.
- **Rule**: A test that changes project-wide state is a class of its own with its own workspace. Tests and manual runs point the application's home at a scratch folder through an environment variable; the window size is stored only outside test mode.
- **Kit**: `tkkit.testing.harness.ScratchHome`; `HeadlessCase` gives every test a scratch `home` that the variables of `HOME_ENV` point at (`HeadlessCaseTest.test_the_case_has_a_home_of_its_own`). A class of its own for a state-changing test stays a habit.
- **Test that would have caught it**: Run the class's tests in both orders; the home folder is unchanged after the suite.

### P-FIX-12 A test acts before the application's first load has finished
- **Symptom**: A context-bar test raced the project load: a context it set saw stale choices.
- **Cause**: The test acted before the application was idle.
- **Rule**: Wait for idle first; refresh the choices before setting the context.
- **Kit**: `harness.wait_for(root, predicate, timeout_s)`.
- **Test that would have caught it**: The test run 10 times.

### P-FIX-13 Results differ by interpreter and library version
- **Symptom**: A numeric proof matched exactly under the target Python 3.8 and differed in the 12th digit under a newer one. A group-by on categorical keys without `observed=True` returned phantom groups only on the target's pandas (2.0.3 against 3.0.1), which showed as a phantom chart of empty cells.
- **Cause**: Different library versions behind the two interpreters.
- **Rule**: Take every number proof from the target interpreter and name it beside the numbers. Give every group-by an explicit `observed=True`.
- **Kit**: `checks/check.py` prints the interpreter first (path, Python version and Tk version, asked of the interpreter itself) and fails a run by another Python version than `"python"` of `checks/config.json` (`TestsPartTest.test_another_python_than_the_configured_one_fails`); a group-by scan: none yet.
- **Test that would have caught it**: A scan for group-by calls without `observed`; the check prints its interpreter.

### P-FIX-14 Tests spell the truth's keys by hand
- **Symptom**: A decision that renamed the keys a set of files produces turned 25 older tests red (28 failure entries) without a line of them being touched. One mapping read off the product's own table made them pass under both naming rules.
- **Cause**: The tests paired truth keys with product tables by a spelling written in the test.
- **Rule**: Map truth keys to product keys through one helper built from the product's table. When a decision renames keys, list every test that pairs stored values with a table and move them in the same piece of work.
- **Kit**: `map_keys(truth_keys, product_keys)` of `tools/synth/verify.py`, with one error that names everything that does not map (`MapKeysTest.test_one_error_names_everything_that_does_not_map`).
- **Test that would have caught it**: Run the tests under both naming rules and compare the printed numbers.

### P-FIX-15 A test made true for one fixture and one seed
- **Symptom**: An acceptance line went red after a correct change. Part was a defect and part was chance on one fold.
- **Cause**: The line asserted more than is true on that fixture.
- **Rule**: Tune no rule and no test to one fixture or seed. Make the line say what is true, and measure the rate over many seeds (the record used 40 seeds and 200 folds).
- **Kit**: `tools/synth/make_dataset.py --seed N`.
- **Test that would have caught it**: The same assertion over many seeds, with its rate.

---

## 16. Cleanup, leaks and shutdown

### P-CLN-1 Closing the application just after it mapped hangs it
- **Symptom**: 3 of 14 closes made within about 0.5 s of mapping hung with nothing on stderr. After the fix 10 of 10 runs exited with code 0 in 1.5 to 1.6 s each. (The tester's own notes still list the hang with no cause and wait 1.5 s before closing.)
- **Cause**: Tk's own timers, such as a ttk progress bar's, carry a Tcl list as their script. `after_cancel` cannot take it: it raised `TypeError`, and the close stopped before `destroy`.
- **Rule**: Cancel every pending `after` at the Tcl level (`after info`, then `after cancel` on each). Run each step of a close in its own try. `destroy` comes last, then the root is released.
- **Kit**: `AppShell.close()` (releases everything); `harness.close(root)`.
- **Test that would have caught it**: Start, map and close at once, ten times, each under a time limit; the process exits with nothing on stderr.

### P-CLN-2 Closed applications stay alive and make the garbage collector slow
- **Symptom**: A full collection grew from 10 ms at the start of the test suite to 190 ms at its end. One of 124.7 ms ran in a worker thread during a measured change, and the stall test read 125 to 130 ms inside the suite while it read 68 ms alone. After the fixes the heap stayed at 135,000 to 152,000 objects, a full collection took 23 to 36 ms, and the same change read 21 to 30 ms inside the suite.
- **Cause**: The Tcl commands that tkinter registers are held from C and keep their Python callbacks, and through them every closed application. Test classes also kept the application in a class attribute. A full collection walks every tracked object and holds the GIL from whatever thread starts it.
- **Rule**: After `destroy`, replace every command tkinter registered with a no-op. A test class sets its class attributes to None in its class teardown. Call `gc.freeze()` once every tab is built and `gc.unfreeze()` at close.
- **Kit**: `AppShell.close()` replaces every Tcl command tkinter registered and releases the interpreter (`Closing.test_close_leaves_no_after_no_command_no_interpreter` holds weak references to a closed tab, frame and shell); `harness.close(root)` for a test root. `AppShell.freeze_heap()` calls `gc.freeze()` once every tab is built and the close unfreezes; no test reads the freeze.
- **Test that would have caught it**: After 50 open-and-close cycles a weak reference to a closed application is dead after a collect; time a full collection across the suite.

### P-CLN-3 A Tk object is freed on another thread and the process aborts
- **Symptom**: The check stopped now and then with `Tcl_AsyncDelete: async handler deleted by the wrong thread`: no test result, the process gone. With a keeper for roots, 4 full suites and 9 partial runs had no crash.
- **Cause**: After a root was destroyed, its last reference sat in a garbage cycle (a chart's image list, a bound method stored on a widget). The cyclic collector freed it in whatever thread allocated next (the watcher, a job thread), so Tcl was deleted off the thread that created it.
- **Rule**: Keep every Tk root in a keeper from its creation and release it on its own thread, after a `gc.collect()` there. Keep every Tk object (widget, variable, image, bound method, closure over a widget) out of job functions, arguments and results.
- **Kit**: `tkkit.runtime.tkthread.keep(root)` and `release()`; `harness.make_root` / `close` and `AppShell.close()` keep and release every root in that way (`KeepReleaseTests.test_release_on_another_thread_lets_nothing_go`, `CloseTest.test_the_interpreter_is_released_on_this_thread`).
- **Test that would have caught it**: A child process that builds such a cycle: without the keeper it aborts, with it it prints "freed".

### P-CLN-4 A widget subclass attribute shadows a tkinter internal
- **Symptom**: A ttk subclass with an attribute `_options`, and another with a method `state` used as a test hook, broke tkinter's own methods. The error came from inside tkinter.
- **Cause**: tkinter keeps its own state in plain attributes and methods: `_options`, `state()`, `_w`, `_name`, `tk`, `children`, `master`, `_root`.
- **Rule**: Name a subclass's attributes after their purpose with a prefix of the class. The test hook is `test_state`, never a ttk method name.
- **Kit**: every widget exposes `test_state()`; the scan rule `shadow` finds a tk or ttk subclass that names an attribute after a tkinter internal (`ProductRuleTest.test_shadowed_internals`).
- **Test that would have caught it**: A scan of widget subclasses for the listed names.

### P-CLN-5 A hidden canvas image item whose image was freed
- **Symptom**: Hiding a slot of a thumbnail grid raised "image doesn't exist".
- **Cause**: Tk reads an image item's `-image` again on any `itemconfigure`, also one that only hides it. The `PhotoImage` had been dropped from a cache that keeps the images on screen plus 160 recent ones.
- **Rule**: Set `image=""` in the same call that hides the slot. Give a reused slot its new image before it is shown.
- **Kit**: for charts: `Chart.image()` holds a photo for as long as its canvas item exists, and the next draw deletes the item first (`Raster.test_an_image_item_never_outlives_its_photo`). A thumbnail grid with slots: none in the kit.
- **Test that would have caught it**: Scroll 20,000 names; images held stay at 184 or fewer, canvas items at 98 or fewer, with no Tk error.

### P-CLN-6 Images and items kept between renders
- **Symptom**: No failure is recorded; the as-built rule.
- **Cause**: A Tk `PhotoImage` lives only while Python holds a reference, and items left from an earlier render pile up.
- **Rule**: Each render deletes all items, empties the chart's image list, and draws again. No item is kept between renders.
- **Kit**: `tkkit.plot.Chart` core.
- **Test that would have caught it**: Item and image counts stay flat over 200 renders.

### P-CLN-7 System drawing handles from unchecked create calls
- **Symptom**: With no result check, a failing pen creation would have cached a zero handle and left a half-drawn image on screen.
- **Cause**: The system's create calls return 0 on failure; the handle was cached and selected unchecked.
- **Rule**: Check every create, select and draw call made through ctypes and raise before the handle is cached. Make the cleanup safe at any point of construction and when called twice. On failure fall back to canvas items, say it once on stderr, and try again on the next render.
- **Kit**: none yet.
- **Test that would have caught it**: A stub that makes each call fail in turn and counts handles made against handles deleted: 200 renders with failing calls left 44 objects against 45 before.

### P-CLN-8 Leftovers after a run
- **Symptom**: No single failure is recorded; a list the builders checked at every hand-back.
- **Cause**: A window, a main loop, a pool worker or a probe left running loads the next run's timings.
- **Rule**: Leave no window, main loop or worker process running: list the processes and check for pool workers and probe names. Restore the GIL switch interval on close. Save settings in a debounced thread job, synchronously only at exit. The application exits with nothing on stderr.
- **Kit**: `JobManager.shutdown()`; `AppShell.close()` (restores the switch interval); `checks/check.py` (exit 0 only when the watcher saw no window); `Watcher.leftover()` names the processes a child left running, and the runner ends them by pid and fails the run (`RunnerTest.test_a_process_the_child_left_running_is_named_and_ended`).
- **Test that would have caught it**: After the check, no child process of it is alive.

### P-CLN-9 Overwriting an image file that was just read
- **Symptom**: A test that wrote over an image file it had just read failed with an invalid-argument error on Windows.
- **Cause**: The image library memory-maps an uncompressed file, and the map lives as long as the image object.
- **Rule**: Drop the image object before writing the file.
- **Kit**: none yet.
- **Test that would have caught it**: Read, delete the object, write, on Windows.

### P-CLN-10 A font object collected on a worker thread stalls that thread
- **Symptom**: After charts had been made and destroyed, a worker thread stood still for about a second per font the charts had created (a chart has up to seven), although it called nothing of Tk. Found while building the kit's charts; the stall moved from run to run because it followed the garbage collector.
- **Cause**: A `tkinter.font.Font` object deletes its Tk font in `__del__`. When the object is freed by a collection that happens to run on a worker thread, that thread calls into Tk; a Tk call from a thread that is not the interpreter's waits for the main loop, and with no main loop running it waits out a timeout.
- **Rule**: Whoever makes a `Font` object deletes the Tk font itself, on the Tk thread, when its widget is destroyed, and tells the object not to (`font.delete_font = False`). Fonts are made in two places only: the theme (named fonts that live as long as the root) and the chart base.
- **Kit**: `Chart` keeps its fonts in a dict and deletes them on `<Destroy>` (`_drop_fonts`); `theme.init` makes the named fonts once per root and `theme.forget` drops them; the scans `measure` and `font-family` point at font use outside those places.
- **Test that would have caught it**: Make and destroy 20 charts on the Tk thread, then run `gc.collect()` on a worker thread under a time limit of 100 ms.

---

## 17. Running the suite unattended

### P-RUN-1 The check and its children disagree on the text encoding
- **Symptom**: A check started from one shell crashed in its own output reader after a 450 s suite, with a decode error on a non-ASCII byte. From another shell a wrapper exited 1 after its tests had passed, and "..." showed as mojibake.
- **Cause**: One shell's environment set the Python I/O encoding, so children wrote UTF-8 while the parent read the locale's code page. In the other case the child wrote the code page and the parent read UTF-8.
- **Rule**: Set `PYTHONIOENCODING=utf-8` in every child's environment and read its output as UTF-8 with replacement of bad bytes. Judge the run by the exit code and the watcher's count.
- **Kit**: `tkkit.testing.watch.background_env()` sets `PYTHONIOENCODING=utf-8` for every child and `tkkit.testing.runner.run_child()` reads the output as UTF-8 with bad bytes replaced (`RunnerTest.test_a_child_s_output_is_read_as_utf8_and_bad_bytes_do_not_end_the_run`).
- **Test that would have caught it**: A child that prints a non-ASCII character through the check's reader.

### P-RUN-2 The summary and the failures are not in what the check prints
- **Symptom**: The check printed only the last 25 lines of the test output. The "Ran N ... skipped" counts were hidden, because test prints landed after the summary.
- **Cause**: Piped stdout is block-buffered, so prints arrive after unittest's summary on stderr.
- **Rule**: Line-buffer stdout in test support modules and in children that print. The check prints every FAIL and ERROR block whole, one line per skip, and the counts.
- **Kit**: `checks/check.py` (prints every FAIL and ERROR block whole, the BUDGET lines, the scan findings, the layout result); each part check prints the same for its own suites, with a `timing:` line that counts every budget they held.
- **Test that would have caught it**: The last lines of a piped run hold unittest's summary.

### P-RUN-3 New window code is first tried in a full run of the suite
- **Symptom**: A suite run took 300 to 490 s. A fault in new window code cost a whole run and could leave a window on the user's screen.
- **Cause**: There was no short run under the same watcher.
- **Rule**: Run a new module, scenario or child alone under the watcher first: seconds, a few hundred polls, 0 violations.
- **Kit**: `tkkit.testing.watch` used alone; `checks/check.py --only ...` and `--quick`.
- **Test that would have caught it**: The wrapper's log says 0 violations before the suite starts.

### P-RUN-4 An exception in a Tk callback fails no test
- **Symptom**: A lambda bound with `tag_bind` that required an event argument raised `TypeError` inside a Tk callback. The tests passed; only a run log named it.
- **Cause**: Tk passes an event to bound callbacks, and other code paths called the same function with none. An exception in a Tk callback is reported by Tk and does not stop the test that caused it.
- **Rule**: Every bound callback takes `e=None`. Set the root's `report_callback_exception` to record errors (with the file and line of the wrapped function), write them to stderr and show "Internal error" in the status bar. Every window test asserts the error list is empty at its end.
- **Kit**: `tkkit.runtime.errors.record(root)` keeps every exception of a Tk callback with the callback's name; `AppShell` shows it in the status bar and lists it in `errors`; `HeadlessCase` fails a test whose root recorded one, and `checks/check.py` fails a run that printed one (`RecorderTests.test_an_exception_in_a_binding_is_kept_with_the_callbacks_name`, `CallbackErrorTest.test_an_exception_inside_a_callback_fails_the_test_that_caused_it`).
- **Test that would have caught it**: Raise in a binding and in an `after` callback; read both back from the error list.

---

## 18. Process and working method

What to measure before changing: P-WRK-1 to 3. What reviews found that tests did not: P-WRK-4
to 6. What a hand-back must show: P-WRK-7 to 8. Working beside others: P-WRK-9 to 12. Tests
that prove nothing: P-WRK-13 to 21.

### P-WRK-1 A stall fix kept without a number that shows its gain
- **Symptom**: A veil that hid heavy canvases on hidden tabs left the stall gaps at 51 to 62 ms and was taken out again. The changes that were kept each showed 24 to 54 ms of Python leave a gap.
- **Cause**: The fix was aimed at a guess, not at a timed callback.
- **Rule**: Before keeping a stall fix, time each Tk callback inside the gaps before and after. Take out a fix that does not move the number. Quote both numbers either way.
- **Kit**: `StallMonitor` (before and after reports); a callback timeline: none yet.
- **Test that would have caught it**: A gap probe that wraps each `after` callback in a timer beside the stall monitor.

### P-WRK-2 Two hours on eight probe variants with no cause found
- **Symptom**: A stall miss (max 99 and 157 ms in 2 of 11 quiet runs) was probed for two hours across eight variants. The user's priority changed before a fix. Keeping hidden charts and tables from drawing changed nothing (p95 stayed 17 to 25 ms); unmapping the hidden tabs did.
- **Cause**: Narrow fixes were built before the coarse premise was tested.
- **Rule**: Test the coarse premise first (here: unmapped against mapped), then narrow down one kind of widget at a time. When a timing miss has no single cause after the first round, report the readings and ask whether it is worth more time.
- **Kit**: none yet.
- **Test that would have caught it**: The same stall test on the two coarse variants, in alternating rounds.

### P-WRK-3 A slow path is changed before it is measured
- **Symptom**: A request said a selection setter rendered a whole chart again. A probe showed it already painted only the overlay: 0.47 ms for 8 charts. A planned speed change was to save 0.4 s and saved 0.07 s. A step put at 2.2 s by subtracting the other steps from a total took 0.5 s when timed itself.
- **Cause**: The slow path was guessed, or computed by subtraction, not timed.
- **Rule**: Measure the path a change targets before changing it and report its before number. Time a step by wrapping the call itself. Profile again before claiming the gain.
- **Kit**: none yet.
- **Test that would have caught it**: None; the hand-back carries the before and after numbers.

### P-WRK-4 Green tests covered what had been asked, and nothing else
- **Symptom**: After days of green tests, an independent reviewer who read the captures and the layout code listed 6 blockers, 14 things to fix and 8 points of polish on layouts that move or are crowded (section 4). Some findings were read in the code only and had to be confirmed in the window before any change.
- **Cause**: The checks covered only the three things asked so far: nothing over a plot, nothing cut at the smallest window, latency.
- **Rule**: Have someone who did not build it read the captures and the layout code against the stated rules. Mark each finding as seen or inferred. Turn each into a geometry assertion that is red before the fix.
- **Kit**: `LayoutProbe`; `tools/walk/walk.py`; `tkkit.testing.report` (one page a reviewer can read).
- **Test that would have caught it**: The layout probe over every tab and state (P-MOV-18).

### P-WRK-5 Chart faults found only by eye
- **Symptom**: Found by a person looking at pictures, never by a test: one-tick axes, a hidden band, colliding labels, value colours turned olive, rings chained into a band, misplaced rotated text, a serif font, a cut sign on a number, a title cut in the middle, an axis title far from its axis, names that look the same after an end cut.
- **Cause**: Tests counted items and checked numbers.
- **Rule**: Turn each such finding into a rule check that reads the chart's layout. Keep the look step as well.
- **Kit**: `tkkit.plot.rules.check_chart` covers the legend, tick-label overlap, text outside the canvas, cut text and "Too small", and since the build also title distance, grid count, font family, value colours and mark gaps (`Rules.test_every_rule_is_exercised_here`).
- **Test that would have caught it**: The rule checks named in P-CHT-6, 8, 11, 13, 16, 17 and P-DPI-6.

### P-WRK-6 A scan that never fails may match nothing
- **Symptom**: No failure is recorded; the rule was set when the scans were made part of the check.
- **Cause**: A scan or a watcher that reports nothing looks the same as one that is blind.
- **Rule**: Every source scan passes on the tree and fails on a planted sample before it becomes a step of the check. The same holds for the window watcher (P-WIN-13).
- **Kit**: `tkkit.testing.scans` with planted samples in `tests/kit/test_testing_*.py`.
- **Test that would have caught it**: The planted samples.

### P-WRK-7 A hand-back that claims without evidence
- **Symptom**: Claims such as "fixed", "fits" and "green" could not be checked later, and several were wrong (P-CAP-2, P-CRW-1, P-DPI-1).
- **Cause**: The evidence was not asked for in a fixed form.
- **Rule**: A hand-back gives, per touched tab: the captures at the smallest window (96 and 120 dpi) and the large size, each read, with every chart's state, the right edge and every list; each size as content or frame; the hashes of the captures. Per timing: budget, median, worst sample, margin, cache state, baseline CPU and lateness, and what else ran; every skip and every quiet miss named. The watcher's line "N polls, 0 violations". That no process is left. The interpreter and the tree each result came from.
- **Kit**: `tkkit.testing.report` (captures with hashes, layout diffs, chart rule violations, timing verdicts, scan findings, one pass or fail line); `budget_log`.
- **Test that would have caught it**: None; the report is the form.

### P-WRK-8 What was not measured is not written down
- **Symptom**: Three as-built notes had to say afterwards what was never proved: a job's time not measured at the largest scale; a page not captured at the large size; a before and after not judged because the machine was loaded.
- **Cause**: A missing measurement reads like a pass unless it is stated.
- **Rule**: An as-built note states its fixture, window size and dpi, and what was not measured.
- **Kit**: the "not shown" verdict of `tkkit.testing.timing`; `tkkit.testing.report`.
- **Test that would have caught it**: A hand-back form with a "not shown" line per budget.

### P-WRK-9 A red check that belongs to someone else's unfinished edit
- **Symptom**: 11 failures and 1 error came from another builder's unfinished edits. In another run, 5 errors were all one `AttributeError`: two source files had been rewritten 4 and 6 minutes into the run, and on a copy of the last commit the same modules ran 13 tests OK. A shared package was broken for about 10 minutes during one builder's walks.
- **Cause**: Several builders change one tree at once.
- **Rule**: When tests you did not touch fail, compare the modification times of the files in the traceback with the run's start, and run the tests on a copy of the run-start tree before reading your own code. Walk on a copy of the run-start tree with only your own paths laid over it, and name the tree each result came from.
- **Kit**: none yet.
- **Test that would have caught it**: The two-tree run.

### P-WRK-10 A rewrite proved equal only on small fixtures
- **Symptom**: A helper changed at least 16 single-file results, and a note rule changed the notes of the 20-file set (P-TXT-5), while the small fixtures showed nothing. The final comparison: 268 of 303 output files byte-equal, each difference named.
- **Cause**: The fixtures did not cover the case.
- **Rule**: Prove a rewrite equal to the code before it on isolated before and after trees: single-file outputs byte for byte, and the large set's notes too.
- **Kit**: none yet.
- **Test that would have caught it**: A before/after comparison script over every fixture and the large set.

### P-WRK-11 A config field the GUI does not send is read as an old default
- **Symptom**: Every run started from the GUI went out with a new option off, because the GUI did not send the key. No error; plausible numbers.
- **Cause**: The reader takes a missing key as an old record.
- **Rule**: Send every config field explicitly. A test reads it back from the stored record.
- **Kit**: none yet.
- **Test that would have caught it**: Start a run from the window and read the field back.

### P-WRK-12 Slips of the working shell
- **Symptom**: A scripted replace loop replaced every "p" with "a" in a source file, with no backup; the file was rebuilt token by token. The rule was written down and broken again for "only one line". A shell script edited while it ran broke at its tail. A wait on a mistyped background task id left 30-minute waiters behind.
- **Cause**: No copy before a scripted write. The shell reads a running script from the byte offset it has reached.
- **Rule**: Copy every file a script edits before the script runs, one line included; otherwise edit one place at a time. Never edit a running shell script; write a new one. Wait on the id the background call returned, copied, never typed. A slip that comes back after its rule was written needs a guard, not more text.
- **Kit**: none yet (a working habit with no code home; this entry is where it is stated).
- **Test that would have caught it**: None.

### P-WRK-13 Tests that share one window get the wrong size
- **Symptom**: A 1440x960 chart was packed into a withdrawn root that had kept 480x320 from an earlier test. `winfo_width` said 480 and the test measured a size factor of 1.0 instead of 1.75.
- **Cause**: A withdrawn Tk window keeps the size of its first content.
- **Rule**: Give each sized chart its own fresh window. Assert its size before measuring. Destroy it after.
- **Kit**: `harness.make_root(size=...)` per case; `HeadlessCase`.
- **Test that would have caught it**: The size assert.

### P-WRK-14 A test of a fallback that never reaches the fallback
- **Symptom**: A "title left out" case used one long word at 640 px, where it fitted; the reported state said "whole", agreed with the canvas, and the test passed. A forced-failure case passed with no failure at all, because the layout under test never made the stubbed call.
- **Cause**: The test checked that two things agree, not which state they agree on; or it never checked that the failure happened.
- **Rule**: Build the size where the fallback happens (240 px there) and assert the state itself, after the pending render has run. Before asserting what the code did after a failure, assert that the stub really failed.
- **Kit**: `ChartLayout.left_out` and `too_small` are the states to assert.
- **Test that would have caught it**: The state assert; the "stub was reached" assert.

### P-WRK-15 A pixel test that fails once in the whole check
- **Symptom**: A same-pixels test failed in the whole check with 19,586 differing pixels. It passed 3 times alone, in its module's order (93 tests) and in the rerun. A probe showed the image and the items identical.
- **Cause**: Cause not established.
- **Rule**: Rerun a failed pixel test alone, then with its module, then in the whole check, before touching code. If it passes, keep the failing log and report it; change nothing for it.
- **Kit**: none yet.
- **Test that would have caught it**: None.

### P-WRK-16 Tests that assert display text
- **Symptom**: Three of the tester's assertions failed while the product was right: a label compared with another wording of the same fact; a message expected empty that held notes; a state searched as JSON text, which failed on a tuple key a builder had added.
- **Cause**: Labels and messages are written for the user and carry more than the fact.
- **Rule**: Assert a state by its structured fields. Print the text for the report. A test that searches a state for words turns every key into text first.
- **Kit**: `test_state() -> dict` on every widget, block and tab; `Chart.layout()`.
- **Test that would have caught it**: A review of asserts on display text.

### P-WRK-17 A test that passes over the fault it was written for
- **Symptom**: With a faulty input the job still ran and predicted, but the result was wrong (0.177 for a true 0.8), and the test asserted only that the job ran. Another test caught one named fault but gave the same result with a second fault switched on.
- **Cause**: The test asserted that something happens, not what comes out.
- **Rule**: Assert against the truth file: true values within a tolerance, and row counts. Switch each named fault on and list what the test catches and what it misses.
- **Kit**: `tools/synth` (`truth.json`); fault switches: none yet.
- **Test that would have caught it**: The fault-switch run.

### P-WRK-18 A number taken from someone else
- **Symptom**: One builder quoted an error of 0.68 and 0.72. The tester's recomputation over 30,000 positions gave 0.087 and 0.036. The other setup had never been written down.
- **Cause**: The setup was not recorded with the number.
- **Rule**: Base a verdict or a request on a run of your own, with the setup written beside the number. Write a request to change someone else's test from a run of that change on a copy of the tree.
- **Kit**: none yet.
- **Test that would have caught it**: None.

### P-WRK-19 "Passed" without saying where
- **Symptom**: For a long time the window parts of several acceptance lines were tested only at package level, and the report said "pass".
- **Cause**: There was no test hook to drive the window.
- **Rule**: A line counts as shown in the application only when a test drove the window through the test hook: select the tab, set the context, wait for idle, read the state, act, close. Say per line whether it was shown in the window or at package level.
- **Kit**: `AppShell` (`select(name)`, `shows`) and `test_state()` are the hook; `harness`; `tkkit.testing.report`.
- **Test that would have caught it**: One row per line in the report with "where shown".

### P-WRK-20 A change breaks old tests in another module
- **Symptom**: Adding a seventh tab failed a test that hard-coded six. Changing what a chart draws in its caption failed an old test in another module that read the caption.
- **Cause**: Tests held literals that the change moved.
- **Rule**: Derive counts from the tab list. Before the first full check after a change, search the tests for reads of what you changed.
- **Kit**: none yet (`AppShell(tabs=[...])` is the one list to derive from).
- **Test that would have caught it**: The search.

### P-WRK-21 A product function stored on a test class becomes a method
- **Symptom**: A new test class failed on its first call.
- **Cause**: A plain function assigned to a class attribute becomes a bound method and gets the test as its first argument.
- **Rule**: Store the module, or wrap the function with `staticmethod`.
- **Kit**: none yet.
- **Test that would have caught it**: The first run of the class.

---

## The twenty that cost the most

Ranked by time lost or by how often the problem came back, judged from the records.

| Rank | Ids | What it cost |
|---|---|---|
| 1 | P-TAB-2, P-TAB-1, P-WRK-2 | The stall budget under real jobs and the tab switch. Missed when first measured, paused once by the user, improved for the switch by the tab stack, which then made the stall worse. Two hours of probes on eight variants found no single cause. It held a merge and ended in a judging rule, not a fix. |
| 2 | P-CRW-1, P-CRW-2, P-CRW-5 | "Too small" charts at the smallest window. Ten walks for one tab, five for another; it came back in at least six runs, each time with green tests. |
| 3 | P-MOV-18 and section 4 | Layouts that move with the data. Nobody had looked; one review listed 28 findings across all seven tabs, six of them blockers. |
| 4 | P-WIN-1, P-WIN-4 | Test windows on the user's screen and the foreground taken. Three rounds of remedies; the user's windows lost focus 4 and then 9 times in one day. |
| 5 | P-WIN-2 | Hiding windows off screen made every capture black. Nobody could look at the application, and layout faults piled up unseen. |
| 6 | P-TIM-1, P-TIM-2, P-TIM-3 | Timing tests on a shared machine. Failures from load alone, then a baseline that called everything loaded, then one that called a loaded machine quiet. Every builder lost reruns to it. |
| 7 | P-TIM-6, P-TIM-7 | A budget missed by a few ms in 4 of 13 quiet runs. The "five green in a row, restart on any miss" rule held a merge until the noted / outlier rule replaced it. |
| 8 | P-CLN-2, P-TIM-9 | Closed applications kept alive. Stalls of 125 to 130 ms that appeared only inside the full suite failed 2 of 4 full runs and looked like a product fault. |
| 9 | P-MOV-9, P-MOV-10 | A scroll bar that toggles. Nine runs of the check lost at the 900 s limit, with a hang no stack dump could name. |
| 10 | P-CAP-6, P-CAP-8 | Tests passing while the window was wrong. Recorded in at least five separate runs before the walk became part of "done". |
| 11 | P-CHT-1, P-CHT-3, P-CHT-8 | Things lying over the plot. An audit of every chart at four sizes and three factors, then two follow-up faults of the fix itself: charts falling to "Too small" and a grid that seemed to vanish. |
| 12 | P-DPI-2, P-CRW-9 | 96 against 120 dpi. Findings that "did not reproduce", and a top bar that passed its fit test at one dpi and took two rows at the other. |
| 13 | P-DPI-1 | "1280x775" meaning the content for one person and the frame for another. A chart failed for one and passed for the other. |
| 14 | P-CLN-3 | A Tk object freed on the wrong thread. The whole check stopped now and then with no test result. |
| 15 | P-JOB-1 | A missing main guard. A hung probe, then four hidden extra applications that spoilt a measurement; it happened twice, to two people. |
| 16 | P-MOV-1, P-MOV-2 | Busy words and lines that change height. 280 to 420 ms of redraws on every context change, seven charts drawn twice. |
| 17 | P-LAT-11 | A view holding the whole stacked table: about 5.2 GB and a window frozen for up to 1.3 s. |
| 18 | P-TIM-16 | Stub latency lines. Two rounds of work reported green on two budgets that failed as soon as they were measured. |
| 19 | P-TIM-10, P-WRK-9, P-TIM-22 | Running beside other work. A suite of 88 s took 1154.9 s and failed; red checks and timeouts that belonged to someone else's half-written file. |
| 20 | P-WRK-12 | A scripted edit that destroyed a source file with no backup, rebuilt token by token; the same slip came back after its rule was written. |

Close behind: P-DPI-6 (serif chart text that no test could see), P-LAT-1 (the GIL switch
interval, found early, on which every later stall number rests), P-CHT-21 (wide lines, 15 ms
against 190 to 470 ms).

---

## Not covered by the kit yet

Checked against the kit as built (`assets/project/`), no longer against its build spec.
Covered means both are named: the code, and a test, scan rule or check step that fails without it.

### A. Still not in the kit (56)

One line each: what is missing. Where a part exists, the line names it and says what is still
missing.

Would belong in `tkkit.runtime`, `tkkit.widgets`, `tkkit.blocks` or the galleries:

- P-LAT-13: a timeline of the Tk callbacks inside a stall gap. Exists:
  `StallMonitor.timed_samples()` says when each late tick fell, and `harness.StackSampler` says
  where the Tk thread was. Missing: a timer around each `after` callback.
- P-WRK-1: the same timeline as the before and after number of a stall fix. Exists: the
  `StallMonitor` reports to compare. Missing: the time of each callback inside the gaps.
- P-JOB-3: a read-back test of a system side effect. Exists: `_win_kernel32()` in
  `tkkit/runtime/jobs.py` declares `restype` and `argtypes` for the calls of `_init_worker()`.
  Missing: a test that reads the priority class back inside a worker.
- P-JOB-6: a way to make a job wait until the jobs the user waits for are done. `JobManager` starts
  every job at once.
- P-JOB-11: a check that every key of a job's result has a reader. Exists:
  `FormRunPanel.set_readiness()` for the readiness lines. Missing: anything that reads a result's
  notes for the page.
- P-JOB-12: a temp-folder prefix that only the product uses, and a search for it. The kit makes no
  temp folder for a product and cleans none.
- P-TAB-7: a check that every tab that caches a table follows every kind of change. Exists: one
  path, `AppShell.set_context()` and `invalidate()` call `on_context(ctx, changed)` of every tab.
  Missing: a check for a topic the application adds to the bus.
- P-CRW-3: the ttk minimum width of 11 characters, taken out in the theme's button styles. Exists:
  the kit's own buttons are made with `width=-4` (`Card.add_action()`) or `width=0` (`Segmented`).
  Missing: the same for a button the application makes.
- P-CRW-4: long free-text columns last. `VirtualTable` draws its columns in the order given.
- P-CRW-12: a switch of the pane arrangement by width class. `MasterDetailPanel(orient=...)` is
  fixed when the panel is made, and `TabBase.size_class()` reads the height only.
- P-DPI-9: tables that follow a change of scale. Exists: `theme.init(root, scale)` drops the
  remembered text widths and `theme.row_h()` follows the font
  (`ThemeInitTest.test_init_at_125_scales_tk_the_fonts_and_the_lengths`). Missing: nothing calls
  `virtualtable.fonts_changed()` after a scale change, and no test calls
  `VirtualTable.font_changed()`.
- P-TBL-2: column virtualisation. `VirtualTable` makes one text item per column for each row on
  screen. Exists: `SearchList(variant="checkable")` with `check_visible()` and `check_range()` in
  place of a row of check boxes.
- P-TBL-4: a guard on `VirtualTable.select()` that returns when nothing changed; it calls
  `on_select` every time. Exists: `VirtualTable.see(row)` scrolls to a row without selecting it.
- P-TBL-5: pickers filled from stored facts. This is application code; the kit has no facts cache.
- P-NTC-4: a measure of how often a warning fires on normal data. Exists: `words.OnceNotes` and
  `AppShell.note_once()` keep a note from being said twice, which is not the rate.
- P-DLG-4: a dialog driver that reads a field back before it confirms. Exists: `Dialog.press(text)`
  and `Dialog.test_state()`, which holds no field value.
- P-WIN-12: a gallery mode that shows nothing, proved. Exists: `python -m tkkit.gallery
  --background`, through `make_app_root()`. Missing: a test that runs that entry point, and any such
  mode in `python -m tkkit.plot.gallery`, which makes a plain `tk.Tk()`.

Would belong in `tkkit.plot`:

- P-TAB-4: one image for few points on a chart that is switched to often. Exists: the token
  `ChartStyle.raster_threshold` (1,000), which `with_()` can change. Missing: a test that draws few
  points as one image.
- P-CRW-8: a minimum that grows by a share of a scale. `ChartStyle.min_plot_w` and `min_plot_h` grow
  by the whole display scale, and the kit has no user size factor.
- P-CRW-13: a check that a chart fills its panel. `check_chart()` reads the chart alone;
  `ChartPanel` gives its chart the room left, and no test states a share.
- P-DPI-8: an automatic size factor from the canvas size, and a user factor. The kit decides the
  other way: the sizes of `ChartStyle` follow the display scale only
  (`Tokens.test_a_large_canvas_draws_the_same_sizes`).
- P-CHT-4: a minimum number of bars in view. `BarChart` gives every category its slot, and
  `clamp_span()` lets a zoom go down to one slot.
- P-CHT-10: chart export. `tkkit.plot` has none, so there is no second painter and no second fit.
- P-CHT-14: slanted labels. The kit draws none (`Ticks.test_tick_labels_are_never_turned`). A
  project that adds them has no spacing test and no anchor rule.
- P-CHT-22: pixel parity of an image that stands for items. Exists: dashes. `Chart.polyline()` draws
  a dashed line as its own pieces from `raster.dash_segments()`, `raster.lines_photo()` draws the
  same pieces, and Tk's dash option is never used
  (`ResultLines.test_a_dashed_line_has_the_same_dashes_as_items_and_in_an_image`). Missing: a pixel
  by pixel comparison of an image with the items it stands for, at display scale 1.0, 1.25 and 1.5.
- P-CHT-24: a test of the hover tip's repaint in two steps. Exists: `Chart._show_tip()` paints the
  old place first when the tip jumps far. Missing: a test that fails without it;
  `Budgets.test_hover_over_canvas_items` allows 30 ms, which the old path also met.
- P-CHT-27: the search for a size factor that fits. The kit has no size factor, so it has no search
  and no count of layouts per draw.
- P-CHT-30: chart export as a job. No export exists.
- P-CLN-7: checked system drawing handles. `tkkit.plot.raster` draws with numpy and Pillow and makes
  no system call; a project that does has no pattern to follow.

Would belong in `tkkit.testing`, `tools/` or `checks/`:

- P-LAT-2: a scan for `time.sleep` in worker loops. The rule `sleep` fires only in a module that
  imports tkinter.
- P-LAT-3: a GIL-hold probe, a thread that sleeps 1 ms beside the call. `timing.quiet_baseline()`
  measures such sleeps, but as the load of the machine, with no call beside it.
- P-LAT-11: a memory peak check in a child process.
- P-LAT-12: a scan against numeric imports at module level in an interface module. Exists: the rule
  `no-tk` keeps tkinter out of the layers named in `no_tk` of `checks/config.json`
  (`ProductRuleTest.test_no_tk_layer`), and the rule `import` refuses a package that is not allowed.
  Missing: the other direction, and a start test that exits when the window is mapped.
- P-MOV-6: a scan for weights, minimum sizes or shown columns set in a fill path. The rule
  `layout-insert` finds `fit_columns()` there and nothing else of this kind; `LayoutProbe` catches
  the move.
- P-TIM-5: a margin under the budget. `check_budget()` passes any value within the budget.
- P-TIM-9: a log of the collector's times across the suite. `timing.median_of()` collects before
  each sample, and that is all.
- P-TIM-11: a spin wait for timing loops. Exists: `harness.pump()` and `wait_for()` wait inside Tk's
  event loop and never call `time.sleep`. Missing: a spin helper, and a test of short waits.
- P-TIM-20: restart counting for keyed jobs in a bench. The kit has no bench; `Job.superseded` is
  the fact to count from.
- P-TIM-23: an alternating runner for two trees.
- P-TIM-25: a load probe whose clock starts before the application exists. `TabBase.build_ms` times
  the build of one tab only.
- P-FIX-2: the worst wrong score recorded in `truth.json`. `tools/synth/verify.py` checks the true
  relation and scores no other answer.
- P-FIX-7: one fixture per preset per test process. `make_dataset()` writes a folder each time it is
  called.
- P-FIX-13: a scan for group-by calls without `observed`. Exists: `runner.interpreter_info()` and
  `say_interpreter()` of `checks/check.py` print the interpreter first and fail a run by another
  version than the configured one
  (`TestsPartTest.test_another_python_than_the_configured_one_fails`). Missing: the scan.
- P-CAP-11: a walk step that acts on the status rows before it reads results. A step's `expect` can
  assert that no row asks for a check; nothing makes it do so.
- P-CLN-9: dropping an image object before its file is written. `capture.write_png()` holds no image
  object; a project that reads an image and writes over it has no helper.
- P-WRK-17: fault switches in `tools/synth`. The files under `awkward/` are fixed faults; none can
  be switched on in a set that is otherwise good.

Working method, with no code home. Nothing in the kit can hold these; each stays a habit:

- P-WRK-2: test the coarse premise first, and stop after one round without a cause.
- P-WRK-3: measure a path before changing it. `timing.timed()` and `median_of()` give the number;
  nothing asks for the number before.
- P-WRK-9: tell a red check of your own from another person's unfinished edit (modification times, a
  run on a copy of the tree).
- P-WRK-10: prove a rewrite equal on before and after trees, the large set included.
- P-WRK-11: send every config field explicitly and read it back from the stored record.
- P-WRK-12: the slips of the working shell (copy before a script edits, never edit a running script,
  wait on the copied id).
- P-WRK-15: rerun a pixel test that failed once: alone, with its module, in the whole check.
- P-WRK-18: base a verdict on a run of your own.
- P-WRK-20: derive counts from the tab list (`AppShell.names()` is that list) and search the tests
  for reads of what you changed.
- P-WRK-21: a product function stored on a test class becomes a method. No scan looks for it.

### B. Covered since the catalogue was written (63)

Each row names the code and what holds it. A file name stands before the names found in it. A rule
in the first column is a scan rule of `tkkit/testing/scans.py` or a chart rule of
`tkkit/plot/rules.py`.

| Id | Guard (code) | Held by (test, scan rule or check step) |
|---|---|---|
| P-LAT-1 | `tkkit/runtime/jobs.py`: `fast_switch_interval()` sets the GIL switch interval to 0.5 ms. `tkkit/blocks/shell.py`: `AppShell` sets it when it is made, `close()` restores it | `tests/kit/test_runtime_jobs.py`: `SwitchIntervalTests.test_fast_switch_interval_sets_and_restores`. `tests/kit/test_blocks_shell.py`: `Closing.test_close_leaves_no_after_no_command_no_interpreter` |
| P-LAT-10 | `tkkit/widgets/virtualtable.py`: `VirtualTable.test_state()`, and every other `test_state()` of the widgets: fields of constant size, a large selection capped | `tests/kit/test_widgets_teststate.py`: `CheapStateTests.test_the_tables_state_is_as_long_for_a_hundred_rows_as_for_a_million`, `EveryWidgetIsMeasuredTests.test_every_class_with_test_state_has_its_test_here` |
| P-JOB-1 | `tkkit/testing/scans.py`: rule `main-guard`. `tkkit/gallery.py`: `main()` is called under the guard only | `tests/kit/test_testing_scans.py`: `EveryFileRuleTest.test_main_guard`. `tests/kit/test_blocks_gallery.py`: `Module.test_the_process_job_can_be_sent_to_a_worker`. `checks/check.py`: step `part_scans` |
| P-JOB-2 | `tkkit/runtime/jobs.py`: `JobManager(blas_threads=1)` sets `BLAS_THREAD_VARS` before the pool is made. `tkkit/testing/watch.py`: `background_env()` sets them for the children of the check | `tests/kit/test_runtime_jobs.py`: `BlasThreadTests.test_pool_processes_get_the_blas_threads_asked_for`. `tests/kit/test_testing_watch.py`: `DecisionTest.test_the_child_environment` |
| P-JOB-4 | `tkkit/runtime/jobs.py`: `JobManager._pool_shutdown()` drops the cancelled work items, terminates the workers, then shuts the pool down | `tests/kit/test_runtime_jobs.py`: `ProcessJobTests.test_shutdown_with_a_busy_pool_returns` |
| P-JOB-7 | `tkkit/runtime/ledger.py`: `WriteLedger` with `write()`, `close()` and `summary()` | `tests/kit/test_runtime_ledger.py`: `CancelTests.test_cancel_inside_a_file_the_disk_holds_what_close_returned`, `CancelTests.test_many_threads_writing_while_close_happens` |
| P-JOB-8 | `tkkit/runtime/debounce.py`: `Debouncer.cancel()`, `flush()` and `cancel_all()` release the name they held | `tests/kit/test_runtime_debounce.py`: `DebouncerFakeTests.test_cancel_releases_the_name`, `DebouncerFakeTests.test_cancel_all_releases_every_name` |
| P-JOB-9 | `tkkit/runtime/debounce.py`: `Debouncer.call()` for input, `Throttle.call()` for a continuous gesture. `tkkit/blocks/tab.py`: `TabBase.debounce()` | `tests/kit/test_runtime_debounce.py`: `DebouncerFakeTests.test_ten_calls_in_a_burst_run_once_after_the_delay`, `ThrottleFakeTests.test_a_long_gesture_runs_every_interval_and_once_more_at_its_end` |
| P-TAB-2 | `tkkit/blocks/tab.py`: `TabBase.park_when_hidden`. `tkkit/blocks/shell.py`: `AppShell.park_hidden_tabs()` | `tests/kit/test_blocks_shell.py`: `TabStack.test_parked_tab_is_unmapped_while_hidden`, `TabStack.test_park_hidden_tabs`. `tests/kit/test_blocks_gallery.py`: `Geometry.test_the_parked_page_is_unmapped_while_hidden` |
| P-TAB-3 | `tkkit/blocks/shell.py`: `AppShell._focus_guard()` moves the focus out of a covered tab, `AppShell.shows()` answers "is it shown", the bus publishes `tab_shown` | `tests/kit/test_blocks_shell.py`: `TabStack.test_focus_does_not_stay_in_a_covered_tab`, `TabStack.test_shows_tells_the_shown_tab_from_a_covered_one`, `Events.test_tab_shown_and_context_changed_are_published` |
| P-TAB-6 | `tkkit/blocks/shell.py`: `AppShell.when_ready()`, `AppShell.set_ready()`. `tkkit/blocks/tab.py`: `TabBase.when_ready()` | `tests/kit/test_blocks_shell.py`: `Ready.test_when_ready_waits_for_set_ready` |
| P-MOV-10 | `tkkit/testing/harness.py`: `ConfigureCounter` counts the `<Configure>` events per widget while the loop is pumped. It names the loop; it does not fail a test by itself | `tests/kit/test_testing_harness.py`: `ProbeTest.test_the_configure_counter_names_the_widget_that_keeps_resizing` |
| P-MOV-11 | `tkkit/widgets/scrollframe.py`: `ScrollFrame.watch()`, `refit()`, `schedule_refit()` | `tests/kit/test_widgets_scrollframe.py`: `ScrollFrameTest.test_a_watched_child_that_grows_refits_without_a_configure_of_the_column`, `ScrollFrameTest.test_a_part_that_opens_inside_a_child_reaches_the_scroll_region_unwatched` |
| P-CRW-7 | `tkkit/blocks/tab.py`: `TabBase.fold_height_px`, `size_class()`, `on_size_class()`. `tkkit/theme.py`: `SIZE["fold_h"]`, 640 real pixels, never scaled | `tests/kit/test_blocks_tab.py`: `Folds.test_size_class_follows_real_pixels_and_changes_only_at_the_threshold`, `Folds.test_default_threshold_is_the_themes_real_pixel_token`, both again in `FoldsAt125` |
| P-DPI-1 | `tkkit/testing/harness.py`: `make_root(size, dpi)` gives a client area of exactly `size` real pixels. `tools/walk/walk.py`: `walk_once()` writes the size and the dpi in each walk and in each capture's name | `tests/kit/test_testing_harness.py`: `MakeRootTest.test_size_and_dpi_scale_are_the_ones_asked`. `tests/kit/test_testing_walk.py`: `CaptureTest.test_each_state_has_a_picture_of_the_window_s_size` |
| P-DPI-3 | `tkkit/theme.py`: `init()` makes the named fonts of `FONT`, and a widget is given its font as an option of its own | `tests/kit/test_widgets_theme.py`: `ThemeTest.test_a_label_given_the_bold_font_as_an_option_really_is_bold` |
| P-DPI-4 | `tkkit/theme.py`: `init()` puts the card styles in the option database with `option_add`, so a ttk widget made at any time under a `Card` is styled without being told | `tests/kit/test_widgets_card.py`: `CardTest.test_widgets_under_a_card_are_white_without_being_told`. `tests/kit/test_widgets_theme.py`: `ThemeTest.test_widgets_made_under_a_card_are_white_without_being_told` |
| P-DPI-6 | `tkkit/testing/scans.py`: rule `font-family`. `tkkit/plot/rules.py`: rule `font family` of `check_layout()`. `tkkit/plot/core.py`: `ui_family()` picks an installed family | `tests/kit/test_testing_scans.py`: `ProductRuleTest.test_named_fonts_as_families`. `tests/kit/test_plot_rules.py`: `Rules.test_grid_font_colours_and_gaps`. `tests/kit/test_plot_layout.py`: `Tokens.test_the_font_is_an_installed_family` |
| P-CHT-6 | `tkkit/plot/rules.py`: rule `title far from plot` of `check_layout()`, in `_titles()` | `tests/kit/test_plot_rules.py`: `Rules.test_title_far_from_plot`. `tests/kit/test_plot_layout.py`: `Bands.test_axis_titles_stay_at_their_axis` |
| P-CHT-7 | `tkkit/plot/line.py`: `LineChart.set_data()` places every mark at the x of its `Series` | `tests/kit/test_plot_layout.py`: `Ticks.test_marks_take_their_series_x` |
| P-CHT-8 | `tkkit/plot/ticks.py`: `nice_step()` and `nice_ticks()` never give fewer than `min_count` ticks, and labels are thinned apart from them. `tkkit/plot/rules.py`: rules `too few ticks` and `grid not at ticks` | `tests/kit/test_plot_pure.py`: `NumericTicks.test_a_plot_a_few_pixels_lower_keeps_its_grid`. `tests/kit/test_plot_layout.py`: `Ticks.test_a_small_parity_plot_keeps_its_grid`, `Ticks.test_the_grid_follows_the_plot_s_size` |
| P-CHT-9 | `tkkit/testing/scans.py`: rule `measure`. `tkkit/plot/core.py`: `Chart._tw()`, the chart's one cached text width | `tests/kit/test_testing_scans.py`: `ProductRuleTest.test_measure_is_fine_inside_the_cache`. `tests/kit/test_plot_draw.py`: `Scheduling.test_text_is_measured_through_one_cache` |
| P-CHT-11 | `tkkit/plot/core.py`: `Chart._cut()` cuts a title after a whole word and never inside a parenthesis. `tkkit/widgets/tooltip.py`: `ellipsize(where="words")` | `tests/kit/test_plot_layout.py`: `Ticks.test_title_cuts`. `tests/kit/test_widgets_tooltip.py`: `EllipsizeTest.test_the_three_shapes_of_a_cut` |
| P-CHT-16 | `tkkit/plot/rules.py`: rule `value colours shaded`. `tkkit/plot/core.py`: `ChartLayout.shaded` | `tests/kit/test_plot_draw.py`: `Raster.test_value_colours_are_never_shaded`. `tests/kit/test_plot_rules.py`: `Rules.test_grid_font_colours_and_gaps` |
| P-CHT-17 | `tkkit/plot/rules.py`: rule `marks touch`, for the marks of neighbouring category slots (bars and boxes; scatter points are not capped). `tkkit/plot/core.py`: `ChartLayout.mark_gap`, `mark_slot` | `tests/kit/test_plot_rules.py`: `Rules.test_grid_font_colours_and_gaps`. `tests/kit/test_plot_gallery.py`: `GalleryAt.test_every_chart_is_clean_at_every_size_and_scale` |
| P-CHT-21 | `tkkit/plot/line.py`: `LineChart._draw_marks()` keeps crowded canvas lines 1 px wide and draws them as one image with `raster.lines_photo` when numpy and Pillow are there | `tests/kit/test_plot_draw.py`: `Raster.test_without_pillow_tk_reads_the_image_itself`, and `BudgetsLargeDisplay`, the drawing budgets again at 2000 x 1100 and scale 1.25 |
| P-CHT-26 | `tkkit/plot/core.py`: `Chart.redraw()` only marks the chart, so any number of setters in one Tk pass cost one draw, and a change of text repaints the texts only | `tests/kit/test_plot_draw.py`: `Scheduling.test_many_requests_in_one_pass_are_one_draw`. `tests/kit/test_plot_layout.py`: `States.test_setting_a_title_keeps_the_marks` |
| P-TXT-4 | `tkkit/widgets/words.py`: `count()`, `labelled()`, `blank()`, `numeric_order()` | `tests/kit/test_widgets_words.py`: `CountTests.test_singular_plural_and_separators`, `BlankAndLabelTests.test_a_value_never_stands_alone_outside_its_box`, `NumericOrderTests.test_labels_that_are_numbers_sort_by_value` |
| P-TXT-5 | `tkkit/widgets/words.py`: `OnceNotes.say()`, `join_more()`. `tkkit/blocks/shell.py`: `AppShell.note_once()`. `tkkit/blocks/panels.py`: `fold_lines()` | `tests/kit/test_widgets_words.py`: `OnceNotesTests.test_a_note_of_a_whole_set_is_said_once`, `JoinMoreTests.test_longer_lists_say_how_many_more`. `tests/kit/test_blocks_shell.py`: `Messages.test_note_once_says_a_thing_once`. `tests/kit/test_blocks_panels.py`: `ContractTest.test_words` |
| P-NTC-2 | `tkkit/widgets/jobindicator.py`: `JobPopover` shows a failed job in its own row with a Details button, `show_details()` gives the traceback in a box that can be copied. `tkkit/runtime/jobs.py`: `JobManager.jobs()` lists ended jobs for 30 seconds. `tkkit/widgets/statusbar.py`: the next `StatusBar.set_message()` replaces the message | `tests/kit/test_widgets_jobindicator.py`: `JobPopoverTest.test_rows_say_the_state_and_offer_the_right_button`, `DetailsTest.test_details_of_a_job_take_its_error_and_name`. `tests/kit/test_runtime_jobs.py`: `ThreadJobTests.test_jobs_lists_active_and_recently_ended` |
| P-NTC-5 | `tkkit/widgets/toast.py`: `set_lifetimes()` | `tests/kit/test_widgets_toast.py`: `ToastTest.test_set_lifetimes_is_read_when_a_note_is_shown_and_can_be_restored` |
| P-DLG-1 | `tkkit/blocks/dialogs.py`: `dialog_geometry()` gives the whole geometry before the window exists, `Dialogs.open()` makes it withdrawn, places it, then shows it, with no update between | `tests/kit/test_blocks_dialogs.py`: `OrderTest.test_withdrawn_then_transient_then_placed_then_shown`, `DialogGeometryTest.test_any_boxes_give_a_dialog_inside_the_screen` |
| P-DLG-2 | `tkkit/runtime/background.py`: `make_background()` routes the frame-replacing calls through `_guard()`, `follow()` does it for every Toplevel. `tkkit/testing/harness.py`: `make_toplevel()` | `tests/kit/test_runtime_background.py`: `BackgroundRootTests.test_a_toplevel_that_follows_is_a_background_window`, `BackgroundRootTests.test_a_second_treatment_keeps_the_window_in_the_background`. `tests/kit/test_testing_harness.py`: `MakeRootTest.test_frame_changing_calls_keep_the_window_in_the_background` |
| P-DLG-3 | `tkkit/blocks/dialogs.py`: `Dialogs(test_mode=True)` and `answer_next()`. `tkkit/blocks/shell.py`: `AppShell` keeps the one service as `dialogs` | `tests/kit/test_blocks_dialogs.py`: `AsksTest.test_every_ask_returns_its_answer_and_opens_nothing`. `tests/kit/test_blocks_shell.py`: `DialogService.test_a_tab_asks_through_the_shell_and_no_window_is_made` |
| P-WIN-5 | `tkkit/testing/harness.py`: `premise()` makes one background root and reads its state back from the system. `checks/check.py`: `prove_watcher()` | `tests/kit/test_testing_harness.py`: `ProbeTest.test_the_premise_is_read_back_from_the_system`. `tests/kit/test_testing_check.py`: `TestsPartTest.test_the_watcher_is_proved_before_its_count_is_believed` |
| P-WIN-7 | `tkkit/widgets/virtualtable.py`: `VirtualTable.to_clipboard`. `tkkit/widgets/jobindicator.py`: `to_clipboard()`. Both are hooks a test replaces. `tkkit/testing/scans.py`: rule `test-clipboard` | `tests/kit/test_widgets_virtualtable.py`: `VariantTest.test_selectable_selects_copies_and_activates`. `tests/kit/test_widgets_jobindicator.py`: `DetailsTest.test_details_window_is_in_the_background_and_holds_the_text`. `tests/kit/test_testing_scans.py`: `RuleTest.test_each_rule_fires_on_its_sample_and_names_the_line` |
| P-WIN-8 | `tkkit/testing/scans.py`: rule `kill-pattern`. `tkkit/testing/runner.py`: `kill_tree()` ends a process tree by its pid | `tests/kit/test_testing_scans.py`: `EveryFileRuleTest.test_kills_by_name_in_every_form`. `tests/kit/test_testing_check.py`: `RunnerTest.test_a_child_that_does_not_end_is_ended_with_what_it_started` |
| P-WIN-9 | `tkkit/testing/watch.py`: `created()` and `alive(pid, made)`; `Watcher` takes a process into its tree only when it was made after the root and not before its parent; `_drop_reused()` takes out an id that names another program | `tests/kit/test_testing_watch.py`: `ProcessTest.test_alive_tells_a_process_from_a_later_one_with_its_id`, `ProcessTest.test_a_process_older_than_the_root_is_not_taken_into_the_tree`, `ProcessTest.test_an_id_given_to_another_program_brings_none_of_its_children` |
| P-WIN-10 | `tkkit/runtime/background.py`: `is_background()`, `mode_of()`. `tkkit/testing/harness.py`: `window_state()`, `HeadlessCase.assert_unseen()`, and `resize()` changes the size only | `tests/kit/test_runtime_background.py`: `BackgroundRootTests.test_a_test_root_is_a_background_window`. `tests/kit/test_testing_harness.py`: `MakeRootTest.test_a_root_is_never_visible_and_never_the_foreground` |
| P-CAP-3 | `tools/walk/walk.py`: `walk_once()` takes a capture only when the tab asked is shown, a probe widget is on the window and every value of `expect` was read back | `tests/kit/test_testing_walk.py`: `PreconditionTest.test_a_view_that_did_not_switch_is_an_error_and_takes_no_picture`, `PreconditionTest.test_a_state_given_as_a_function_that_says_no` |
| P-CAP-4 | `tools/walk/walk.py`: the step key `expect` and `check_expected()`. `tkkit/testing/report.py`: `_expected_table()` shows expected against got | `tests/kit/test_testing_walk.py`: `PreconditionTest.test_expected_values_are_read_back_before_the_capture` |
| P-CAP-5 | `tools/walk/walk.py`: `new_run_id()`; each run writes into a capture folder of its own, with size, dpi, step, tab and state in each file name | `tests/kit/test_testing_walk.py`: `CaptureTest.test_a_later_run_never_writes_over_the_pictures_of_an_earlier_one` |
| P-CAP-9 | `tkkit/plot/core.py`: `ChartLayout.grid`, the number of grid lines per axis. `tkkit/plot/rules.py`: rule `grid not at ticks` | `tests/kit/test_plot_layout.py`: `Ticks.test_a_small_parity_plot_keeps_its_grid`, which counts the canvas items. `tests/kit/test_plot_rules.py`: `Rules.test_grid_font_colours_and_gaps` |
| P-TIM-3 | `tkkit/testing/timing.py`: `_cpu_loaded_pct()` sets the quiet line from the number of CPUs, so one busy core reads as load; `is_loaded()`; `LoadSampler` reads other programs' share of the CPU during the measurement, so a burst between two quiet baselines is load. `tkkit/testing/watch.py`: `TreeCpu`, the test's own process tree, taken out of that reading. Which program it was is not there | `tests/kit/test_testing_timing.py`: `LoadTest.test_the_quiet_line_follows_the_number_of_cpus`, `LoadTest.test_what_counts_as_a_loaded_machine`, `LoadDuringTest.test_a_burst_between_two_quiet_baselines_is_load`, `LoadDuringTest.test_the_measurement_s_own_work_is_not_load`, `LoadDuringTest.test_one_late_sample_is_not_a_burst` |
| P-TIM-10 | `tkkit/testing/runner.py`: `RunLock`. `checks/check.py`: `main()` refuses to start beside another run (exit 2) unless `--beside` | `tests/kit/test_testing_check.py`: `LockTest.test_a_second_whole_check_is_refused_while_one_runs`, `LockTest.test_a_part_only_warns` |
| P-TIM-13 | `tkkit/testing/timing.py`: `median_of()` | `tests/kit/test_testing_timing.py`: `MeasureTest.test_median_of_measures_three_times_and_prints_every_sample` |
| P-TIM-14 | `tkkit/testing/scans.py`: rule `budget-last` | `tests/kit/test_testing_scans.py`: `TestRuleTest.test_a_budget_check_must_end_its_test` |
| P-TIM-16 | `tkkit/testing/timing.py`: `not_measured()` logs the verdict "not measured", skips, and fails under `STRICT`. `tkkit/testing/report.py`: `summarize()` counts it apart from met. An expected-failure line is not yet reported as not met | `tests/kit/test_testing_timing.py`: `MeasureTest.test_not_measured_is_a_skip_with_its_own_verdict_and_never_met`. `tests/kit/test_testing_report.py`: `PageTest.test_not_measured_is_amber_and_apart_from_met` |
| P-TIM-17 | `tkkit/runtime/stall.py`: `StallMonitor.timed_samples()` and `report(late_ms)` give the report of a chosen part of the ticks, say those outside the switches | `tests/kit/test_runtime_stall.py`: `FakeScheduleTests.test_reset_and_a_report_over_chosen_samples` |
| P-TIM-18 | `tkkit/testing/harness.py`: `StackSampler.describe()`, and the report of `TickSampler` holds `n` and `source`. `tools/walk/walk.py`: a step's stall carries its sample count and its monitor | `tests/kit/test_testing_harness.py`: `ProbeTest.test_readings_say_what_read_them_and_how_many_samples`. `tests/kit/test_testing_walk.py`: `PreconditionTest.test_a_step_says_what_read_its_stall_and_how_many_samples` |
| P-TIM-19 | `tkkit/testing/harness.py`: `StackSampler`; its `describe()` line says that a run with the sampler on does not judge a budget | `tests/kit/test_testing_harness.py`: `LoopTest.test_stack_sampler_names_where_the_thread_was`, `ProbeTest.test_readings_say_what_read_them_and_how_many_samples` |
| P-TIM-22 | `tkkit/testing/runner.py`: `print_child()` prints the seconds used against the limit, `RunLock` names another run on the project. A comparison of modification times with the run's start is not there | `tests/kit/test_testing_check.py`: `TestsPartTest.test_a_passing_suite_is_ok_and_leaves_its_numbers`, `TestsPartTest.test_a_suite_that_does_not_end_is_ended_and_said` |
| P-FIX-6 | `tools/synth/generate.py`: `extend_dataset()`. `tools/synth/make_dataset.py`: `--extend` | `tests/data/test_example_dataset.py`: `ExtendTest.test_a_folder_that_is_right_is_not_touched`, `ExtendTest.test_what_is_missing_is_added_and_the_rest_stays`, `ExtendTest.test_a_changed_file_stops_the_extension_before_anything_is_written` |
| P-FIX-11 | `tkkit/testing/harness.py`: `ScratchHome`; `HeadlessCase` gives each test a `home` of its own through `HOME_ENV` | `tests/kit/test_testing_harness.py`: `ScratchHomeTest.test_the_variables_point_at_a_fresh_folder_and_come_back`, `HeadlessCaseTest.test_the_case_has_a_home_of_its_own` |
| P-FIX-14 | `tools/synth/verify.py`: `map_keys()` | `tests/kit/test_testing_synth.py`: `MapKeysTest.test_one_error_names_everything_that_does_not_map`; `tests/data/test_example_dataset.py`: `MapGeneratedKeysTest.test_it_maps_a_generated_file_to_its_truth` |
| P-CLN-2 | `tkkit/blocks/shell.py`: `AppShell.close()` replaces every Tcl command tkinter registered, in `_drop_tcl_commands()`. `freeze_heap()` and the unfreeze at close exist, with no test of their own | `tests/kit/test_blocks_shell.py`: `Closing.test_close_leaves_no_after_no_command_no_interpreter` |
| P-CLN-3 | `tkkit/runtime/tkthread.py`: `keep()`, `release()`. `tkkit/testing/harness.py`: `close()` releases the interpreter on its own thread | `tests/kit/test_runtime_tkthread.py`: `KeepReleaseTests.test_release_on_another_thread_lets_nothing_go`. `tests/kit/test_testing_harness.py`: `CloseTest.test_the_interpreter_is_released_on_this_thread` |
| P-CLN-4 | `tkkit/testing/scans.py`: rule `shadow` | `tests/kit/test_testing_scans.py`: `ProductRuleTest.test_shadowed_internals` |
| P-CLN-5 | `tkkit/plot/core.py`: `Chart.image()` holds a photo for as long as its canvas item exists. For charts only: the kit has no thumbnail grid | `tests/kit/test_plot_draw.py`: `Raster.test_an_image_item_never_outlives_its_photo` |
| P-CLN-8 | `tkkit/testing/watch.py`: `Watcher.leftover()`. `tkkit/testing/runner.py`: `run_child()` names and ends what a child left running, `window_problems()` fails the run | `tests/kit/test_testing_check.py`: `RunnerTest.test_a_process_the_child_left_running_is_named_and_ended`. `tests/kit/test_testing_watch.py`: `ProcessTest.test_a_process_left_behind_is_named` |
| P-RUN-1 | `tkkit/testing/watch.py`: `background_env()` sets `PYTHONIOENCODING`. `tkkit/testing/runner.py`: `run_child()` reads the output as UTF-8 with bad bytes replaced | `tests/kit/test_testing_watch.py`: `DecisionTest.test_the_child_environment`. `tests/kit/test_testing_check.py`: `RunnerTest.test_a_child_s_output_is_read_as_utf8_and_bad_bytes_do_not_end_the_run` |
| P-RUN-4 | `tkkit/runtime/errors.py`: `record()`, `CallbackErrors`. `tkkit/testing/harness.py`: `HeadlessCase` fails a test whose root recorded an error. `tkkit/testing/watch.py`: `callback_lines()` for the check | `tests/kit/test_runtime_errors.py`: `RecorderTests.test_an_exception_in_a_binding_is_kept_with_the_callbacks_name`, `TeardownTests.test_a_window_test_fails_when_a_callback_raised`. `tests/kit/test_testing_harness.py`: `CallbackErrorTest.test_an_exception_inside_a_callback_fails_the_test_that_caused_it`. `tests/kit/test_testing_check.py`: `TestsPartTest.test_an_exception_inside_a_tk_callback_fails_the_run_although_its_test_passed` |
| P-WRK-5 | `tkkit/plot/rules.py`: `check_layout()` now also has the rules `title far from plot`, `grid not at ticks`, `font family`, `value colours shaded` and `marks touch` | `tests/kit/test_plot_rules.py`: `Rules.test_every_rule_is_exercised_here`, `Rules.test_a_real_chart_that_breaks_a_rule_is_caught` |

### C. Rules of the kit that the records qualify

- **"Hidden tabs cost nothing" (rule 6).** True for Python draws: a hidden tab only marks itself
  stale. A covered but mapped frame of 2,000 canvas items still pays 37 ms of Tk display, and the
  stack made the stall under jobs worse while it made the switch cheaper (P-TAB-2). As built, the
  kit offers both modes. A tab that sets `TabBase.park_when_hidden = True` is unmapped while hidden
  and mapped again when shown: it costs nothing while hidden, and the switch to it pays the mapping.
  `AppShell.park_hidden_tabs()` unmaps every tab under the shown one before a change of all tabs at
  once (a size factor, the theme), and each is mapped again when next shown. Held by
  `TabStack.test_parked_tab_is_unmapped_while_hidden` and `TabStack.test_park_hidden_tabs`. Not
  settled, by the words of `tkkit/blocks/tab.py` itself: which mode is right for a given tab. The
  stack stays the default. The 37 ms and the worse stall were measured in the application the kit
  came from, not in the kit, whose own measurement covers the switch only
  (`TabStack.test_switch_back_costs_less_than_a_notebook_pane`). The docstring ends: "Measure both
  the switch and the stall before choosing." Why a raise costs more there than a remap is still not
  established.
- **"A busy state is placed over its card" (rule 5) against "nothing lies over a plot" (rule 3).**
  Settled in the kit. Rule 5 now reads "busy never changes geometry". `Card.busy(where="head")`, the
  default, writes the words in the card's title line. A card without a title line shows a thin line
  placed in its own top padding, above the body, and keeps the words for `busy_text()` and the
  line's tooltip. So nothing lies over the body, which may hold a chart; `where="body"` is for a
  body that holds no chart and no table. A chart has `Chart.set_busy()` of its own: a line above the
  plot and a word in the title row. Held by
  `test_busy_on_a_card_without_a_title_never_lies_over_its_chart` (`tests/kit/test_widgets_card.py`)
  and `ChartPanelTest.test_a_real_chart_is_never_under_the_busy_words`
  (`tests/kit/test_blocks_panels.py`). The project's specification still said "Updating..." on the
  chart (P-CHT-5); the kit follows the decision, not that line.
- **"Columns are sized once" and "never `grid_remove` outside a slot" (rule 2).** The project's own
  code fitted columns after every fill and removed empty notes to win room on the short window
  (P-MOV-13, P-MOV-14). Reserved room and the smallest window pull against each other: where they
  disagree, the fold is decided by the window's size class alone, never by the data. As built, the
  scan rule `layout-insert` finds both faults, and `TabBase.on_size_class()` is the one place that
  folds a part of a tab, from the tab's height in real pixels.
- **"p99 under 50 ms, never over 100 ms" (rule 1).** Kept as the target, but a quiet reading over it
  fails only as an outlier against its own history (P-TIM-6). A check that fails on every miss held
  a merge. As built, `timing.judge_reading()` fails a quiet miss only beyond the median + 5 standard
  deviations of that measurement's own quiet readings.
- **"Every check leaves numbers" (rule 7).** Also for passing tests (P-TIM-8), and a stub or a skip
  is not a number (P-TIM-15, P-TIM-16). As built, `timing.budget_log()` writes every verdict, met
  ones too, and `timing.not_measured()` gives a stub a verdict of its own that is never counted as
  met.
