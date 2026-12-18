# Latency: keeping the Tk thread free

tkinter has one thread for everything the user sees. While a callback runs, nothing paints and
no click is answered. "Low latency" therefore means one thing: no callback on the Tk thread runs
long, under any load, in any state.

## The budgets

Measured on the real machine with the simulated data at the real scale. A number measured on a
small table does not count.

| what | budget |
|---|---|
| Any single Tk-thread stall, at any time, with any jobs running | p99 under 50 ms, never over 100 ms |
| Window on screen after start | under 1.5 s (heavy imports happen after it) |
| A control showing that it was pressed | under 50 ms |
| Switching to a tab already built and shown before | first paint under 50 ms |
| The first show of a tab that was built but never shown | under 150 ms; measured 41-97 ms (next section) |
| Typing in a filter over 10,000 rows | no keystroke delayed over 50 ms; result within 200 ms |
| Table scrolling 1,000,000 rows | each repaint under 16 ms |
| Chart with 5,000 points: draw, and redraw on resize | under 100 ms |
| Chart with 200,000 points (raster) | under 150 ms on the Tk thread |
| Hover tooltip over a chart | under 30 ms after the pointer stops |

The budgets are the targets, written in `docs/spec/ui.md`. How a miss is judged is below; a
budget is never raised to pass a test.

The table's 16 ms is the time of `repaint()`, as the kit's own test measures it on a narrow
table. Tk's painting after the call and a full page of a wide table are not in it; what they
cost, and what the template's test holds, is in `modules.md` section 6.

## The loop

```
after(15) -> JobManager.poll(budget_ms=8) -> deliver finished results until the budget is used
```

- `submit(fn, ..., kind="thread")` for I/O and anything that releases the GIL; `kind="process"`
  for CPU work in Python (a picklable top-level function, plain data in and out).
- A process job has no progress and no cooperative cancel: a cancel drops its result and the
  worker runs to the end. Long work is cut into blocks: a thread job that plans, `jobs.map` over
  the blocks (progress per block; a cancel stops handing them out), one short process job at the
  end, all under one key (`modules.md` section 6).
- `key=`: the latest request for the same thing wins; the older job is cancelled and its result
  is dropped if it arrives. Every user action that can be repeated quickly (typing, picking in a
  combobox, dragging a slider) uses a key.
- `on_progress` at most a few times per second; the progress bar has its slot (rule 5).
- The done handler runs on the Tk thread: it must be short. A handler that refills a table and
  refits its columns was one of the measured sources of 40 ms gaps. Fill in slices; do not refit.
- Anything a callback must draw that takes longer than a frame is cut into slices over several
  `after` calls: rows of a table, thumbnails of a grid, small multiples.

## What was measured to cost time on the Tk thread

| cost | measured | what to do |
|---|---|---|
| Mapping a notebook pane again on a tab switch | about 0.47 ms per mapped descendant, every switch (Tk 8.6, Windows): 35 ms for a tab of 70 widgets, before any paint | the tab stack: tab frames are siblings raised in place (`AppShell`); a switch is a raise, about 4 ms |
| A mapped frame that is covered by another | still pays its full display: 37 ms for 2,000 canvas items against 0 when unmapped | a hidden tab does not draw (`mark_stale`, redraw on show); very heavy hidden canvases may be unmapped |
| Two layouts of one panel for one change | a panel laid out twice per data change doubled its stall | change all the texts of a panel, then let Tk lay out once; `TabBase.draw_turn()` gives one chart draw per Tk pass |
| Windows never destroyed in tests or dialogs | leaked windows keep their Tcl commands; the garbage collector then runs long and shows up as a 125 ms stall | `AppShell.close()` releases commands and after-callbacks; tests close every root (the harness asserts it) |
| A filter or a sort of a table done in the call | a filter reads about 2,800 cells a millisecond on names and whole numbers (4,400 on fractions), a sort takes 1,000 to 2,000 rows a millisecond (Python 3.8). A limit in rows let 19,999 rows of 34 columns, 680,000 cells, through to the Tk thread | `VirtualTable` decides by cells: up to `SYNC_CELLS` (10,000, about 4 ms; `sync_cells=` per table) in the call, more in a thread job while the old rows stay on screen |
| `font.measure` in a loop | measuring every cell or tick label on each draw | measure once per string and cache; the kit's ellipsis and ticks do |
| Canvas with many items | every item is hit-tested and redisplayed | above the raster threshold draw one image; virtualise tables (draw visible rows only) |
| Importing heavy packages at start | seconds before the window shows | import inside the job or after the first paint |
| `update()` inside a callback | re-enters the event loop; reorders events; hides stalls from the monitor | never in product code (a scan flags it); use `after` |

