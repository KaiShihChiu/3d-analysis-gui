# Testing a tkinter application, unattended and unseen

How the checks are written and run. Read it with the first tab (stage 8) and whenever a check
fails in a way you do not understand.

Contents

1. What "a check" means here
2. The one command and its parts
3. The harness: windows nobody sees
4. The watcher
5. The three tests every product has
6. The layout probe
7. Timing verdicts
8. Source scans
9. Captures
10. Callback errors, leftovers and other things a green run can hide
11. Environment switches
11a. What the kit's own tests may read
12. The review by a second reader
13. When a check fails: what to do first

## 1. What "a check" means here

A check that needs a person watching, or that puts windows in front of the person working at
the machine, is not run; a check that is not run proves nothing. So every check:

- runs from one command, with no window visible and none taking the keyboard, ever;
- is bounded in time, and ends what it started;
- leaves numbers (a time, a count of pixels moved, a list of findings), not only "OK";
- says what it could not prove ("not shown", "not measured", "skipped because ...") apart from
  what it proved.

## 2. The one command and its parts

```
python checks/check.py                  tests + scans + walk (layout, charts, captures) + report
python checks/check.py --quick          tests with TKKIT_QUICK=1; the walk at its first size and dpi
python checks/check.py --only tests     one part: tests | layout | scans | walk
python checks/check.py --only layout    the walk without captures: geometry and chart rules
```

| part | does | prints |
|---|---|---|
| tests | `python -B -m unittest discover -v -s tests -t .` in a child process with the watcher and a time limit | the end of the run; every skip with its reason; every FAIL and ERROR block whole; every BUDGET line; windows seen; exceptions inside Tk callbacks; processes left running |
| scans | `tkkit.testing.scans` over the product, the tests and the tools | `file:line: [rule] message: the line` |
| walk | `tools/walk/walk.py` in a child process, watched the same way | every step; what moved; chart rules broken; identical captures |
| layout | the same walk without captures | |

Then `report/index.html` is written and its path printed (`walkthrough-report.md`).

Exit 0 only when every suite passed, no window was seen, no exception was raised inside a Tk
callback, no process was left, there is no scan finding, no widget moved, no chart rule is
broken and no timing is an outlier. A part with nothing to run says so and does not fail.

- The first line printed is the interpreter the children run on (path, Python version, Tk
  version). A suite that passed on another Python has proved nothing about 3.8.
- Two checks at once on one project spoil each other's timings: the command refuses to start
  (exit 2) while another runs, and names it. `--beside` runs anyway.
- Exit codes: 0 passed, 1 failed, 2 refused. Other options: `--root DIR`, `--timeout S`,
  `--report DIR`, `--python EXE`.
- Conventions come from the tree (`checks/check.py`, `load_config`): the product is every
  top-level package that is not tests, tools, checks, docs; `<package>/data` and `<package>/core`
  must not import tkinter. `checks/config.json` overrides: `product`, `tests`, `support`,
  `no_tk`, `allowed_imports`, `token_modules`, `python` (a run on another version fails),
  `test_seconds`, `walk_seconds`, `steps`, `report`, `parts`, `prove_watcher`.

One command per part, for a project built by several people or agents; each runs that part's
own suites and prints its duration and one summary line:

| command | suites |
|---|---|
| `python checks/data.py` | `tests/data` |
| `python checks/compute.py` | `tests/core` |
| `python checks/charts.py` | `tests/kit/test_plot_*.py`, `tests/ui/test_charts.py` |
| `python checks/interface.py` | `tests/kit` without the plot and testing files; `tests/ui` without `test_charts.py` |
| `python checks/test.py` | `tests/kit/test_testing_*.py`, `tests/e2e`, the scans and the walk |

- Every part prints a `timing:` line of its own: the verdicts of the suites it ran, counted. The
  kit's own tests are counted too: their budget helpers in `tests/kit` (`_a_helper.budget`,
  `_b_helper.check_budget`) write each verdict to the BUDGET log as well as to the screen, so
  `python checks/charts.py` shows the chart budgets it held and not "0 met". Their lines give
  the reading and its limit; the machine's load is in them only on a miss. They do not use the
  `LoadSampler` of section 7.
- The check scripts and the walk set `sys.dont_write_bytecode` before they import the kit: a run
  leaves no `__pycache__` in the tree, and a run never reads a compiled file older than its
  source.

