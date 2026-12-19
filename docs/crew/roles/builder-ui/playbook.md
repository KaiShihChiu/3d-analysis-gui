# crew-builder-ui playbook

Curated by the role, approved by the main. Keep it under 150 lines: only what every run needs at its start. Where a feature lives goes under the handoff's `## Discovered`, and the steward folds it into the role's feature skill.

## Area
- `semlab/runtime/`: the job system (thread jobs, process jobs, process maps, poll with a budget,
  supersede by key, cancel) and `StallMonitor`. No tkinter, nothing of `semlab.ui/data/ml/plot`.
- `semlab/ui/`: the application (`app.py` `main(argv)`, `App`), theme, settings, shared state and
  event bus, shared widgets, the six tabs. The owner's first requirement lives here: every action is
  low latency, work is concurrent, switching tabs never disturbs running work.
- `tests/ui/`: unittest only; tests with a window destroy it and shut the process pool down.

## How to verify
- The role check: `.venv/Scripts/python.exe checks/builder-ui.py` (static scan for Python 3.8 and
  allowed imports, no tkinter under runtime, then `unittest discover -s tests/ui -t .`). It prints
  only the last 25 lines; for every line run the suite into a log in the scratch folder:
  `.venv/Scripts/python.exe -B -m unittest discover -s tests/ui -t . -p "test*.py" > <scratch>/suite.log 2>&1`
  and grep `^(FAIL|ERROR):|skipped|^\[` from it.
- `SEMLAB_BUDGET_LOG=<scratch>/budgets.log` before the check: every `check_budget` verdict (met ones too, with
  its p99 / max) is appended there; the check's own log keeps 25 lines only.
- The measured budgets print as `[...]` lines: `[startup]` (main to mapped, under 1.5 s, no heavy
  module loaded at map), `[stall, 3 thread jobs + ...]` (p99 < 50 ms, max < 100 ms while switching
  tabs 180 times), `[VirtualTable 1,000,000 rows ...] repaint`, sort/filter stall, `[shutdown]`,
  `[poll budget]`.
- Timing tests take an idle Tk baseline before and after (`tests/ui/helpers.idle_lateness`). A missed
  budget fails on a quiet machine (idle p95 under 15 ms) and is skipped, naming the load, on a busy
  one. A skip is not proof: rerun when the machine is quiet (`Get-Counter '\Processor(_Total)\% Processor Time'`).
- Fast loops: `python -B -m unittest tests.ui.test_runtime_jobs` (no display, ~6 s);
  `tests.ui.test_app` (~15 s); `tests.ui.test_virtualtable` (~10 s).
- See the app: `python -m semlab --workspace <scratch>/ws --demo-jobs --stall-report` (set
  `SEMLAB_HOME=<scratch>/home` so `~/.semlab` is untouched); `--exit-when-mapped` prints startup time.
- Probe scripts that create an `App` or a pool must have `if __name__ == "__main__":` (Windows spawn
  re-runs the script in every worker) and run with `timeout 90`.

## Conventions
- Every callback of a job runs inside `JobManager.poll` on the Tk thread; the App calls it from
  `after(15)` with `budget_ms=8`. A worker never touches a widget.
- A view submits with a key `<tab>.<view>` (`TabBase.submit(..., view=...)`): the latest request wins,
  a superseded job calls nothing. Hiding a tab never cancels its jobs.
- Tabs subclass `semlab.ui.tabs.base.TabBase`; `TAB_SPECS[i].module` names the module holding
  `Tab`; it is imported when the tab is first built, never at startup.
- No module of `semlab/ui` imports `semlab.data/ml/plot`, numpy, pandas, scipy or sklearn at module
  level (`tests/ui/test_layering.py` enforces it): import inside functions or in tab modules.
- Settings: `app.settings` (workspace `settings.json`) and `app.app_settings` (`~/.semlab/app.json`),
  dotted keys; changes are saved by a debounced thread job, synchronously only at exit.
- Context: `app.state.set(...)` publishes one `"context"` event; changing `sem_dataset` resets wafer,
  care area, die, feature unless given together.