## The first show of a tab is dearer than the next switches

A trial reported that the first switch to a tab that draws 100,000 rows took about 120 ms (median 16 ms
alone). Checked on the template's four tabs (Python 3.8, Tk 8.6, 2048 x 1152 at 125 %, the machine
quiet: CPU 2 to 4 %, idle Tk lateness p95 8 to 9 ms), 100,000 rows loaded, each tab built long before
(`tab_build_ms` 9 to 24 ms), switched to for the first time:

| tab | first show | a later visit |
|---|---|---|
| Data (shown at the start) | 6 to 10 ms | 6 ms |
| Explore | 57 to 68 ms | 7 to 9 ms |
| Fit | 83 to 97 ms | 10 to 11 ms |
| Batch | 41 to 49 ms | 7 ms |

The same with 2,000 rows: the cost is not the rows. The Tk thread maps and lays out the whole tab for the
first time on that switch (a hidden tab is built in idle time but not mapped, rule 6) and draws it. So
yes: on a quiet machine the first show of a tab can go over the 50 ms of a switch, and it is on the Tk
thread. It was not fixed in the kit: mapping every tab in idle time would put 40 to 90 ms stalls into
the idle slots, against the stall budget. The honest state is two budgets: 50 ms for every switch to a
tab that was shown before (`SwitchTest`), 150 ms for the first show of a tab (`FirstShowTest`, key
`ui.tab_first_show`, measured 41 to 97 ms). A tab of your own that costs more on its first show gets a
lighter first draw (an empty state at once, the rows in a job); do not raise the number. A trial's 120 ms
is inside the 150 ms and of the same kind; its median of 16 ms is the later visits.

## Measuring

- `StallMonitor` schedules a tick every few ms and records how late each one is. Its report:
  p50, p95, p99, max, counts over 50 and 100 ms, and the worst ticks with their times. Run the
  application with `--stall-report` to get it for a session.
- A stall test drives the application the way a user would while real jobs run (a scan, a load,
  a search, redraws) and switches tabs throughout; it then judges the monitor's p99 and max.
- A probe before a fix: when a stall is found, sample the Tk thread's stack every few ms during
  the scenario (the testing reference has the probe) and read where the long ticks were. The
  fix goes where the probe points. Guessing produced fixes that changed nothing.
- Time outside Python is real too: a tick can be late with no Python frame running (Tk's own
  redisplay). Count widgets and canvas items mapped, not only Python time.

## Judging a reading (`tkkit.testing.timing.judge_reading`)

A timing test on a shared machine is noisy; a rule that fails on every miss makes people loosen
budgets, and a rule that never fails hides regressions. The verdicts:

| verdict | when | effect |
|---|---|---|
| met | value within the budget | recorded when the machine was quiet |
| not shown | a miss while the machine was loaded: a baseline before or after over the quiet line (CPU, or sleeps late), or other programs over that line during the measurement | the test skips; proves nothing either way |
| noted | a miss on a quiet machine, inside the median + 5 standard deviations of this measurement's own quiet readings (or fewer than 5 readings so far) | printed as a BUDGET line; the test passes |
| outlier | a miss beyond that limit | the test fails; not recorded, so a lasting regression keeps failing |

- Three baselines go with a reading: before, after and during. The one during is taken by
  `timing.LoadSampler`: other programs' share of the CPU while the measurement runs (the test
  process and what it started are left out), judged by its worst half second. A machine that
  was quiet before and after and busy between is "not shown", not a failure and not a pass.
  The BUDGET line prints all three (`testing.md` section 7).
- Readings are kept per machine in `.budget_history.json` (git-ignored), 30 per measurement.
- Each measured number has one stable key ("ui.stall_real_jobs.p99").
- After a change that is meant to be slower, delete that key from the history on purpose.
- Every check prints all verdicts, met ones too: a passing timing test leaves its numbers.
- Judge a stall on several quiet runs. One run missed in 4 of 13 quiet readings and passed in
  the rest; a single green run would have said nothing.

## Feeling fast

- Show the press at once: the busy word over the card, the button disabled, within the frame of
  the click. Then start the job.
- Keep the old content on screen, dimmed or with the busy word, until the new content is ready.
  Blanking a panel while it loads is a layout change and reads as a flicker.
- Debounce what follows typing or dragging (about 150 ms), and use a key so only the last runs.
- Never block for a result. A dialog that needs a computed value opens with its slot and fills.