Run long checks in the background and wait for the end; do not poll with sleeps.

## 3. The harness: windows nobody sees

A window hidden the usual way (withdrawn, or moved off the screen) is not painted, so a test of
it proves nothing about what is drawn. The harness makes roots that are mapped and painted but
shown nowhere: on Windows the frame is cloaked (the window manager composes it, nobody sees it,
no click reaches it), cannot be activated and has no taskbar button.

```python
from tkkit.testing import harness

class TableTabTest(harness.HeadlessCase):
    SIZE = (1280, 775)
    DPI = 96

    def test_loaded_rows(self):
        app = build_app(self.root)                    # self.root: a background root
        app.select("table")
        app.tab("table").test_action("load", folder=self.data)
        self.assertTrue(self.wait_for(lambda: app.is_idle(), 10))
        self.assertEqual(app.tab("table").test_state()["rows"], 600)
```

| call | what |
|---|---|
| `HeadlessCase` | `self.root` per test; fails at the end when the root was visible or in the foreground, or when an exception was raised inside a Tk callback; `self.home` is a scratch folder the application's settings variable points at |
| `make_root(size, dpi)` / `make_toplevel(master, size)` | a background window; `dpi=120` is 125 % |
| `pump(root, ms)` | run the event loop for that long, then return |
| `wait_for(root, predicate, timeout_s)` | pump until true or the time is up; returns whether |
| `resize(root, size)` | another window size, laid out |
| `close(root)` | destroy; no window and no `after` callback left |
| `idle_lateness(root, seconds)` | the Tk loop's lateness when nothing runs: the baseline of a timing |
| `TickSampler`, `StackSampler` | lateness per tick; where the Tk thread was when it was late |
| `ConfigureCounter` | how many `<Configure>` events a step caused (a relayout storm shows here) |

Rules for a window test

- Never `mainloop()`; never `time.sleep`; never `update()` in a bare loop without a bound. Pump
  and wait with a timeout.
- Never `deiconify`, `lift`, `focus_force`, `grab_set`, `-topmost`. A test that needs focus sets
  it inside the application (`widget.focus_set()`), which a background window allows.
- Never a screen grab; use `capture`.
- Drive the application through what it offers a test: `test_action`, the public methods of
  tabs and blocks, `event_generate` on a widget. Read through `test_state()`. A test that reads a
  private attribute breaks on the next refactoring and proves little.
- Use the dialog service's test mode: a queued answer instead of a modal window.
- One fresh root per test. State left in a shared root is how a suite passes alone and fails in
  the full run.

## 4. The watcher

Tests that promise to stay unseen are believed until somebody loses their typing to a test
window. The watcher does not believe: while a test process runs, it polls the desktop every
40 ms, and a window of that process, or of anything it started, that is visible on a screen or is
the foreground window is a violation, with its title and the time.

The check prints `[background] N window poll(s), M violation(s)` and fails on any violation. A
cloaked window, a window outside the virtual screen, a minimised window and a console are not
violations. On a platform other than Windows the watcher sees nothing and says so.

"0 windows seen" means nothing until the watcher has been seen to report one. So each check
first proves it: for about half a second it shows a probe window of 4 x 4 pixels, almost fully
transparent, at the bottom of the window stack, click-through and never activated, and requires
the watcher to report that one and neither a cloaked nor an off-screen one. The line reads
`watcher: OK, it reported the probe window on the screen and no other`. The probe takes no
focus and cannot be clicked; `"prove_watcher": false` in `checks/config.json` turns it off
(the report then says "not proved").

Three things that defeat a naive background window, which the harness handles and a hand-made
root does not:

- Tk replaces a toplevel's frame when `transient`, `resizable`, `overrideredirect` or
  `attributes` change on a mapped window: the cloak is lost and the content flashes at the
  screen's corner. Set them before the window is mapped.
- A `Toplevel` made by the application (a dialog, a popover, a tooltip) is a new window: it must
  follow its master into the background (`tkkit.runtime.background.follow`); the kit's dialogs,
  tooltips and popovers do.
- A child process that opens a console window. Start children with
  `harness.background_subprocess_kwargs()`.

The suite targets Python 3.8 (the interpreter of the product); on 3.12 three runner-format tests of
`test_testing_check.TestsPartTest` and nothing else fail, because the text of a failed test differs.