- Process functions are module-level in `semlab.data`/`semlab.ml` (`semlab.runtime.demo` for fakes).
- D-49: a csv or wafer is named for the reader only through `project.wafer_label` / `csv_label` (never "%s / %s");
  a tab that shows names keeps the keys and names them again in `relabel()` (the bus's "labels" event), no job on data.
- Widget attributes must not shadow tkinter internals: never name an attribute `_options`, `state`,
  `_w`, `_name`, `tk`, `children`, `master` on a widget subclass.

## Gotchas
- GIL: the Tk thread re-takes the GIL around every Tcl call. A worker thread running Python code with
  the default switch interval (5 ms, about 15 ms on Windows) makes timers 100-200 ms late. `App` sets
  `sys.setswitchinterval(0.0005)` (Windows rounds the wait to 0 ms) and restores it on close.
- Never put `time.sleep(0)` "yields" in worker loops: the worker re-takes the GIL, CPython counts a
  switch and the Tk thread starves worse.
- `time.sleep(0.002)` on Windows sleeps about 15 ms; spin on `perf_counter` in timing tests.
- `ttk` progressbar timers carry a Tcl list as script: cancel pending afters with
  `tk.call("after", "cancel", id)`, not `after_cancel`.
- ctypes on Win64: declare `restype = HANDLE` for `GetCurrentProcess` (`runtime.jobs.win_kernel32()`),
  or the handle is truncated and the call fails silently.
- Python 3.8 `ProcessPoolExecutor`: terminating busy workers after `shutdown(wait=False)` crashes its
  management thread; terminate first, drop cancelled work items first (InvalidStateError).
- Never read or write the system clipboard in a test (other programs change it); replace
  `table._to_clipboard`.
- Other roles run heavy tests on the same machine: timing numbers vary 3-5x with load. The idle Tk
  baseline can look quiet while other programs hold the CPU at 45-70 %: `idle_lateness` also reports
  `cpu_pct`, and `check_budget` says "budget not shown" over `tests/_timing.py`'s CPU_LOADED_PCT (20.5 %
  on 16 CPUs; helpers reads it from there, never sets its own) or an idle Tk p95 over 15 ms.
- A scrolled column whose canvas item has a set height gets no <Configure> when a part opens inside it:
  bind the cards' <Configure> to the fit (model.py `_fit_setup`), or the grid squeezes a list to its header.
- An off-screen Tk window does not leave its widgets' pixels (Windows clips the paint to the screen):
  `background.capture` (PrintWindow) gives black for the App; only a plain Label came out.
- Every Tcl call costs up to one GIL switch interval while a thread job runs Python: a widget that
  rebuilds 300 canvas items on resize stalls 50 ms during an alignment search (rebuild incrementally).
- D-24: every section is `semlab.ui.widgets.card.Card` (body / head / actions / paint). Under a Card
  a ttk Frame, Label, Checkbutton, Radiobutton without a style turns white through the option
  database; an explicit grey style (Muted/Error/Title.TLabel) needs `card.paint(widget)` after a
  dynamic rebuild. `option_add("*Font")` overrides a style's font: pass `font=` on the widget.
- ttk buttons have an 11-character minimum width: `width=-4` (or 0) keeps a 1280 column narrow.
- D-55: a layout does not move with the data. A text that follows the data is a `widgets/cutlabel.CutLabel` (fixed
  lines, cut after a whole word, the whole in its tooltip) that stays gridded when empty; a table's widths come
  from its build (`fit_headers`, `keep_filled`), never from a fill. `tests/ui/test_layout_stable` asserts it per
  tab, state and size: a new widget that moves goes into `layout_geometry.FIXED` and is fixed, not excepted.
- The 1280x775 window is short: room for a note goes into a card's title line or beside a heading, not a new row.
- `theme.px(n)` scales with the display: at the owner's 125 % a `px(800)` height threshold is 1000 real
  px, more than the 2048x1100 window's tab (about 915). Set fold thresholds from the walk's real tab
  heights (about 590 at 1280x775, 915 at 2048x1100), not from the window size.
- qa's e2e walks run at this machine's 125 % at both window sizes: "1280x775" in a qa log is 1280x775 at
  125 %, the tightest case. Walk room fixes at 1280x775/96, 1280x775/120 and 2048x1152/120 dpi.
- A chart's caption gives way first when its plot would not fit (`shown.left_out`); a line under the chart
  that wraps, or a title that repeats the card's head, takes that room: fold them, keep the caption.
- A tab that reads the store at build calls `self.app.when_ready(self.act_reload)`, never `act_reload()`
  alone: a tab built before the project opened (a reopened workspace) listed nothing and no event came.
- Cancelling a `TabBase.debounce` timer by hand must `self.app.release(self.key(name))` too, or
  `wait_idle` waits for it forever.
- `App(test_mode=True)` drives the tabs: `wait_idle()`, `set_context(sem_dataset="LOT01_grid", ...)`,
  `tab(n).test_state()/test_action()`; fixtures `tests/ui/fixtures.make_project(folder)` / `by_dataset(folder)`
  (generated once per process, copied).
