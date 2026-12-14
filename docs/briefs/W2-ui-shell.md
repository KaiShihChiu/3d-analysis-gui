# builder-ui W2-ui-shell: Build semlab.runtime and the application shell: jobs, window, shared widgets

Read, in this order: `docs/requirements.md`, `docs/spec/architecture.md` (section 2 is the job model
you implement), `docs/spec/contracts.md` section 4 (the public API of `semlab.runtime`) and its
conventions at the top, `docs/spec/ui.md` sections 1, 2, 9 and 10.

This run builds everything the six tabs stand on. The tabs themselves come in your next two runs, once
`semlab.data`, `semlab.ml` and `semlab.plot` exist (three other builders are writing them now, against
`contracts.md`). So in this run each tab is a placeholder frame that says what it will hold, built
lazily, and nothing under `semlab/ui/` may import `semlab.data`, `semlab.ml` or `semlab.plot` at module
level.

## What matters most

The owner's first requirement: every action is low latency, work is concurrent, and switching tabs
never affects other operations. That is decided here, in the job manager and in the habits the shell
sets, not later in the tabs. A stall of the Tk thread over 50 ms is a defect. Prove it with
`StallMonitor` in your own tests: start jobs that take seconds (thread jobs, process jobs, a process
map), switch tabs in a loop, and assert the lateness.

## Rules of the area

- `semlab/runtime/` imports no tkinter (your check fails on it) and nothing of `semlab.ui`,
  `semlab.data`, `semlab.ml`, `semlab.plot`. It must be testable without a display: `poll()` is called
  by the test.
- Windows starts worker processes with spawn: functions given to the process pool are module-level and
  picklable. `python -m semlab` already guards its entry (`semlab/__main__.py`, written by the main
  session: do not edit it; `semlab.ui.app.main(argv)` is what it calls). Call
  `multiprocessing.freeze_support()` first in `main`.
- The window is on screen before pandas, scipy or sklearn are imported: import them in a thread job
  after the first paint, and warm the process pool after that.
- Python 3.8 and the pinned packages; run with `.venv/Scripts/python.exe`.
- Tests are `unittest` under `tests/ui/` (a package: add `__init__.py`). Tests with a window create the
  real `App` or a `tk.Tk()`, drive it with `update()` and `after`, and destroy it.

## Items

1. `semlab/runtime/jobs.py`: `JobManager`, `JobHandle`, `JobContext`, `Cancelled` exactly as contracts
   section 4: thread jobs, process jobs, process maps, `poll` with its budget and coalesced progress,
   supersede by key, cancel, `subscribe`, `warm_up`, `shutdown`, errors that never get lost.
2. `semlab/runtime/stall.py`: `StallMonitor`.
3. Tests of the runtime without a display: order of callbacks, a superseded job calls nothing, a
   cancelled thread job stops at its next `check()`, a process map with a failing item in both
   `tolerate_errors` modes, `poll` honouring its budget, a callback that raises does not stop the loop,
   shutdown with jobs in flight.
4. `semlab/ui/theme.py` and `settings.py`: the restyled ttk theme of `ui.md` section 2, DPI scaling,
   the workspace settings file and `~/.semlab/app.json`.
5. `semlab/ui/state.py`: the shared context (SEM dataset, wafer, care area, TEM dataset, current die,
   current feature) and an event bus the tabs subscribe to; a hidden tab is marked stale, not redrawn.
6. `semlab/ui/widgets/`: `VirtualTable` (a million rows, sort, filter, selection, keyboard, copy),
   `SearchList`, `Segmented`, the splitter that remembers its place, toasts, the job popover.
7. `semlab/ui/app.py`: `main(argv)` with `--workspace` and `--stall-report`, the `App` window with menu,
   context bar, notebook with six lazily built placeholder tabs (Ctrl+1..6), status bar with the job
   indicator, the `after(15)` poll loop, clean shutdown.
8. A hidden developer command `python -m semlab --demo-jobs` that starts a few long fake jobs of each
   kind, so the status bar, the popover and cancel can be seen working.

## Done when

- `checks/builder-ui.py` passes (static scan and `tests/ui`).
- A test starts the `App`, runs 3 thread jobs, 1 process job and a process map of 20 items that each
  take a few seconds in total, switches round the six tabs 30 times meanwhile, and asserts with
  `StallMonitor` a p99 lateness under 50 ms and a maximum under 100 ms, and that no job was cancelled or
  restarted by a switch. It prints the report.
- A test scrolls a `VirtualTable` over 1,000,000 rows and prints the repaint time.
- The time from `main()` to the window being mapped is printed by a test and is under 1.5 s.
- Your playbook says how to verify the area, and your handoff says what the tabs will need from you
  that is not there yet.