## 5. The three tests every product has

They exist from the first tab and grow with every tab.

`tests/ui/test_layout.py`: every tab, every state, both window sizes, both scales.

```python
class LayoutTest(harness.HeadlessCase):
    def test_table_tab_does_not_move(self):
        app = build_app(self.root)
        app.select("table")
        tab = app.tab("table")
        probe = LayoutProbe(self.root)
        for state in ("empty", "loading", "loaded", "extreme", "notice", "error"):
            tab.test_action("state", name=state)          # the tab puts itself into the state
            self.wait_for(app.is_idle, 10)
            probe.record(state, tab.probe_widgets())
            self.assertEqual(probe.overflow(tab.probe_widgets()), [], state)
        probe.assert_stable(self)
```

`tests/ui/test_charts.py`: `assert_clean(self, chart, name)` for every chart in every state its
tab can reach, at the smallest window and at both scales (`charts.md`).

`tests/ui/test_latency.py`: the stall of the Tk thread while the heaviest jobs run, the tab
switch, the press feedback, a table page, a chart draw, each judged by the timing rule below.

```python
def test_stall_while_jobs_run(self):
    app = build_app(self.root)
    before = harness.idle_lateness(self.root)
    load = timing.LoadSampler().start()                      # other programs, while it runs
    self.addCleanup(load.stop)
    app.monitor.start()
    app.tab("fit").test_action("run", preset="large")
    self.wait_for(app.is_idle, 120)
    report = app.monitor.stop()
    during = load.stop()
    after = harness.idle_lateness(self.root)
    ok = report["p99"] < 50.0 and report["max"] < 100.0      # the shell's monitor returns a dict
    timing.check_readings(self, ok, "stall while the fit runs", [before, after, during],
                          readings=[("ui.stall_fit.p99", report["p99"], 50.0),
                                    ("ui.stall_fit.max", report["max"], 100.0)])
```

The three baselines are the machine before, after and during the measurement (section 7).

Give every state a way in that a test can call (`test_action("state", name=...)` or the real
path with small data). The "extreme" state uses the longest names, the most series and the most
rows the limits allow; it is the state that finds the cut texts and the crowded rows.

## 6. The layout probe

`LayoutProbe` records the place and size of named widgets in each state and says which moved, by
how many pixels.

- `probe.record(state, widgets)`: `widgets` is `{name: widget}` from `probe_widgets()`. Per name
  it keeps the box in the window's pixels and whether the widget is mapped; for a table also
  its column widths; for a chart also `"<name>.plot"`, because a chart can keep its size and
  still move its plot.
- Column widths are read by `layout.column_widths(table)`: `{column: px}` for a table that names
  its columns (`VirtualTable.column_widths()`), a list for a `ttk.Treeview`, None for a widget
  that is no table. Two dicts are compared column by column over the columns both states have,
  and the difference names the column: `column widths changed: value 68 -> 128`. A column that
  came or went is content, as a row is.
- A table whose widths cannot be read raises `ProbeError` from `record`. Nothing is passed over:
  a probe that skips what it cannot read calls a layout stable that nobody measured. The walk
  turns it into an error of the step.
- `probe.assert_stable(testcase, allow=(...))`: every state equals the first. A difference is a
  move, a resize, a widget that appeared or disappeared, or a column width that changed.
- `allow` names (exact or patterns such as `"cards.*"`) are reported but do not fail. They are
  for content inside a fixed room that is replaced as a whole. Each allowed name needs its
  reason written beside it; an `allow` added to make a test pass is the defect being hidden.
- `probe.overflow(widgets)`: the children, among the named widgets and everything inside them,
  that end outside their parent (and are cut by it), each with by how many pixels. Overlays
  placed on purpose and the content of a scrolled canvas are left out.
- `probe.cut_texts(widgets)`: the labels and buttons whose text is not whole in the room they
  got, with the room needed and the room there. A text the application cut itself with an
  ellipsis is whole as far as Tk knows; this finds the ones Tk clips at a pixel.
- `probe.table(state)`, `probe.text()`: the same as a table for the report or a failure message.
- `layout.assert_rows_visible(testcase, table, at_least)`: fails when the table holds `at_least` rows
  or more and shows fewer of them (a table of fewer rows must show all). A table squeezed to no rows
  moves nothing and cuts no text, so the probe and the cut-text check pass it: use this for the main
  table of every tab, at the smallest and at the largest window.