- E-503: tests/ui must stay under 450 s (check limit 900). A test waits with `helpers.settle(app)` /
  `wait_charts(app)` (the charts' resize timers and `wait_idle`), never a fixed sleep loop; a class that does not
  test registering starts from `fixtures.workspace_copy(key, ws, build)`. Time a change with a per-class timer (a TestResult hook writing seconds per class and the machine's CPU) before and after.
- A chart drawn in `on_show`'s first slice is still 1x1: it renders at its requested size, then again on
  `<Configure>` (Model: 74 ms). Wait until it has a size (`model._page_unsized`, `features._map_part`);
  a debounced draw also checks `self.visible`, or it paints beside the next tab's switch.
- A probe that times a load starts its clock at `App(...)`: the workspace settings restore the context and
  the shown tab loads its table while the project opens (a clock started after `wait_idle` read 0.1 s).
- `root.geometry("1280x775")` sizes the client; the menu bar comes on top, so a capture is 1280x800. A capture
  775 tall is a 750 px client (W6: the Positions chart read "Too small" there only).
- A widget whose size flips during a reload ("Updating..." packed in a card head, a readiness line of three lines
  that reads one line while the facts load) re-lays the whole column out twice per context change, 40-70 ms
  each: place busy words, hold a line's height until the new words come (`card._place_busy`, `model._hold_ready`).
- A closed App stays alive through the Tcl commands tkinter registered (CallWrappers, held from C) and through
  test classes that keep `cls.app` / `cls.tab`: the heap grows and every full GC gets longer (190 ms by the
  suite's end). `App.close` replaces the commands; a test's tearDownClass sets its attributes to None.
- Stall gaps with 0 ms of Python are Tk's native switch paint (about 0.4 ms per widget); trace them with
  the scratch `probe_gaps.py` pattern (CallWrapper, `JobManager._call`, `Chart.redraw`) before changing code.
- A mixin (`LinesMixin` of PlacePage) shares one namespace with the page: grep the whole class for an attribute
  name before adding one (`check_var` was the Proof page's), and never redraw from stale `self.data` in a reset
  (`_apply_structure(redraw=False)`: the old site's profiles had set the new care area's turn).
- The Place bar's first line at 1280 x 775 / 125 % is full: `csv_label` is the flexible part (chars=2); the layout
  test counts a label cut when its request exceeds its width, so a label that must stay whole needs room elsewhere.
- A probe that starts an App needs `if __name__ == "__main__":` (the process pool re-imports `__main__`).
- A chart's PNG: `chart.render_image(2)` on the Tk thread (about 21 ms, a LineChart in an unmapped Frame, 1200 x 400),
  `img.save(path, "PNG")` (about 200 ms) in a thread job (`profile_save.save_png`); `export_png` does both on the Tk thread
  (48-57 ms). One chart per Tk pass, the next step chained by `tab.debounce`, not called inside the `draw_turn` fn
  (`drawn_at` is set after fn returns, so a chain inside it runs in the same pass).
- The wide Place tab's side column is a fixed `SIDE_WIDE_MIN` (a pane takes what it is given): a pane's row that asks more is
  clipped, not widened (the Strip spinbox was half cut). `ProfileSaveTest.whole_in_pane` asserts it per control and size.
  `SIDE_WIDE_MIN` stays 415 (519 px at 125 %): D-59's 1100 px image at 1920x1080 (`test_imgfeat` test_4) leaves 17 px; make the row fit.
- The Refine pane's first row has about 200 px for `best_label` at 1920 x 1080: its text is short ("peak top (default)");
  the whole sentence goes into a tip and the files.

## Rules I always follow
- rewrite handoff.md every run; claim nothing without an artifact
- a Tk-thread stall over 50 ms is a defect: measure new work with `StallMonitor` under real jobs
- leave no window, mainloop or worker process running at hand-back (check `Win32_Process` for
  `spawn_main` and my probe names)
- D-18: no test, probe or bench window is ever visible or foreground: every test root goes through
  `tests/ui/helpers.background_root` (semlab.ui.background.make_background), every App under test is
  `App(test_mode=True)`, every `python -m semlab` child gets `background_subprocess_kwargs()`
  (SEMLAB_BACKGROUND=1 + SW_SHOWNOACTIVATE); every Toplevel goes through `background.follow`;
  never focus_force, lift, -topmost, grab_set, nor ImageGrab of the screen
- kill only by the process tree of a PID I started, never by a command-line pattern