What to name in `probe_widgets()`: every region of the tab's layout in `docs/spec/ui.md`, every
card, the control rows, the tables, the charts, the notice and progress slots. Name the
containers, not every label. A region that is not named is not protected.

## 7. Timing verdicts

A timing test on a shared machine is noisy. A rule that fails on every miss makes people loosen
budgets; a rule that never fails hides regressions. One rule judges every measured number:

| verdict | when | the test |
|---|---|---|
| met | within its budget, on a quiet machine | passes; the reading is recorded |
| not shown | a miss while the machine was loaded: before, after or during the measurement | skips; nothing recorded (fails under `TKKIT_STRICT=1`) |
| noted | a miss on a quiet machine, inside the median + 5 standard deviations of this measurement's own quiet readings, or with fewer than 5 of them | passes; printed, logged, recorded |
| outlier | a miss beyond that limit | fails; the reading is not recorded, so a lasting regression keeps failing |
| not measured | there is no number (a stub, a missing premise) | skips; counted apart, never as met |

```python
out, seconds, baselines = timing.timed(build, rows)
timing.check_budget(self, seconds, 1.0, "the table of 30,000 rows", baselines, key="table.build_30k")
```

- A **baseline** says how loaded the machine is: the whole machine's CPU use and the lateness of
  1 ms sleeps (`quiet_baseline()`, no window), or the lateness of an idle Tk loop
  (`harness.idle_lateness(root)`). Take one before and one after the measurement.
- Quiet before and quiet after say nothing of the seconds between. So there is a third baseline,
  **the load during**: `timing.LoadSampler` reads, from a thread, every quarter of a second, what
  other programs take of the CPU: the machine's use less that of the test process and of every
  process it started (a measurement on a process pool is not its own load).

  ```python
  with timing.LoadSampler() as load:
      work()
  baselines = [before, after, load.reading()]
  ```

  `start()` and `stop()` do the same by hand; `stop()` returns the reading, the same one however
  often it is asked. `timed(fn, *args)` returns `(result, seconds, baselines)` and
  `median_of(fn, *args)` returns `(result, median seconds, baselines, samples)`; in both the
  baselines are the three: `[before, after, during]`.
- What **not shown** means with a during-reading: a miss is not shown when any of the three is
  loaded. The during-reading is loaded when the worst half second of other programs' CPU use
  (the mean of two samples in a row) was over the quiet line, the same line the other baselines
  are held to. A measurement shorter than a tenth of a second gives no sample; the line then
  says "no sample", and that reading says nothing either way.
- Quiet readings are kept per machine in `.budget_history.json` at the project root (git-ignored;
  30 per key; the spread has a floor of 5 % of the median so a very steady measurement does not
  fail on a hair).
- Every verdict, met ones too, is printed by the check as a `BUDGET` line. A passing timing test
  leaves its numbers. The line as printed: the test, the verdict, what was measured, the reading
  and its budget, the two baselines, the load during:

  ```
  BUDGET tests.ui.test_latency.SwitchTest.test_a_tab_switch [met] the slowest tab to switch to,
  100,000 rows loaded: 7.79 ms (budget 50.0 ms); baseline CPU 11/4 % (quiet under 20.5), idle Tk
  loop lateness p95 6.1/6.1 ms; other programs during the measurement up to 6 % of the CPU
  (mean 5 %, 3 sample(s) in 738 ms)
  ```

  (one line; folded here). Durations are written by `timing.duration_text(seconds)`:
  milliseconds below one second ("0.42 ms", "13.1 ms", "250 ms"), seconds from there ("2.10 s").
  A budget of 16 ms reads "16.0 ms", not "0.016 s".
- `tkkit.testing.watch.TreeCpu` is what the sampler subtracts: the CPU seconds of a process and
  of every process it started.
- A budget check is the **last statement** of its test (the scan `budget-last` holds it): a
  not-shown verdict skips the test, and an assert after it would not run.
- Give each measurement a stable `key` (`"ui.switch.table"`), never one built from data.
- A measurement that is an outlier is investigated, not re-run until it passes. To accept a new
  level on purpose, remove its key from the history and say so in the lessons file.
- Measure three times and take the median (`median_of`) for anything under 100 ms.

## 8. Source scans

Some defects are in the code before they are on the screen. A scan finds each such line, every
run, in every state at once.

| rule | finds | applies to |
|---|---|---|
| `mainloop` | `mainloop()` outside the entry point | product |
| `update` | `widget.update()`: re-enters the event loop inside a callback and reorders events | product |
| `sleep` | `time.sleep` in a module that imports tkinter | product |
| `literal-px` | a literal pixel number or font size where a token belongs | product |
| `literal-color` | a literal colour where a token belongs | product |
| `layout-insert` | `grid_remove` / `grid_forget` / `pack_forget` outside a Slot; `fit_columns()` in a fill path | product |
| `canvas-text` | `create_text` in code that exposes no `layout()` or `test_state()` to check it | product |
| `shadow` | a tk/ttk subclass that sets an attribute or method named after a tkinter internal | product |
| `no-tk` | tkinter imported in a layer that must work without a display (`data/`, `core/`) | product |
| `font-family` | a named font ("TkDefaultFont") given as a family | product |
| `measure` | `font.measure(...)` outside the theme's cache | product |
| `test-window` | `Tk()` or `Toplevel()` made outside the harness | tests |
| `test-focus` | `deiconify`, `lift`, `focus_force`, `grab_set`, `-topmost` | tests |
| `test-mainloop` | `mainloop()` in a test | tests |
| `test-grab` | a screen grab instead of `capture` | tests |
| `test-clipboard` | reading the clipboard of the person at the machine | tests |
| `budget-last` | a budget check that is not the last statement of its test, or stands in a loop | tests |
| `syntax` | does not parse as Python 3.8 | all |
| `import` | a third-party import that is not allowed (`allowed_imports`, default numpy and PIL) | all |
| `main-guard` | a window, a process pool or `main()` started at module level outside `if __name__ == "__main__":` | all |
| `kill-pattern` | processes killed by a name or a pattern, not by a pid the code started | all |

Token definitions are not findings: files named `theme.py`, `style.py`, `tokens.py` (and
`palette.py` for colours), and product modules named in `token_modules`.

One line is silenced by a comment on it, or alone on the line above, that names the rule and
gives a reason:

```python
self.detail.grid_remove()    # tkkit: allow layout-insert - the dialog is rebuilt as a whole
```

An allow comment without a reason does not silence. Read every allow comment at review: each is
a place where the rule was judged not to apply, and the judgment may be wrong.

A new scan rule is worth writing when the same mistake has been made twice. It goes into
`tkkit/testing/scans.py` with a test of a flagged line, a clean line and an allowed line.

## 9. Captures

`capture(widget_or_root, path)` writes a PNG of a window nobody sees and returns its size, its
SHA-256, how many colours it holds and whether it is one flat colour.

- `same_images(paths)` groups byte-identical files. Three pictures of "three states" that are
  the same bytes mean the view never changed: the hashes catch what a glance at file names does
  not.
- A capture is evidence of this build: the walk writes each run into a folder of its own and
  never overwrites an earlier one.
- A window outside the screen is not painted: `capture` raises `CaptureUnavailable`, and a test
  skips with that reason.
- A capture taken right after a change can be the picture of the state before (about 2 % of
  reads, measured). `capture` waits for a compositor pass and reads until two reads agree; it
  costs about 70 ms per picture.
- Look at captures. Read at least one per tab and state after a change to its layout; a capture
  that nobody opened proves only that a file was written.

## 10. Callback errors, leftovers and other things a green run can hide

| what | how it hides | what holds it |
|---|---|---|
| an exception in a Tk callback | Tk prints it and goes on; the test passes | `HeadlessCase` fails on any; the shell's `errors()`; the check counts them |
| a skipped test | "OK (skipped=3)" reads as OK | the check prints every skip with its reason; `TKKIT_STRICT=1` allows none |
| a process left running | the suite ended | the runner names leftovers and ends them by pid |
| an `after` callback left on a destroyed widget | an error in a later, unrelated test | `harness.close` cancels and reports `pending_after` |
| a test that passes alone and fails in the suite | order, shared state, load | one fresh root per test; a scratch home per test; timing by verdict |
| a timing that was not measured | a stub returning 0 | `not_measured`, counted apart |
| a capture of the wrong view | the tab had not switched yet | the walk checks the shown tab and the expected values before capturing |
| a fixture regenerated under a running suite | half-written files | `make_dataset.py --extend`; `verify.py` |
| a suite run on another interpreter | passes on 3.12, fails on 3.8 | the first line of the check; the `syntax` scan |

## 11. Environment switches

| variable | effect |
|---|---|
| `TKKIT_BACKGROUND=1` | every window the kit makes is a background window (the check sets it for its children) |
| `TKKIT_QUICK=1` | tests skip their largest sizes (they say so); the walk runs its first size and dpi |
| `TKKIT_STRICT=1` | nothing may skip: a not-shown timing fails |
| `TKKIT_BUDGET_HISTORY` | another file for the quiet readings |
| `TKKIT_BUDGET_LOG` | where verdict lines are appended (the check sets it per run); `timing.budget_log()` writes them, the kit tests' own helpers through it |
| `TKKIT_HOME` | where the application keeps its settings; a test points it at a scratch folder |
| `TKKIT_CHECK_PID` | set by a running check for its children, so a check started inside a check's tests knows it is nested |

## 11a. What the kit's own tests may read

`tests/kit/` is the kit's. A project must be able to fill its `docs/`, change its data format and add tabs
without one of those tests failing. So a kit test builds its fixture itself or from a pristine copy kept
inside the kit, and never reads the project's live files:

- `test_testing_stage.py` (the stage gates) copies `tkkit/testing/fixtures/template_docs/` (the untouched
  template documents) into a temporary folder; the project's `docs/` can be filled to the last stage and
  the file stays green. Fill `docs/` in a scaffolded copy and run it to see.
- `test_testing_synth.py` holds the helpers of `tools/synth` that do not depend on the example's columns
  (`map_keys`, `read_table`, `is_missing`, `sha256`, `list_files`) on hand-written tiny files. The tests of the
  example's own dataset, truth, `verify` and `--extend` are `tests/data/test_example_dataset.py`: that file
  is the example's, to be rewritten or deleted with the generator (`stages.md`, "Replacing the example").
- A test that needs the project's own tree (the walk, the layout test) lives in `tests/ui/` or `tests/e2e/`.

## 12. The review by a second reader

Tests prove what somebody thought of. After a tab is built and the check is green, have a second
reader look: a person, or an agent started with `agents/reviewer.md` that has not seen the
builder's reasoning. Give it the report (`report/index.html` and its captures), the UI
specification and the code, and ask for findings with file and line, each tied to something
seen: a capture, a geometry row, a number.

What it looks for, in this order: a layout that moves between states; crowding at the smallest
window and at 125 %; text cut without an ellipsis or a tooltip; anything over a plot; a control
that does nothing visible within 50 ms; an empty or error state that does not say what to do;
states the walk never reaches; captures that do not show what their name says.

A finding becomes a failing test or a walk step first, then a fix. A finding fixed without a
check comes back.

## 13. When a check fails: what to do first

| it says | first |
|---|---|
| a window was seen | find which test (the watcher gives the title and the time); it made a root outside the harness, or changed `transient`/`attributes` on a mapped window |
| `<name> moved by (dx, dy)` | open the report's geometry table for that tab; the first state where it differs names what appeared; give that thing a slot (`layout-stability.md`) |
| a chart rule | `charts.md` section 11; usually a text added from outside the chart, or a cell smaller than `min_size()` |
| timing outlier | compare the BUDGET lines of the last runs; find what changed since the last met reading; a `StackSampler` says where the Tk thread was |
| timing not shown, repeatedly | the machine is busy: another suite, an indexer, a build. The line says when: the baselines before and after, and "other programs during the measurement up to N % of the CPU". Run the timing tests alone later; do not loosen the budget |
| an exception inside a Tk callback | the line names the callback; reproduce it with that tab's test alone |
| a process was left | a process pool not shut down on close, or a child started without the runner; the name is in the output |
| passes alone, fails in the suite | state shared through a module global, the theme's root, a settings file, or load; look for what the earlier test left |
| a scan finding | fix the line; allow it only with a reason that would convince the reviewer |
| nothing, and the window still looks wrong | the state is not in the walk or the region is not in `probe_widgets()`; add it, see it fail, then fix |
