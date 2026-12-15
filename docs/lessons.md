# Lessons (archive)

Dated entries appended by distill's hooks and sweeps. Each has What, Why, How to apply and Rule.
A lesson whose Rule is `unclaimed` fails `check-lessons` until a rule in `lessons.md` claims it.
Do not renumber; `L-n` ids are referenced from the index.

## L-1 — 2026-12-14 — [crew-builder-ml] A test expected the two true columns at the top of the |r| ran
- What: [crew-builder-ml] A test expected the two true columns at the top of the |r| ranking, but a 0.99 near-duplicate of one ranks with it => rule: tests on ranking or 'none' selection expect near-duplicates; only pruned methods (auto, forward) exclude them.
- Why: the wide fixtures carry near-copies of the true columns on purpose; a plain |r| ranking (and `none`) has no pruning, so a 0.99 copy ranks beside its original and a top-2 assertion is wrong, not the code
- How to apply: in tests/ml, assert that the true columns are in the top k plus their known near-duplicates for `none` and ranking; assert exclusion only for `auto` and `forward`
- Rule: Tests on a ranking or on the none selection expect near-duplicates of a true column; only pruned methods (auto, forward) exclude them
- Source: handoff-rule of run 20261214-204507-253e1c#4db8c590ee

## L-2 — 2026-12-14 — [crew-builder-data] The contract's per-axis 2 % tolerance split a one-column gro
- What: [crew-builder-data] The contract's per-axis 2 % tolerance split a one-column group into a cluster per point, which only showed up once group B and C got their own test => rule: test position_grid on every location-group shape of the fixtures (grid, single column, single point), not only the main grid
- Why: a tolerance relative to an axis span degenerates when a group has one column or one point (span near 0), so a rule correct for the main grid splits the small shapes; only a per-shape test shows it
- How to apply: list every location-group shape in the fixtures (grid, single column, single point, the 600-line) and compute the contract's statistic on each in a short numpy study before writing `position_grid`-like code; keep one test per shape
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-204501-ea2e2e#5b17eb9953

## L-3 — 2026-12-14 — [crew-builder-data] A search over offsets that allowed two-position overlaps ran
- What: [crew-builder-data] A search over offsets that allowed two-position overlaps ranked a spurious reversed +4 candidate first, because centred two-point correlations are +-1 => rule: for any scored search, add a test where a degenerate candidate could win and check it is excluded
- Why: a correlation over two centred points is always +-1, so any candidate with tiny overlap wins a max-score search; the search looked right on every honest case
- How to apply: give every scored search a minimum overlap (`MIN_OVERLAP = 3` in `semlab/data/align.py`), a test where only a degenerate or chance candidate could win, and a chance level for the number of candidates (see L-29)
- Rule: Every scored search gets a test in which a degenerate or chance candidate could win, and reports its best score against the chance level for the number of candidates tried
- Source: handoff-rule of run 20261214-204501-ea2e2e#bab2b27252

## L-4 — 2026-12-14 — [crew-builder-plot] A sparse RGBA PhotoImage took 1.2 s to create in Tk while th
- What: [crew-builder-plot] A sparse RGBA PhotoImage took 1.2 s to create in Tk while the opaque RGB one took 1.3 ms => rule: rasters shown on a canvas are opaque RGB with the background painted in.
- Why: Tk's PhotoImage handles transparency per pixel on Windows, which is three orders of magnitude slower than an opaque put
- How to apply: in `semlab/plot/core.py` `rasterize_points` and any new raster, paint the chart background into the array and hand Tk an RGB image
- Rule: Rasters shown on a Tk canvas are opaque RGB with the background painted in, never sparse RGBA
- Source: handoff-rule of run 20261214-204514-881727#6dfabf32e9

## L-5 — 2026-12-14 — [crew-builder-plot] Draw times measured on a withdrawn root skip the paint; 3,90
- What: [crew-builder-plot] Draw times measured on a withdrawn root skip the paint; 3,900 ovals were 19 ms withdrawn and 360 ms on screen => rule: time drawing with the window mapped (off screen at -4000,-4000 in tests), never withdrawn.
- Why: Tk does not paint a withdrawn window, so its draw time leaves out the cost the user sees (19 ms vs 360 ms). The off-screen remedy (E-13) was later found wrong for pixels: Windows paints only what lies on a screen, so captures of an off-screen window are black (E-52, D-18); a cloaked window inside the screen is painted, captured with real pixels, and never seen
- How to apply: timing and capture tests in tests/plot make their root through `semlab.ui.background` (tests/ui/helpers.py `background_root`, cloaked inside the screen after W3-ui-cloak) and pump idle tasks before reading the clock; never `withdraw()` the measured window and never place it at -4000,-4000 (amended 2026-12-14 for D-18, E-70)
- Rule: Time and capture drawing in a mapped, cloaked background window inside the screen (semlab.ui.background), never withdrawn and never off screen
- Source: handoff-rule of run 20261214-204514-881727#ece09aba17

## L-6 — 2026-12-14 — [crew-builder-plot] The PNGs showed one-tick axes, a hidden band and overlapping
- What: [crew-builder-plot] The PNGs showed one-tick axes, a hidden band and overlapping labels that all tests had passed => rule: after any drawing change, export the gallery and look at every PNG before hand-back.
- Why: tests check numbers (tick lists, item counts), not what a reader sees; axes with one tick, a band under another layer and colliding labels all passed
- How to apply: run `semlab/plot/gallery.py` `export_all` (both the small and the scale page) and open every PNG with Read before hand-back; name in the handoff which PNGs were looked at
- Rule: After any drawing change, export the gallery and look at every PNG before hand-back
- Source: handoff-rule of run 20261214-204514-881727#8f0b64bc79

## L-7 — 2026-12-14 — [crew-builder-data] The contract's gap rule looked right on paper but its 4x thr
- What: [crew-builder-data] The contract's gap rule looked right on paper but its 4x threshold missed the pooled 600-line, whose real jitter/spacing ratio is about 2.6. A 20-line numpy study of the sorted gaps showed it before any code => rule: before implementing a statistical threshold from the contract, measure the statistic on the real-scale fixture and quote the numbers
- Why: contract thresholds are written before data exists; the 4x gap ratio fitted the small grids but the pooled 600-line has a jitter/spacing ratio of about 2.6, and a 20-line study found it in minutes where a built feature would have failed later
- How to apply: before coding any ratio, tolerance or cut-off from docs/spec, generate the real preset (D-8, D-13), compute the statistic on every shape the contract lists, quote the numbers in the handoff, and send a contract change to the main when it does not hold
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-210806-13446d#8ddb64c521

## L-8 — 2026-12-14 — [crew-builder-data] 600 vs 600 with every partial offset took 1.95 s against a 2
- What: [crew-builder-data] 600 vs 600 with every partial offset took 1.95 s against a 2 s budget while other agents loaded the machine; strided views instead of fancy-index gathers brought it to 0.57 s => rule: keep at least a 2x margin under every timing budget, because the check runs beside other agents
- Why: up to five roles run at once (D-11), so the same code takes two to ten times longer while another suite runs; a budget met with no margin fails on the next loaded run, and one met only on a loaded machine is not a measurement
- How to apply: take an idle baseline first (tests/ui/helpers.py `check_budget`: fail on a quiet machine, skip under load), claim a budget only from a quiet run, and keep the measured time at or under half the budget
- Rule: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Source: handoff-rule of run 20261214-210806-13446d#e857e94416

## L-9 — 2026-12-14 — [crew-builder-ui] I named a ttk subclass attribute `_options` and another `state
- What: [crew-builder-ui] I named a ttk subclass attribute `_options` and another `state`, which broke tkinter's own methods => rule: never name a widget-subclass attribute after a tkinter internal (`_options`, `state`, `_w`, `_name`, `tk`, `children`, `master`).
- Why: tkinter's widget classes keep their own state in plain attributes and methods with these names; shadowing one breaks configure or state() far from the line that did it
- How to apply: prefix a widget subclass's own attributes with the class's purpose (`_sl_options`, `_view_state`), and grep a new subclass for the listed names
- Rule: Never name a widget-subclass attribute after a tkinter internal (_options, state, _w, _name, tk, children, master)
- Source: handoff-rule of run 20261214-204521-b54e61#83552b075f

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

## L-12 — 2026-12-14 — [crew-builder-ui] A probe script without `if __name__ == "__main__":` re-ran the
- What: [crew-builder-ui] A probe script without `if __name__ == "__main__":` re-ran the App in every spawned pool worker and hung => rule: every script that can start the pool has a main guard and runs under `timeout`.
- Why: Windows spawns pool workers by re-importing the main module, so an unguarded probe starts the App again in every worker and the process hangs with no output, holding CPU other roles need
- How to apply: every probe in the scratch folder and every test entry point that can reach `semlab/runtime/jobs.py` has `if __name__ == "__main__":`, runs as `timeout 120 python ...`, and sets the BLAS thread variables to 1 (see L-25)
- Rule: Every probe or test that can start a process pool or heavy BLAS work has a main guard, sets OPENBLAS_NUM_THREADS=1 (and OMP/MKL) for small-matrix work and runs under `timeout`; no np.linalg call per small matrix in a hot loop
- Source: handoff-rule of run 20261214-204521-b54e61#4929839368

## L-13 — 2026-12-14 — [crew-builder-ui] `after_cancel` raised `TypeError` on Tk's own progressbar time
- What: [crew-builder-ui] `after_cancel` raised `TypeError` on Tk's own progressbar timer, so `close()` stopped before `destroy()` => rule: cancel pending afters at the Tcl level, and run every step of a close in its own try.
- Why: Tk's own timers (a ttk progressbar's) carry a Tcl list as their script, which `after_cancel` cannot take, and one exception in a close sequence skipped `destroy()` and left the process alive
- How to apply: `semlab/ui/app.py` `_cancel_pending_afters` cancels through `after info` at the Tcl level; each step of `close` sits in its own try, so a later step still runs
- Rule: Cancel pending afters at the Tcl level, and run every step of a close in its own try
- Source: handoff-rule of run 20261214-204521-b54e61#b51c9ff621

## L-14 — 2026-12-14 — [crew-builder-ui] ctypes truncated the `GetCurrentProcess()` handle, and `SetPri
- What: [crew-builder-ui] ctypes truncated the `GetCurrentProcess()` handle, and `SetPriorityClass` failed silently until a test read the priority back => rule: declare `restype`/`argtypes` for every handle call, and test a side effect by reading it back.
- Why: ctypes assumes a C int return, so a 64-bit pseudo-handle was truncated and the Win32 call failed without raising; only reading the priority back showed it
- How to apply: go through `semlab/runtime/jobs.py` `win_kernel32()` for typed calls; a test of any OS side effect reads the state back (GetPriorityClass) instead of trusting the return
- Rule: Declare restype/argtypes for every ctypes handle call, and test a side effect by reading it back
- Source: handoff-rule of run 20261214-204521-b54e61#99edc57fa7

## L-15 — 2026-12-14 — [crew-builder-ui] A test read the system clipboard and got another program's tex
- What: [crew-builder-ui] A test read the system clipboard and got another program's text => rule: tests never touch the user's clipboard; they replace the widget's clipboard hook.
- Why: the clipboard is shared with the user's other programs, so a test that reads it is flaky and one that writes it overwrites the owner's data
- How to apply: copy actions in `semlab/ui/widgets/` go through a replaceable method (`VirtualTable._to_clipboard`, text from `rows_as_tsv`); tests set it to a list's `append` and assert on the captured text (tests/ui/test_virtualtable.py)
- Rule: Tests never touch the user's clipboard; they replace the widget's clipboard hook
- Source: handoff-rule of run 20261214-204521-b54e61#6c1ae122b4

## L-16 — 2026-12-14 — [crew-builder-ui] Other roles' tests drove the machine to 100 % CPU and my timin
- What: [crew-builder-ui] Other roles' tests drove the machine to 100 % CPU and my timing tests failed for that reason alone => rule: timing tests take an idle baseline and skip under load, and I claim a budget only from a run with a quiet baseline.
- Why: a timing test failing under another role's load says nothing about the code; repeated it trains everyone to ignore red timing tests
- How to apply: use tests/ui/helpers.py `check_budget` (fail on a quiet machine, skip under load) in every role's timing tests; same rule as L-8 and L-21
- Rule: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Source: handoff-rule of run 20261214-204521-b54e61#d2db29fcb5

## L-17 — 2026-12-14 — [crew-qa] At first, 2-cell columns scored a pooled R2 of 0.73 although row 1 was
- What: [crew-qa] At first, 2-cell columns scored a pooled R2 of 0.73 although row 1 was "independent", which would have broken D2 => rule: score every series kind the contract lists (rows, 2-cell columns, every offset and direction) in the numpy check before calling a fixture right.
- Why: a fixture checked only on rows looked right while 2-cell columns of an "independent" row still scored 0.73 pooled; a check that skips a series kind the contract lists cannot vouch for the fixture
- How to apply: tools/synth/verify.py `candidates` covers rows, 2-cell columns, every offset and both directions; extend it with any new series kind before regenerating fixtures
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-204528-650ec4#06b2644065

## L-18 — 2026-12-14 — [crew-qa] A noiseless shape can be nearly ambiguous for a shorter window (tem_sh
- What: [crew-qa] A noiseless shape can be nearly ambiguous for a shorter window (tem_short, reversed r2 0.95) => rule: compute the noiseless worst wrong-window r2 of a designed profile for every TEM length used.
- Why: a profile unambiguous over its full length can match a reversed or shifted window when cut short (tem_short reversed r2 0.95, margin 0.07), so the fixture tests ambiguity it was not meant to test
- How to apply: for each designed profile and each TEM length in tools/synth/generate.py, compute the noiseless worst wrong-window r2 and keep it well under the true one (E-25 proposes a profile at 0.20)
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-204528-650ec4#78b81e14aa

## L-19 — 2026-12-14 — [crew-qa] The bash guard refused a command whose output path was `$S/...` (the v
- What: [crew-qa] The bash guard refused a command whose output path was `$S/...` (the variable is not expanded) => rule: write scratch paths literally, or put loops in a script in the scratch folder.
- Why: the bash guard checks the literal command text, so it cannot see where `$S/...` points and refuses it; the whole call is lost
- How to apply: write scratch paths in full in Bash calls, or Write a script to the scratch folder and run it alone (same rule as L-27)
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261214-204528-650ec4#4bb4bb9fc4

## L-20 — 2026-12-14 — [crew-qa] The test prints were block-buffered and landed after unittest's summar
- What: [crew-qa] The test prints were block-buffered and landed after unittest's summary, so the check's 25-line tail hid "Ran N ... skipped" => rule: line-buffer stdout in the e2e support module.
- Why: piped stdout is block-buffered, so prints arrive after unittest's own stderr summary and a check that shows only the tail hides the run and skip counts
- How to apply: tests/e2e/_support.py reconfigures stdout to line buffering; any new test support module that prints does the same
- Rule: Line-buffer stdout in test support modules, so a check's tail shows the unittest summary
- Source: handoff-rule of run 20261214-204528-650ec4#259db20009

## L-21 — 2026-12-14 — [crew-qa] A qa.py run timed out at 540 s while builder-ml was rewriting select.p
- What: [crew-qa] A qa.py run timed out at 540 s while builder-ml was rewriting select.py, and the next run passed in 134 s => rule: before reporting a timeout as a product bug, rerun once and check the mtimes of the packages under test.
- Why: another role editing a package mid-run, or loading the CPU, can push a run past its timeout (540 s, then 134 s on rerun); reported as a product bug it sends a role after nothing
- How to apply: on a timeout, rerun once and compare the mtimes under semlab/ with the run's start; report only a timeout that repeats on unchanged code (same rule as L-8, L-16)
- Rule: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Source: handoff-rule of run 20261214-204528-650ec4#55b043fde2

## L-22 — 2026-12-14 — [crew-builder-plot] 95 Tk font measures took 14 ms of a 26 ms die map build at 6
- What: [crew-builder-plot] 95 Tk font measures took 14 ms of a 26 ms die map build at 600 points => rule: measure text through the chart's cached `text_width`, never `font.measure` directly in a draw path.
- Why: one Tk `font.measure` costs about 0.14 ms (E-29), so 600 labels spend more time measuring than drawing; the same strings are measured on every redraw
- How to apply: in semlab/plot, call `Chart.text_width` (cache `Chart._tw_cache`); a grep for `font.measure` under semlab/plot should find only that method
- Rule: Measure text through the cached text_width of the painter that draws it, never font.measure directly in a draw path
- Source: handoff-rule of run 20261214-211322-5e3263#7bfdff53df

## L-23 — 2026-12-14 — [crew-builder-plot] Density shading made value-coded wafer points olive instead
- What: [crew-builder-plot] Density shading made value-coded wafer points olive instead of yellow, so they no longer matched the colour bar, and only the PNG showed it => rule: never change a colour that encodes a value; shading or blending only for categorical colours.
- Why: a value-coded colour is read against the colour bar; blending yellow with dark density shading gives olive, which reads as a different value
- How to apply: `semlab/plot/scatter.py` `_explicit_colors` decides whether a raster may be shaded (`shade=not self._explicit_colors`), so value-coded points are never shaded; check the wafer map PNG against its colour bar
- Rule: Never change a colour that encodes a value; shading or blending only for categorical colours
- Source: handoff-rule of run 20261214-211322-5e3263#d2eca60438

## L-24 — 2026-12-14 — [crew-builder-plot] Thinning labels for 600 guides also thinned the 8 column lab
- What: [crew-builder-plot] Thinning labels for 600 guides also thinned the 8 column labels of the small die map => rule: after tuning for scale, check the small gallery page too.
- Why: a rule tuned for 600 guides (label thinning) applies to every size; the small page is where the owner reads labels, and it regressed while the scale page improved
- How to apply: after a scale change, export both gallery pages (`export_all`, the small one and `build_scale`) and look at the small die map's labels too; tests/plot keep one small-layout case for every scale rule
- Rule: Test every new feature kind, score and layout at both ends of scale, the real preset (30,000 rows, D-8) and the small fixture or gallery page; a result measured or tuned at one end is not claimed for the other
- Source: handoff-rule of run 20261214-211322-5e3263#3dce818ee4

## L-25 — 2026-12-14 — [crew-builder-ml] A microbenchmark of batched np.linalg.solve ran for minutes an
- What: [crew-builder-ml] A microbenchmark of batched np.linalg.solve ran for minutes and burned 2,400 CPU-seconds because OpenBLAS threads spin on tiny matrices while other agents load the CPU => rule: no np.linalg call per small matrix in a hot loop; batch the work in plain numpy and run probes under `timeout`.
- Why: on this 16-thread Windows box a 41x41 np.linalg.solve takes 1.08 ms threaded vs 0.01 ms with OPENBLAS_NUM_THREADS=1, and 49 batched 72.8 ms vs 0.30 ms (E-32); OpenBLAS threads spin and fight the other roles' processes, so a probe with no timeout runs for minutes
- How to apply: probes and tests that do many small solves set OPENBLAS_NUM_THREADS=1 (and OMP_NUM_THREADS, MKL_NUM_THREADS) before numpy is imported, use batched plain-numpy code (`semlab/ml/select.py` `_chol_solve_batched`), and run as `timeout <s> python ...`; pool workers need the same (E-34)
- Rule: Every probe or test that can start a process pool or heavy BLAS work has a main guard, sets OPENBLAS_NUM_THREADS=1 (and OMP/MKL) for small-matrix work and runs under `timeout`; no np.linalg call per small matrix in a hot loop
- Source: handoff-rule of run 20261214-210459-fb4d81#d53dc1509d

## L-26 — 2026-12-14 — [crew-builder-ml] The leave-one-row-out score let 23 of 24 die-level noise featu
- What: [crew-builder-ml] The leave-one-row-out score let 23 of 24 die-level noise features into every fold at 30,000 rows (LOWO R2 -1.45), invisible at 400 rows => rule: a selection score leaves out the unit that features are constant within (the die), and every new feature kind gets a test at the owner's scale.
- Why: a die-level feature is constant over a die's rows, so leaving out one row still leaves its die in training and the feature looks predictive; with 400 rows and few dies the effect hid in noise, at 30,000 rows (D-8) it let 23 of 24 noise features through. In the small data-formats fixtures one site is one die's row, so LOFO and LODO coincide there and cannot show it (E-1)
- How to apply: score selection with `_GroupLoo` over `PreparedData.selection_groups` (die codes) whenever there are 3 or more groups (`semlab/ml/select.py` `_scorer`); every new feature kind gets a case in tests/ml/test_scale.py on `scale_frame`, beside a small-frame case
- Rule: Test every new feature kind, score and layout at both ends of scale, the real preset (30,000 rows, D-8) and the small fixture or gallery page; a result measured or tuned at one end is not claimed for the other
- Source: handoff-rule of run 20261214-210459-fb4d81#91fff01dd0

## L-27 — 2026-12-14 — [crew-builder-data] A Bash call with a heredoc edit plus a grep was refused whol
- What: [crew-builder-data] A Bash call with a heredoc edit plus a grep was refused whole by the no-secrets hook, so nothing ran => rule: write edit scripts to the scratchpad with Write, run them alone, and check that the edit landed
- Why: the guards read the whole Bash command; one refused fragment (a heredoc, an unexpanded `$VAR` path) discards every step of the call, and a role that does not look believes the edit happened
- How to apply: edit with Edit/Write; for a multi-step shell job Write a script to the literal scratch path, run it in a call of its own, then Grep for the change (same rule as L-19)
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261214-212244-dfd863#f12c28e348

## L-28 — 2026-12-14 — [crew-builder-data] Adding two by_die columns broke an exact column-list asserti
- What: [crew-builder-data] Adding two by_die columns broke an exact column-list assertion in another test module => rule: after changing a result's columns, grep tests/data for the old column list before running the check
- Why: exact column-list assertions live in modules other than the one under change (and in tests/e2e and tests/ml, which read data results), so the break shows only in a full-suite run, after the role thought it was done
- How to apply: before running the check, Grep tests/ (all folders, not only the role's) for a distinctive column of the old list, e.g. `BY_DIE_COLUMNS` or `'agrees'`; prefer asserting through the module's exported constant over a literal list
- Rule: After changing the columns of a result, a public shape or where a guard sits, grep every tests/ folder for the old list or the old guard and update those tests in the same run
- Source: handoff-rule of run 20261214-212244-dfd863#061a5bcd6c

## L-29 — 2026-12-14 — A best-of-many R2 on one die looked decisive while the TEM had no relation to th
- What: [crew-builder-data] With TEM unrelated to SEM, the best of about 2,200 wrong alignment candidates on ONE die reached R2 1.00 at 3-4 pairs, 0.99 at 6 and 0.76 at 12, and an adjusted R2 still gave 0.98 at 6 pairs; pooled over 24 dies it stayed under 0.08 => rule: report every best-of-N score against its chance level for the number of candidates tried, and call a unit under it undetermined
- Why: the maximum of N noise scores grows with N and shrinks with the degrees of freedom, so a per-die or few-pair search that looks for the best candidate will find a near-perfect fit by chance; neither a higher min_pairs nor an adjusted R2 removes it (D-10)
- How to apply: under no relation r2 is Beta(1/2, (dof-1)/2) with dof = n_pairs - n_dies; compare the best score with the Beta quantile at 1 - 0.05 / n_candidates (`semlab/data/align.py` `chance_r2`, `CHANCE_ALPHA`), and add a test in which only chance candidates exist and the result must say undetermined
- Rule: Every scored search gets a test in which a degenerate or chance candidate could win, and reports its best score against the chance level for the number of candidates tried
- Source: steward run 20261214-213412-56588d from E-17#69b4a06f0d

## L-30 — 2026-12-14 — [crew-steward] `distill-runner.py --add` cut a 423-character What at its maxWhat
- What: [crew-steward] `distill-runner.py --add` cut a 423-character What at its maxWhat, so L-29's What lost its tail (shortened by hand afterwards, check still OK) => rule: keep a lesson's What under 400 characters and put the numbers in Why.
- Why: the archive's maxWhat cuts a longer What and inserts a "[cut here ...]" marker, which can drop the "=> rule:" part a reader looks for
- How to apply: in a file for `--add`, keep What to the event and the rule; move the measurements to `- Why:`
- Rule: Keep a lesson's What under 400 characters and put the numbers in its Why
- Source: handoff-rule of run 20261214-213412-56588d#196e40608d

## L-31 — 2026-12-14 — [crew-steward] The --set-rule grouping is by exact rule text, so one cross-role
- What: [crew-steward] The --set-rule grouping is by exact rule text, so one cross-role rule needs the identical string for every lesson => rule: write cross-role rule texts once in a script variable and set every lesson from it.
- Why: `--index` groups lessons into one R-n only when their Rule strings are identical; one changed character makes a second rule with one instance
- How to apply: Write a scratch script with `R='...'` and `--set-rule L-n "$R"` per lesson, or use `--claim L-n --rule R-m` for an existing rule
- Rule: Write a cross-role rule text once in a script variable and set every lesson of that rule from it
- Source: handoff-rule of run 20261214-213412-56588d#c2a153d555

## L-32 — 2026-12-14 — [crew-builder-data] After the grid moved to 30 x 20, a shuffled-TEM test asserti
- What: [crew-builder-data] After the grid moved to 30 x 20, a shuffled-TEM test asserting that no die is determined failed. The chance level is per die over the candidates, so about 5 % of 24 dies pass by luck => rule: assert a statistical guard at the rate it is built for, never as "none"
- Why: `chance_r2` sets each die's level at 1 - CHANCE_ALPHA (0.05) over its candidates, so under no relation about one die in twenty is "determined" by luck; a test that asserts zero passed on the old grid by chance and failed when the grid changed (W2d)
- How to apply: in tests/data (test_scale, test_project), assert a chance-guard rate with a binomial margin (e.g. at most 4 of 24 dies at alpha 0.05), or fix a seed and say why; never `assertEqual(n_determined, 0)` on random data
- Rule: Assert a statistical guard at the rate it is built for (about alpha of the units pass by chance), never as none passing
- Source: handoff-rule of run 20261214-213321-6792d4#1c7dfadd12

## L-33 — 2026-12-14 — [crew-builder-data] The contract's "2.5 in a die column is (2, 5)" contradicted
- What: [crew-builder-data] The contract's "2.5 in a die column is (2, 5)" contradicted my own `parse_die_label("31.2") is None` test from W2 => rule: when a contract line moves a guard (here into the sniffer), grep the tests for the old guard and update them in the same run
- Why: a test written to pin the old guard (`parse_die_label("31.2") is None`) contradicts the new contract line, and the role finds it only in the full-suite run after it thought the change was done
- How to apply: when a contract line moves or changes a guard (here: the content guess left `parse_die_label` for `sniff_tem_csv` in `semlab/data/tem.py`), Grep tests/ for the function and its old inputs before running the check, and change those asserts in the same run (same rule as L-28)
- Rule: After changing the columns of a result, a public shape or where a guard sits, grep every tests/ folder for the old list or the old guard and update those tests in the same run
- Source: handoff-rule of run 20261214-213321-6792d4#db05d070d8

## L-34 — 2026-12-14 — [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for bot
- What: [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for both homogeneity and contrast, and only the PNG showed it => rule: cut long feature names in the middle so the end that tells them apart stays.
- Why: image features share long prefixes (IMG_Topography3_glcm_...); an end cut leaves only the shared part, so two different columns carry the same label and the reader cannot tell them apart
- How to apply: shorten labels with `semlab/plot/heatmap.py` `truncate_middle(p, s, max_w)` ("IMG_To...m_homogeneity"), measured through the painter's `text_width`; show the full name in the hover tip
- Rule: Cut only a heat map's long column names in the middle, so the end that tells them apart stays
- Source: handoff-rule of run 20261214-213736-5ee6f8#54f6d4580c

## L-35 — 2026-12-14 — [crew-builder-plot] A 600-row heat map at readable row height showed 12 of 600 r
- What: [crew-builder-plot] A 600-row heat map at readable row height showed 12 of 600 rows => rule: above the size where reading each row is no longer the point, draw an overview and let hover name the row.
- Why: at a readable 18 px a row, 600 rows show 12 at a time behind a tiny scroll thumb, so the patterns across rows, the reason to draw the map, are never seen
- How to apply: `semlab/plot/heatmap.py` keeps rows at `ROW_READ` (18 px) up to `DENSE_ROWS` (120), and above that draws an overview at about 3 px a row (raster) with thinned labels; hover and the tip name the row
- Rule: Above the size where each row can no longer be read, draw an overview and let hover name the row
- Source: handoff-rule of run 20261214-213736-5ee6f8#b3cc48f8a6

## L-36 — 2026-12-14 — [crew-builder-plot] Rotated text in the PNG was placed by its rotated bounding b
- What: [crew-builder-plot] Rotated text in the PNG was placed by its rotated bounding box while Tk rotates about the anchor => rule: when a painter feature is first used for real (rotated labels here), compare the PNG with the canvas geometry, not only with itself.
- Why: the Pillow export painter placed rotated text by its rotated bounding box while Tk rotates about the anchor, so the PNG looked plausible on its own but differed from the screen; the feature had never been used before the heat map's 45-degree labels
- How to apply: when a painter path is used for the first time (`semlab/plot/core.py` `_PilPainter.text` with an angle, here), export the PNG and compare positions with the canvas items' coordinates; note that Tk 8.6 `canvas.bbox` of rotated text is the rotated box, so test the labels' spacing, not bbox overlap
- Rule: When a painter feature is first used for real, compare the PNG geometry with the canvas geometry, not only with itself
- Source: handoff-rule of run 20261214-213736-5ee6f8#a660780340

## L-37 — 2026-12-14 — [crew-builder-ml] DIE-level forward made 23,000 tiny eigh calls (5.5 s for 50 di
- What: [crew-builder-ml] DIE-level forward made 23,000 tiny eigh calls (5.5 s for 50 dies) because each candidate set got its own decomposition => rule: for few rows, carry the inverse kernel through the forward steps (rank-one updates), never a decomposition per candidate.
- Why: at DIE level there are only 50 rows, so each LAPACK call is tiny and its fixed cost dominates; one eigh per candidate set gave 23,000 calls and 5.5 s against a 1 s budget
- How to apply: for n <= 1500 rows `semlab/ml/select.py` `_KernelForward` keeps (XX' + aI)^-1 per alpha and updates it by Sherman-Morrison as features enter (no LAPACK), tested equal to the row score and RidgeCV; forward went 5.55 s -> 0.48 s, auto 0.86 s -> 0.34 s
- Rule: Never pay a decomposition or a BLAS call per candidate, fold or feature in a loop: carry rank-one updates or gather the small pieces into one batched matrix product
- Source: handoff-rule of run 20261214-213321-77949a#ad4bcbc899

## L-38 — 2026-12-14 — [crew-builder-ml] One die at DIE level answered "every feature constant" instead
- What: [crew-builder-ml] One die at DIE level answered "every feature constant" instead of "too few groups" because the feature checks ran first => rule: check the group and die counts before anything that a tiny sample makes degenerate.
- Why: with one die every DIE-level feature is constant, so the feature check fired first and told the user "every feature constant", a wrong cause that sends them to fix their features instead of adding TEM dies
- How to apply: in `semlab/ml/validate.py` raise the "at least 2" / "needs at least 3 dies with TEM" MlError before the feature checks; 3-7 dies warn "N dies: N points; this score means little."; test 1, 2 and 3 dies at both levels
- Rule: Check the group and die counts before anything a tiny sample makes degenerate, so the message names the real cause
- Source: handoff-rule of run 20261214-213321-77949a#6cd8fa5d95

## L-39 — 2026-12-14 — [crew-qa] The real grid_row RidgeCV R2 on FSW and BSW alone was 0.879, because t
- What: [crew-qa] The real grid_row RidgeCV R2 on FSW and BSW alone was 0.879, because the die-wide offset lives only in HGT and TEM => rule: when a fixture adds an effect seen by only some features, recheck every recovery bar with the features that carry it.
- Why: the die-wide offset d was added to GLR_HGT_L0 (+0.5d) and TEM (+0.75d) only, so a model on FSW and BSW alone could no longer reach the old R2 bar (0.879); a bar set before the effect silently measured a different fixture
- How to apply: after adding an effect in tools/synth/generate.py, list which features carry it, rerun the acceptance recoveries (E-lines, D-lines) with and without those features in a scratch numpy study, and update the bars and truth.json together
- Rule: When a fixture adds an effect that only some features carry, recheck every recovery bar with the features that carry it
- Source: handoff-rule of run 20261214-213322-1d4a46#69f5712d3c

## L-40 — 2026-12-14 — [crew-qa] `rm -rf large ...` after a `cd` into scratch was refused, because the
- What: [crew-qa] `rm -rf large ...` after a `cd` into scratch was refused, because the guard reads relative paths from the start folder => rule: name scratch paths in full, with no `cd`.
- Why: the guard resolves relative paths from the start folder, not from a `cd` earlier in the same call, so `rm -rf large` after `cd <scratch>` looked like a delete inside the repository and was refused
- How to apply: write every scratch path absolute (`C:/Users/.../scratchpad/crew/qa/<run>/large`) in the command itself; for multi-step work Write a script and run it alone (same rule as L-19, L-27)
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261214-213322-1d4a46#dd307a6eab

## L-41 — 2026-12-14 — [crew-qa] Random grid profiles gave a wrong-window r2 of about 0.57 => rule: cho
- What: [crew-qa] Random grid profiles gave a wrong-window r2 of about 0.57 => rule: choose a fixture profile by its noiseless worst wrong window over every TEM length, and record that value in truth.json.
- Why: a randomly drawn profile matched a wrong window at r2 about 0.57 even without noise, so the alignment tests measured the profile's ambiguity rather than the search
- How to apply: `tools/synth/generate.py` `grid_profile(seed)` keeps the best of `PROFILE_DRAWS = 24` draws by `noiseless_worst` over `_grid_windows()` and writes `worst_wrong_noiseless` into truth.json; the shipped profile scores 0.47 on the grid and 0.14 on the line (same rule as L-18)
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-213322-1d4a46#efd796e064

## L-42 — 2026-12-14 — [crew-builder-data] With no name map the renamed SEM csv was sniffed as a TEM ta
- What: [crew-builder-data] With no name map the renamed SEM csv was sniffed as a TEM table (DIE_X/DIE_Y read as the die pair), against acceptance B9's "other csv" => rule: run every new fixture through sniff_csv before relying on its class
- Why: sniffing guesses a csv's kind from its header and first rows; a renamed SEM csv had a DIE_X/DIE_Y pair that read as TEM's die columns, so every test built on "this is a SEM file" would have tested the wrong path (acceptance B9 wants "other csv")
- How to apply: for each new case in tests/data/synth.py (or a qa fixture), assert `sniff_csv(path).kind` first; the guard for wide tables whose dies repeat is `_dies_repeat` in `semlab/data/semcsv.py`; a fixture with fewer than 4 preview rows or one row per die still sniffs as TEM
- Rule: Run every new fixture or csv layout through sniff_csv and assert its class before relying on it
- Source: handoff-rule of run 20261214-215515-c3e7dd#354be5faab

## L-43 — 2026-12-14 — [crew-builder-data] Adding SemTable.source_names would have made old cached pick
- What: [crew-builder-data] Adding SemTable.source_names would have made old cached pickles lack the field (AttributeError on access), so LOADER_VERSION was bumped => rule: a new field on a pickled result bumps its cache version in the same change
- Why: the table cache (`semlab/data/cache.py`) unpickles results written by older code; a dataclass loaded from an old pickle lacks the new field and fails with AttributeError on first access, in the owner's workspace rather than in a fresh test
- How to apply: when a field is added to `SemTable` or any result that `load_sem_cached` stores, bump `LOADER_VERSION` in `semlab/data/semcsv.py` (now "2" for `source_names`) with a comment naming the field, and keep a test that an old-version pickle is not read
- Rule: A new field on a pickled or cached result bumps its cache version (LOADER_VERSION) in the same change
- Source: handoff-rule of run 20261214-215515-c3e7dd#52b1e039de

## L-44 — 2026-12-14 — [crew-builder-ui] I stopped stress processes with a filter that also matched `sp
- What: [crew-builder-ui] I stopped stress processes with a filter that also matched `spawn_main` and may have killed other roles' pool workers => rule: kill only by the process tree of a PID I started, never by a command-line pattern
- Why: every role's pool workers on Windows run as `python -c "from multiprocessing.spawn import spawn_main ..."`, so a pattern that catches a stress script's workers also catches other roles' workers and breaks their runs silently
- How to apply: keep the PID of each process you start (Popen.pid) and stop it with `taskkill /T /PID <pid>` or psutil's children of that PID; never `taskkill /FI` or a WMIC/psutil filter on the command line
- Rule: Stop only the process tree of a PID you started, never processes matched by a command-line pattern
- Source: handoff-rule of run 20261214-213322-010603#22176890ca

## L-45 — 2026-12-14 — [crew-builder-ui] My tests mapped windows at +40+40 and the App on screen, which
- What: [crew-builder-ui] My tests mapped windows at +40+40 and the App on screen, which disturbed the owner => rule: every test window goes through `background_root` / `App(test_mode=True)` / `background_subprocess_kwargs`, never shown, never focused
- Why: the owner works on this machine; test windows mapped at +40+40 and the App on screen jumped to the foreground and took the focus (D-18). Moving them outside the screen stopped that but left every capture black, because Windows paints only what lies on a screen; D-18 now cloaks them inside the screen (DWMWA_CLOAK on the withdrawn frame with WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW): never seen, never foreground, real pixels
- How to apply: create every Tk root through tests/ui/helpers.py `background_root`, every App with `App(test_mode=True)`, every child process with `background_subprocess_kwargs()` (SEMLAB_BACKGROUND=1, SW_SHOWNOACTIVATE); Toplevels go through `semlab/ui/background.py` `follow`; never call `focus_force`, `lift`, `-topmost`, `grab_set` or a screen grab; `checks/builder-ui.py` must end with `[background] ... 0 violation(s)`
- Rule: Every test window goes through semlab.ui.background (background_root, App(test_mode=True), background_subprocess_kwargs): never shown, never focused, no focus_force, lift, -topmost, grab_set or screen grab
- Source: handoff-rule of run 20261214-213322-010603#9dbb7ecf15

## L-46 — 2026-12-14 — [crew-builder-ui] I deleted the screenshots I had looked at by clearing the fold
- What: [crew-builder-ui] I deleted the screenshots I had looked at by clearing the folder before a re-run => rule: never clear an evidence folder; write new files beside the old ones
- Why: the screenshots the role had looked at and fixed from were the only record of eight layout faults; clearing `shots/` before a re-run left the main nothing to check, and the next captures were black
- How to apply: name captures with the run and a step number (`walk-<run>/<nn>-<step>-<size>.png`), never `rm` or empty the folder, Read every new PNG and write in the handoff what each shows; walk the real application on `sample_data/`, not a fixture built for the test
- Rule: Never clear an evidence folder; write new screenshots beside the old ones and say in the handoff what each one shows
- Source: handoff-rule of run 20261214-213322-010603#f7cd504265

## L-47 — 2026-12-14 — [crew-builder-ui] A VirtualTable rebuild of every canvas item on resize stalled
- What: [crew-builder-ui] A VirtualTable rebuild of every canvas item on resize stalled 50 ms only while a thread job ran => rule: count Tcl calls of any per-event redraw; under a running job each costs up to a GIL switch interval
- Why: idle, a few hundred Tcl calls cost little; while a thread job runs, the Tk thread waits up to the switch interval for the GIL on each call, so a full rebuild of every canvas item on resize stalled 50 ms only under a search
- How to apply: in `semlab/ui/widgets/virtualtable.py` and any `<Configure>`, scroll or hover handler, update only the items that changed (the incremental rebuild), count the canvas calls per event, and measure with `StallMonitor` while a real job runs (tests/ui/test_tabs.py `StallWithRealJobsTest`)
- Rule: Count the Tcl calls of any per-event redraw and make it incremental, because under a running thread job each call can wait a GIL switch interval
- Source: handoff-rule of run 20261214-213322-010603#d2262bd1b5

## L-48 — 2026-12-14 — [crew-steward] `--plan` refused "when" sentences that began "Use in every run:"
- What: [crew-steward] `--plan` refused "when" sentences that began "Use in every run:" for always topics, since they lacked the word when => rule: write every topic's "when" as "Use when ..." in one sentence, also for always topics.
- Why: `crew skills <role> --plan` checks each "when" for the word when and one sentence of at least 40 characters; a colon-led sentence fails and costs a plan round
- How to apply: in plan.json write "Use when you ..." for every topic, including `always` ones (e.g. "Use when you time code beside the other roles ..., which is every run.")
- Rule: Write every topic when as one sentence starting Use when, also for always topics, and keep a skill description under 240 characters with the when first
- Source: handoff-rule of run 20261214-221325-361def#9b9f17ba21

## L-49 — 2026-12-14 — [crew-steward] The skeleton's description was over the 240 characters the brief
- What: [crew-steward] The skeleton's description was over the 240 characters the brief shows once a "protects" clause came first => rule: put the when first in a skill description and keep it under 240 characters.
- Why: the brief and the hook show only the first 240 characters of a description, so a description that opens with what it protects can lose its "when", the part that makes the role open it
- How to apply: write "Use when <situation>; open it before <moment>, as <reason>." and read `crew skills <role>` for "description is N characters" notes before hand-back
- Rule: Write every topic when as one sentence starting Use when, also for always topics, and keep a skill description under 240 characters with the when first
- Source: handoff-rule of run 20261214-221325-361def#d4df584821

## L-50 — 2026-12-14 — [crew-qa] The G7 DieMap draw read 30–121 ms on a quiet baseline depending on wha
- What: [crew-qa] The G7 DieMap draw read 30–121 ms on a quiet baseline depending on what ran before it, and one sample failed the check => rule: time any draw of a few tens of ms as the median of 3, with gc.collect() before each, and print every sample.
- Why: a single draw of a few tens of ms is at the mercy of the scheduler and of garbage collection of the previous scenario's frames; the same DieMap read 37 to 121 ms on a quiet baseline, and one sample failed the check while the medians of 3 were 47 to 59 ms
- How to apply: draw through `tools/bench/scenarios.py` `_timed_draw(root, make, fill, n=3)` (gc.collect before each timed draw, median and worst reported); drop cached frames of a heavy scenario (G5) before the next
- Rule: Time any draw of a few tens of ms as the median of 3 samples, with gc.collect() before each, and print every sample
- Source: handoff-rule of run 20261214-221403-9822ea#4bd9593786

## L-51 — 2026-12-14 — [crew-qa] Running a probe of a window under the checks' own watcher showed what
- What: [crew-qa] Running a probe of a window under the checks' own watcher showed what a check would flag before the check ran => rule: run any new window-opening code under `_watch.Watcher` from a scratch wrapper before running the suite.
- Why: the check's watcher fails the whole run on one visible or foreground window; a scratch wrapper with the same `Watcher` shows a stray window (the 'tk' windows of two `deiconify()` calls, a resize that moved a root on screen) in seconds, before a 75 s suite run and without disturbing the owner
- How to apply: a scratch `watched.py` runs the new module with `checks/_watch.background_env(os.environ)`, CREATE_NO_WINDOW and `Watcher` on the child pid, and prints the violations; only then run `checks/qa.py`
- Rule: Run any new window-opening code under checks/_watch.Watcher from a scratch wrapper before running the suite
- Source: handoff-rule of run 20261214-221403-9822ea#cc50a1269c

## L-52 — 2026-12-14 — [crew-builder-plot] Chart text was a serif fallback because `nametofont(..., roo
- What: [crew-builder-plot] Chart text was a serif fallback because `nametofont(..., root=)` raises TypeError on Python 3.8 and the except passed "TkDefaultFont" as a family; no test looked at the family => rule: resolve font families against `tkfont.families()` and assert the drawn family in a test.
- Why: Python 3.8's `tkinter.font.nametofont` has no `root` argument, the except passed the name "TkDefaultFont" as a family, and Tk fell back to a serif face (bold in Arial); every test passed and only the main's look at the real application showed it
- How to apply: take families from `semlab/plot/core.py` `ui_family(widget)` (first of `UI_FAMILIES` installed); keep tests/plot/test_plotsize.py `FontFamilyTest`, which reads `Font(font=...).actual("family")` of every text item; for a named font on 3.8 use `tkfont.Font(root=w, name="TkDefaultFont", exists=True)`
- Rule: Resolve font families against tkfont.families() and assert the drawn family in a test
- Source: handoff-rule of run 20261214-220033-127160#8141000de8

## L-53 — 2026-12-14 — [crew-builder-plot] Line widths grown by the factor made 50 x 600-point lines pa
- What: [crew-builder-plot] Line widths grown by the factor made 50 x 600-point lines paint in 190 ms (15 ms at 1 px) => rule: time every drawing change at the largest factor as well as at the reference.
- Why: Tk's cost of a wide polyline grows with its width; 50 lines of 600 points painted in 15 ms at 1 px and 190 ms with widths grown by the factor, which a timing at the reference size never shows
- How to apply: tests/plot/test_timing.py runs every case again in `TimingLargeFactorTest` (1600x1000, auto 1.8) and `TimingLargeUserTest` (user 2.0); crowded context lines stay 1 px above `semlab/plot/line.py` `CROWD_VERTICES`
- Rule: Time every drawing change at the largest size factor as well as at the reference size
- Source: handoff-rule of run 20261214-220033-127160#00d3f63988

## L-54 — 2026-12-14 — [crew-builder-plot] Rings grown by the factor chained into a band at user 2.0, s
- What: [crew-builder-plot] Rings grown by the factor chained into a band at user 2.0, seen only in a PNG => rule: cap any mark that grows with the factor at half the neighbour gap.
- Why: alignment rings scaled with the size factor touched their neighbours at user 2.0 and chained into a solid band, hiding which positions were marked; only the exported PNG showed it
- How to apply: radius = min(base * k, typical neighbour spacing / 2) for points, rings and their stroke (`semlab/plot/diemap.py` `typical_spacing`, `_point_r`); export the gallery at `--scale 2.0` and look at the die maps
- Rule: Cap any mark that grows with the size factor at half the neighbour gap
- Source: handoff-rule of run 20261214-220033-127160#4253e8cd34

## L-55 — 2026-12-14 — [crew-steward] A rule the main wanted stressed (walk the real app on sample_data
- What: [crew-steward] A rule the main wanted stressed (walk the real app on sample_data and look at the pixels) had no lesson behind it => rule: give such a practice its own rule with an empty lessons list in the plan (D-62), rather than folding it into a lesson's rule.
- Why: folded into a narrower lesson's rule (clear no evidence folder) the practice reads as a detail and is skipped; a rule of its own gets its own Why, Example and grader
- How to apply: in plan.json add `{"rule": "...", "lessons": []}` to the topic (D-62) and give it a Why from the main's finding (e.g. the crash and stale panes main saw on sample_data)
- Rule: Give a practice the main wants stressed its own rule with no lessons in the plan, rather than folding it into a lesson rule
- Source: handoff-rule of run 20261214-222403-77a00a#9522d443d5

## L-56 — 2026-12-14 — [crew-steward] A planted bad sample in the scratch folder showed each new skill
- What: [crew-steward] A planted bad sample in the scratch folder showed each new skill script actually fails => rule: test every skill script on one clean and one planted bad input before citing it in Before hand-back.
- Why: a scan that prints OK on the clean tree may simply match nothing; only a planted bad file proves it can fail, and a check step built on it (D-19, D-20) would otherwise guard nothing
- How to apply: Write a small bad sample to the run's scratch folder, run the script on the tree (OK, exit 0) and on the sample (FAIL, exit 1), and quote both in the handoff's checks
- Rule: Test every skill script on one clean and one planted bad input before citing it in Before hand-back
- Source: handoff-rule of run 20261214-222403-77a00a#80f243b297

## L-57 — 2026-12-14 — [crew-builder-ml] The exact RidgeCV alpha per subset was budgeted as if it came
- What: [crew-builder-ml] The exact RidgeCV alpha per subset was budgeted as if it came from Gram statistics; measured, it needs a row pass per alpha (4 s per fold for 793 subsets at 29,400 rows) => rule: before building against a budget, time one fold of the exact computation at full scale and report the gap first.
- Why: RidgeCV picks alpha by its exact leave-one-row-out error, which needs a pass over the 29,400 training rows per alpha, subset and fold; 793 subsets took 209.6 s (100.4 s over 8 workers) against a 10 s budget, found only after the whole feature was built (D-21 then gave the budget up and kept exactness)
- How to apply: before writing a feature with a contract budget, run one fold of the exact computation on the 30,000-row `scale_frame` in a scratch probe under `timeout`, multiply out to the full job, and send the gap to the main with the options before building; a faster but different rule (GCV, leave-die-out alpha) is a named option, never a silent change
- Rule: Before building against a budget, time one fold of the exact computation at full scale and report the gap before writing the rest
- Source: handoff-rule of run 20261214-215515-e40331#122dead154

## L-58 — 2026-12-14 — [crew-builder-ml] A one-feature ridge per fold cost 20 % of a fast 30,000-row ru
- What: [crew-builder-ml] A one-feature ridge per fold cost 20 % of a fast 30,000-row run because each of its dot products paid the BLAS thread wake-up => rule: gather small reductions into one matrix product (or plain numpy), never a loop of BLAS dots, in per-fold extras.
- Why: each small `np.dot` wakes the OpenBLAS thread team (about 1 ms on this 16-thread machine, E-32), so a loop of one-feature ridges per fold cost 20 % of a fast 30,000-row run for a side table
- How to apply: compute per-fold extras (best single feature, baselines) for all columns at once as one matrix product or with elementwise numpy sums (`semlab/ml/validate.py` `_ridge1`, `_best_single_col`); keep BLAS threads at 1 in pool workers (`BLAS_THREAD_VARS`)
- Rule: Never pay a decomposition or a BLAS call per candidate, fold or feature in a loop: carry rank-one updates or gather the small pieces into one batched matrix product
- Source: handoff-rule of run 20261214-215515-e40331#8cf2be5d71

## L-59 — 2026-12-14 — [crew-steward] A scan's prose filter (skip lines without "(" or "=") hid the ver
- What: [crew-steward] A scan's prose filter (skip lines without "(" or "=") hid the very line that caused L-52 (`return "TkDefaultFont"`) until the planted sample showed it => rule: plant the exact line from the lesson in the bad sample, not a lookalike.
- Why: a lookalike bad line exercises the patterns the author already had in mind; the exact line from the lesson is the case the scan exists for, and a filter that skips it makes the scan pass on the original bug
- How to apply: copy the offending line from the lesson's source handoff into the planted sample verbatim, and confirm the scan names that line number
- Rule: Test every skill script on one clean and one planted bad input before citing it in Before hand-back
- Source: handoff-rule of run 20261214-223121-d014ea#01fc3f7297

## L-60 — 2026-12-14 — [crew-steward] `--claim` left the archive's Rule line at "unclaimed" while the i
- What: [crew-steward] `--claim` left the archive's Rule line at "unclaimed" while the index claimed the lesson => rule: after `--claim L-n --rule R-m`, run `--set-rule L-n` with that rule's exact text so the archive, the index and the lessons sheet agree.
- Why: `--claim` writes only the index; the archive's `Rule:` line stays "unclaimed", so the lessons sheet and the brief show a claimed lesson as unclaimed
- How to apply: follow each `--claim` with `--set-rule L-n` and the rule's text read from its `## R-m:` heading in lessons.md, in the same scratch script
- Rule: After --claim L-n --rule R-m, run --set-rule L-n with that rule exact text, so the archive, the index and the lessons sheet agree
- Source: handoff-rule of run 20261214-223904-ba7238#79345ba95c

## L-61 — 2026-12-14 — [crew-steward] The lessons sheet named in the dispatch did not exist because the
- What: [crew-steward] The lessons sheet named in the dispatch did not exist because the digest had not been run => rule: when the sheet is missing, run `crew skills <role> --digest --yes` for the dispatched target and say so in the handoff, instead of handing back to ask.
- Why: a digest is one run (0.35.0); handing back only to ask for the sheet costs a dispatch and leaves the target undigested, while `--digest --yes` run by the steward writes the sheet and the starter plan and keeps the run's digest target (run 20261214-224318-d2745c, builder-ml)
- How to apply: if `docs/crew/roles/<role>/skills/lessons-sheet.md` is missing at the start of a digest run, run `crew skills <role> --digest --yes` for the dispatched role, go on with the plan, and write under `## did` that the sheet was made in this run
- Rule: When the lessons sheet of a dispatched digest is missing, run crew skills ROLE --digest --yes yourself and say so in the handoff, instead of handing back to ask
- Source: handoff-rule of run 20261214-224318-d2745c#2b43320d12

## L-62 — 2026-12-14 — [crew-builder-ui] Probes on full-size windows flashed a TkChild at screen 0,0 wh
- What: [crew-builder-ui] Probes on full-size windows flashed a TkChild at screen 0,0 when `transient`/`resizable` replaced the frame => rule: probe frame-changing Tk calls only with 4x4 windows placed off screen, under the watcher.
- Why: Tk 8.6.12 gives a mapped window a new, uncloaked frame on `transient`, `resizable`, `overrideredirect(False)` and `attributes(...)`; on a full-size probe window that frame showed at screen 0,0 on the owner's desktop before anything could cloak it
- How to apply: probe any frame-changing Tk call on a 4x4 window placed off screen, run the probe under the `checks/_watch.py` watcher, and only then try the call on a real-size background window
- Rule: Probe frame-changing Tk calls (transient, resizable, overrideredirect, attributes) only on a 4x4 off-screen window under the watcher, and never call the real wm transient on a background window
- Source: handoff-rule of run 20261214-223157-ee0ce3#940b41454a

## L-63 — 2026-12-14 — [crew-builder-ui] A Toplevel made transient before its master was mapped got a n
- What: [crew-builder-ui] A Toplevel made transient before its master was mapped got a new uncloaked frame at the first `update()`, which the unit test caught => rule: a background window never calls the real `wm transient`; record the master instead.
- Why: `wm transient` on a Toplevel whose master is not yet mapped makes Tk replace the frame at the next `update()`, and the new frame is not cloaked, so the dialog would show on the owner's desktop; only the unit test in tests/ui/test_background.py caught it
- How to apply: background Toplevels come from `semlab/ui/background.py` `make_background` or `follow`; `_guard` wraps `transient` to record the master only (and runs `resizable` / `overrideredirect` / `attributes` withdrawn, re-cloaking the new frame); never call the real `wm transient` on a background window
- Rule: Probe frame-changing Tk calls (transient, resizable, overrideredirect, attributes) only on a 4x4 off-screen window under the watcher, and never call the real wm transient on a background window
- Source: handoff-rule of run 20261214-223157-ee0ce3#63e52a0681

## L-64 — 2026-12-14 — [crew-builder-ui] The 1280x775 walk showed cut titles, a cut hint and a cut note
- What: [crew-builder-ui] The 1280x775 walk showed cut titles, a cut hint and a cut note that all tests passed => rule: walk both 1280x775 and 2048x1100 and read every capture before hand-back.
- Why: tests assert state, not pixels; at 1280x775 the context-bar hint, the Alignment chart titles and the Across TEM note ran off the right edge while all 63 tests passed, and only the captures showed it
- How to apply: walk the real App on sample_data at 1280x775 and 2048x1100 with `background.capture`, Read every PNG, fix what is cut, and list in the handoff what each capture shows
- Rule: Walk the real application on sample_data at 1280x775 and 2048x1100 under .venv, write the expected numbers to shots.txt first, and read every capture against them before hand-back
- Source: handoff-rule of run 20261214-223157-ee0ce3#992d2f7d7d

## L-65 — 2026-12-14 — [crew-builder-ui] The desktop scan flagged the deliberate Toplevel in a test onl
- What: [crew-builder-ui] The desktop scan flagged the deliberate Toplevel in a test only at the full check => rule: run `desktop_scan.py` after adding any test that builds a window.
- Why: the scan runs only as a step of the full `checks/builder-ui.py`, so a deliberate `tk.Toplevel` in tests/ui/test_background.py turned the check red at the end of the run instead of when the test was written
- How to apply: after writing or changing a test or probe that builds a window, run `python docs/crew/roles/builder-ui/skills/tests-stay-off-the-owners-desktop/scripts/desktop_scan.py <probe files>` at once; a deliberate line is withdrawn on the same line and marked `# desktop-ok: <reason>`
- Rule: Every test window goes through semlab.ui.background (background_root, App(test_mode=True), background_subprocess_kwargs): never shown, never focused, no focus_force, lift, -topmost, grab_set or screen grab
- Source: handoff-rule of run 20261214-223157-ee0ce3#b424eabaf6

## L-66 — 2026-12-14 — [crew-qa] A3 asserted the -32000 position of D-18's first build and went red whe
- What: [crew-qa] A3 asserted the -32000 position of D-18's first build and went red when the background was rebuilt as a cloak inside the screen => rule: a child process reports its window's `mode_of` and `is_background`, and tests assert those, never coordinates.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261214-231007-d53f3a#1abfaba46a

## L-67 — 2026-12-14 — [crew-builder-plot] A new cap test packed a 1440x960 chart into the class's with
- What: [crew-builder-plot] A new cap test packed a 1440x960 chart into the class's withdrawn root and got k 1.0, because the root had kept the 480x320 size of an earlier test's content => rule: give each sized chart in a test its own fresh withdrawn Toplevel, and assert `_size()` before measuring.
- Why: a withdrawn Tk window keeps the size of its first content, so `winfo_width` of a 1440x960 chart packed later into a root that once held a 480x320 one reported 480x320, and the cap test measured k 1.0 instead of 1.75 (run 20261214-230956-f5819f)
- How to apply: in tests/plot, build each sized chart in its own new Toplevel (or `tests/plot/_background.py` `background(win, "WxH")`), assert `chart._size()` equals the size asked for, then measure; destroy the Toplevel after the test
- Rule: Give each sized chart in a test its own fresh Toplevel and assert its _size() before measuring
- Source: handoff-rule of run 20261214-230956-f5819f#651c570643

## L-68 — 2026-12-14 — [crew-builder-plot] The die-map hover cost 12 ms because Tk repainted the union
- What: [crew-builder-plot] The die-map hover cost 12 ms because Tk repainted the union of the old and new tip, a third of the 600-point line; the item count alone did not explain it => rule: profile a hover by phase (hit, items, paint) and by item class hidden, before changing what is drawn.
- Why: `_hit` took 0.03 ms and `_show_tip` 0.2 ms; the other 10-12 ms was Tk's repaint in `update_idletasks`, one rectangle per idle (the union of the old and the new tip), so a 200-point jump repainted a third of the 680 ovals; a near move cost 5.5 ms. Painting the old tip's area first (`core._far_from`) brought it to 7.4-7.6 ms at 900x600 (budget 30)
- How to apply: probe the hover in a cloaked root: time hit test, item changes and `update_idletasks` apart, then hide one item class at a time and time again; change the drawing only where the numbers point (`Chart._show_tip`, `_tip_at`, `TipRepaintTest`)
- Rule: Measure the path a change targets before changing it: report its before number, and profile a slow one by phase and by item class hidden
- Source: handoff-rule of run 20261214-230956-f5819f#404f71e54c

## L-69 — 2026-12-14 — [crew-builder-data] main's probe showed the fault was not only in parse_die_labe
- What: [crew-builder-data] main's probe showed the U+2212 fault was not only in parse_die_label: `_numeric_share` and the SEM loader missed the same numbers => rule: when a text-reading fault is found in one parser, grep every `pd.to_numeric` / text-to-number call in semlab/data and route them through the one reader (`schema.to_float`)
- Why: U+2212 broke parse_die_label, and the same text made `_numeric_share` miss a number (a U+2212 price column would again be guessed as the die column, E-27) and made SEM rows with U+2212 in XINDEX/YINDEX drop; each reader had its own pd.to_numeric (run 20261214-233357-90b06c)
- How to apply: when one parser misreads text, Grep semlab/data for `pd.to_numeric(` and other text-to-number calls and route each through `schema.to_float` (it normalises with `normalize_number_text`); add a test per reader with the faulty text
- Rule: Route every text-to-number read in semlab/data through schema.to_float, and grep for the other readers when one parser misreads text
- Source: handoff-rule of run 20261214-233357-90b06c#08c5f7be4a

## L-70 — 2026-12-14 — [crew-builder-data] the Edit tool wrote `−` escapes as the literal characters, i
- What: [crew-builder-data] the Edit tool wrote `−` escapes as the literal characters, invisible in a diff => rule: build non-ASCII characters in source with chr(0x....) or a code-point tuple, and grep `[^\x00-\x7F]` over semlab/data before the check
- Why: the Edit tool wrote the `\u2212` escapes as the literal characters, so the source held non-ASCII dashes that look like ASCII in a diff and in review (run 20261214-233357-90b06c)
- How to apply: write non-ASCII characters in semlab/data as code points (`chr(0x2212)`, or a tuple like `schema.MINUS_DASHES`) and Grep `[^\x00-\x7F]` over semlab/data before the check
- Rule: Write non-ASCII characters in source as code points and grep semlab/data for non-ASCII bytes before the check
- Source: handoff-rule of run 20261214-233357-90b06c#7d9369366d

## L-71 — 2026-12-15 — [crew-builder-ui] `wm attributes -disabled 1` looked like a fix for Tk's first-w
- What: [crew-builder-ui] `wm attributes -disabled 1` looked like a fix for Tk's first-window activation, but the probe showed the disabled wrapper still became the active window => rule: probe a remedy's premise (`GetActiveWindow` per thread) before building it.
- Why: a remedy built on an untested premise costs the run and proves nothing; the probe (`probe_first.py`) showed the thread's first Tk frame window is activated at the withdrawn root's first `update_idletasks` whether disabled or not, so remedy (a) was dropped and the give-back guard (b) built instead
- How to apply: before building a fix for a Win32 or Tk behaviour, write a small probe that measures the premise itself (`GetActiveWindow` / `GetForegroundWindow` per thread, read back after the call), under the watcher, on a 4x4 off-screen window; build only what the probe supports
- Rule: Probe the premise of a window or foreground remedy (read the state back per thread) before building it
- Source: handoff-rule of run 20261214-230924-74cf4c#a5724ae031

## L-72 — 2026-12-15 — [crew-builder-ui] Redrawing every chart on each saved step and rebuilding hidden
- What: [crew-builder-ui] Redrawing every chart on each saved step and rebuilding hidden widgets cost 60-100 ms per event; the probe that timed each callback and profiled the switch found it => rule: draw only the page shown and only when its content changed, defer a hidden tab's redraw to one event after show, and time each Tk callback when a stall budget is close.
- Why: in the Model tab every saved step redrew all charts and rebuilt hidden widgets; tab switches took 99 ms and the Tk stall 106 ms during a run, and after drawing only the page shown they were 31-41 ms and 46-63 ms
- How to apply: key each page's drawing by its content (`model.py` `_draw_page` with `_drawn`), draw nothing for a hidden tab and catch up one event after `on_show` (`debounce("show")`); when a stall budget is close, time each Tk callback and profile the tab switch before guessing
- Rule: Draw only the page shown and only when its content changed; a hidden tab catches up one event after it is shown
- Source: handoff-rule of run 20261214-230924-74cf4c#5263592fb1

## L-73 — 2026-12-15 — [crew-builder-ui] The first 1280 walk showed whole cards pushed off the bottom a
- What: [crew-builder-ui] The first 1280 walk showed whole cards pushed off the bottom and charts at "Too small", while every test passed => rule: walk 1280x775 after any layout change and give each chart its own page before squeezing four on one.
- Why: the 1280x775 window is short; the Model tab pushed whole cards off the bottom and drew four result charts so small they read "Too small", and no test measures that
- How to apply: after any layout change walk 1280x775 first; give each chart its own page (a Segmented page bar) before putting several on one, let empty notes `grid_remove`, and keep buttons narrow (`width=-6`)
- Rule: After any layout change walk 1280x775 and give each chart its own page before squeezing several on one
- Source: handoff-rule of run 20261214-230924-74cf4c#a288a806e3

## L-74 — 2026-12-15 — [crew-builder-ui] `option_add("*Font")` silently overrode the bold section-title
- What: [crew-builder-ui] `option_add("*Font")` silently overrode the bold section-title style, so every Title.TLabel had always been plain => rule: set a label's font as a widget option, and check a style change in a capture.
- Why: an option-database font (`option_add("*Font", ...)`) wins over a ttk style's font, so the bold `Title.TLabel` style never showed and every section title had always been plain; no test reads a font
- How to apply: pass `font=` on the widget itself (the Card title does), and confirm any style or theme change in a capture of the walk, not by reading the style table
- Rule: Set a label's font with font= on the widget, because option_add("*Font") overrides a style's font; check every style change in a capture
- Source: handoff-rule of run 20261214-230924-74cf4c#ec7eedb034

## L-75 — 2026-12-15 — [crew-builder-ui] A watcher violation named a window that was not ours => rule:
- What: [crew-builder-ui] A watcher violation named a window that was not ours => rule: before chasing a violation, read the flagged process's start time and parent with Win32_Process.
- Why: check4 flagged the owner's Spotify (pid 13948): `checks/_watch.py` `_grow` adopted it because its long-dead parent's pid 28520 had been reused by a suite worker; the fault was the watcher's, not the role's code, and a rerun was clean
- How to apply: before chasing a violation or a red step, ask whose it is: read the flagged process's CreationDate and ParentProcessId with `Get-CimInstance Win32_Process -Filter "ProcessId=<pid>"`, and for a red test check whether another role's package changed under the run (mtimes, its handoff's Requests)
- Rule: When a check or the watcher goes red mid-run, find out whose it is (other roles' package mtimes and Requests, the flagged process's start time and parent) before reading your own code
- Source: handoff-rule of run 20261214-230924-74cf4c#e6ef66462f

## L-76 — 2026-12-15 — [crew-builder-ml] Under LOWO the selection score left out dies, so 6 wafer-const
- What: [crew-builder-ml] Under LOWO the selection score left out dies, so 6 wafer-constant noise features (5.75 per fold) got in, and at 30,000 rows R2 was -2.85 where leaving wafers out gives 0.60 => rule: the selection score leaves out the unit the outer scheme holds out (the wafer under LOWO), falling back to dies only when the training rows hold fewer than 3 wafers.
- Why: under LOWO a die-out selection score let the wafer's other dies vouch for a wafer-constant feature: on 8 wafers of 1-8 dies with 6 wafer-constant noise features, noise per fold 5.62 and RMSE 2.258 against 2.00 and 1.237 with wafers left out; at 30,000 rows noise 5.75 -> 2.12 and R2 -2.848 -> 0.604 (run 20261215-000042-0d16b9)
- How to apply: `semlab/ml/validate.py` `_selection_units` picks the units the score leaves out: wafers (`PreparedData.selection_outer`) when the training rows hold 3 or more, else dies, else rows, each fallback with a fold note; `alpha_by="scheme"` uses the same units (`_alpha_units`); a new scheme or score names its held-out unit and gets a 30,000-row contrast in test_scale (`UnseenWaferScaleTest`)
- Rule: The selection score leaves out the unit the outer scheme holds out (the wafer under LOWO), falling back to dies only when the training rows hold fewer than 3 wafers
- Source: handoff-rule of run 20261215-000042-0d16b9#9b187a8185

## L-77 — 2026-12-15 — [crew-builder-ml] The bootstrap tested `sst > 0` on syy - sy^2/N, and a one-die
- What: [crew-builder-ml] The bootstrap tested `sst > 0` on syy - sy^2/N, and a one-die wafer drawn 3 times gave sst = 1.6e-16 of syy and r2_lo = -7e11 => rule: a variance computed from sums is compared against a relative tolerance (1e-12 of the raw sum of squares), never against 0.
- Why: in the bootstrap CI a resample that drew a one-die wafer 3 times at DIE level had sst = 1.6e-16 of syy; `sst > 0` let it through and r2_lo became -7.08e11; with the relative test r2_lo is -1.216 and the 4 % of resamples left out are named in a warning (run 20261215-000042-0d16b9)
- How to apply: compare a variance computed from sums against `_SST_REL_TOL` (1e-12) times the raw sum of squares, as `semlab/ml/validate.py` `_bootstrap_ci` does; give NaN below it and warn with the share left out; never test a difference of sums with `> 0` or `== 0`
- Rule: Compare floating results with a tolerance, never exactly: a variance from sums against 1e-12 of the raw sum of squares, an argmin shared by two routes as the first within 1e-10 of the lowest, an is-not-below of one model by two routes with a relative margin
- Source: handoff-rule of run 20261215-000042-0d16b9#0caaf0d023

## L-78 — 2026-12-15 — [crew-builder-data] The project care area for `carearea=None` was first taken fr
- What: [crew-builder-data] The project care area for `carearea=None` came from whichever summaries existed, so one call answered "" before a csv was summarised and "LE500" after => rule: a default that resolves from stored state must not depend on which caches or summaries happen to exist; compute it from all sources (summarise what is missing) or refuse
- Why: `carearea=None` resolved from the summaries that existed, so the same call gave "" before a csv was summarised and "LE500" after, and a project alignment saved early became invisible (run 20261214-235808-618ee0)
- How to apply: compute a default that reads stored state from all sources (summarise any csv not yet summarised, as `store._project_carearea` does) or raise DataError naming the choices; test the call before and after a summary
- Rule: Compute a default that reads stored state from all sources or refuse, never from whichever caches or summaries exist
- Source: handoff-rule of run 20261214-235808-618ee0#ac68785d7a

## L-79 — 2026-12-15 — [crew-builder-data] The union-features stacked frame silently split a group (new
- What: [crew-builder-data] The union-features stacked frame silently split a group (new key, lost alignment) and the builders took points from `g.features[0]` only; both passed every single-csv test => rule: when a function gains a multi-source input, test it with a source that lacks part of the input against the per-source result put together
- Why: with `features="union"`, `location_groups` split a group when one member lacked a feature (new key, lost alignment), and the builders took points from `g.features[0]` only, so that member lost the whole group; every single-csv test passed (run 20261214-235808-618ee0)
- How to apply: when a function gains a multi-source input (a collection frame with SOURCEID), test it with a member that lacks part of the input against the per-source results put together, as test_collections `test_collection_alignments_feed_the_builders` does
- Rule: When a function gains a multi-source input, test it with a source that lacks part of the input against the per-source results put together
- Source: handoff-rule of run 20261214-235808-618ee0#1feaae814d

## L-80 — 2026-12-15 — [crew-builder-data] pandas 3 under `py -3.12` hid a categorical groupby fault th
- What: [crew-builder-data] pandas 3 under `py -3.12` hid a categorical groupby fault that pandas 2.0.3 (the target `.venv`) showed => rule: run a new frame dtype or shape under `.venv\Scripts\python.exe` as well as `py -3.12`, and pass `observed=True` on every groupby whose keys may be categorical
- Why: on `.venv` (pandas 2.0.3) with categorical keys and observed=False every (die, site) combination became a size-0 group and every location group read layout 'site'; under `py -3.12` (pandas 3) the same code passed (run 20261215-001934-75986c)
- How to apply: run tests/data under `.venv\Scripts\python.exe` as well as `py -3.12` after any new dtype or frame shape, and pass `observed=True` on every groupby and pivot_table; the groupby scan step of checks/builder-data.py names one without it
- Rule: Take every pandas result from .venv as well as py -3.12, and pass observed=True on every groupby whose keys may be categorical
- Source: handoff-rule of run 20261215-001934-75986c#3cd691dc31

## L-81 — 2026-12-15 — [crew-builder-data] A fixture with exact positions and two blocks (a second site
- What: [crew-builder-data] A fixture with exact positions and two blocks (a second site 30 units away, spacing 5) made the gap rule take the spacing for jitter, and a 4-die fixture with one extra site biased the pitch fit => rule: give a new position fixture a small seeded jitter and either enough dies or die-relative positions, and check its grid shape (rows x cols) before asserting values
- Why: exact positions in two blocks (a second site 30 units away, spacing 5) made the gap rule take the spacing for jitter, and a 4-die fixture with one extra site biased add_local_coords' pitch fit (test_enters) (run 20261215-001934-75986c)
- How to apply: give a new position fixture a small seeded jitter and either enough dies (as `synth.Real`) or die-relative positions, and assert the grid shape (rows x cols of `position_grid`) before asserting values
- Rule: Give a new position fixture a small seeded jitter and enough dies or die-relative positions, and assert its grid shape first
- Source: handoff-rule of run 20261215-001934-75986c#c7916da299

## L-82 — 2026-12-15 — [crew-builder-ml] The by-hand alpha of a test (RidgeCV's row rule) silently stop
- What: [crew-builder-ml] The by-hand alpha of a test (RidgeCV's row rule) silently stopped matching when the default alpha rule changed, and 4 tests failed only on that => rule: a test that rebuilds a library default by hand pins that setting in its config (`alpha_by="rows"`), so a change of default fails only the tests about the default.
- Why: when D-30 made `alpha_by="scheme"` the default, 4 tests that rebuilt RidgeCV's row rule by hand (test_validate leakage, test_record baselines) failed only on the changed default, not on what they test (run 20261215-001948-e6d384); D-34 repeated it with `prune`, and test_unseen and test_scale contrasts now set `prune=False`
- How to apply: a test that compares against a by-hand rebuild of a library default sets that setting in its config (`ValidationConfig(alpha_by="rows")`, `SelectionConfig(prune=False)`), with a comment saying why; only the tests about the default leave it unset
- Rule: A test that rebuilds a library default by hand pins that setting in its config, so a change of default fails only the tests about the default
- Source: handoff-rule of run 20261215-001948-e6d384#f2079603a9

## L-83 — 2026-12-15 — [crew-builder-ml] The group-out alpha from two exact routes (the batched fit and
- What: [crew-builder-ml] The group-out alpha from two exact routes (the batched fit and the one-feature bincount ridge) picked different alphas where the error curve was flat at the grid's end, and a model equal t [cut here: 35 of 435 characters] => rule: an argmin shared by two numeric routes uses a tie tolerance (first within 1e-10 of the lowest), and an "is not below" comparison of the same model by two routes uses a relative margin.
- Why: the batched group-out fit and the one-feature bincount ridge (`_ridge1_groups`) picked different alphas where the error curve was flat at the grid's end, and a model equal to its baseline showed as "below" it (run 20261215-001948-e6d384)
- How to apply: routes that must agree share one argmin helper, `semlab/ml/validate.py` `_first_min` (the first alpha within `_ALPHA_TIE` = 1e-10 of the lowest error); an "is not below" warning tests `rmse < base * (1 - 1e-9)` (validate.py `_baselines`)
- Rule: Compare floating results with a tolerance, never exactly: a variance from sums against 1e-12 of the raw sum of squares, an argmin shared by two routes as the first within 1e-10 of the lowest, an is-not-below of one model by two routes with a relative margin
- Source: handoff-rule of run 20261215-001948-e6d384#623ba7b00e

## L-84 — 2026-12-15 — [crew-builder-ml] `RidgeCV(alphas=(a,))` raised inside sklearn because it writes
- What: [crew-builder-ml] `RidgeCV(alphas=(a,))` raised inside sklearn because it writes into a one-alpha grid => rule: a one-alpha RidgeCV gets its grid as a list.
- Why: sklearn's RidgeCV writes into its alphas grid, so `RidgeCV(alphas=(a,))` with a one-element tuple raised inside sklearn when D-30 fitted the group-out alpha alone (run 20261215-001948-e6d384)
- How to apply: pass a one-alpha grid as a list, as `semlab/ml/validate.py` `_fit_steps` does: `alphas = [alphas[_first_min(mse)]]  # a list: sklearn writes into a one-alpha grid`
- Rule: A one-alpha RidgeCV gets its grid as a list, because sklearn writes into the grid
- Source: handoff-rule of run 20261215-001948-e6d384#c7875a6060

## L-85 — 2026-12-15 — [crew-builder-ml] My handoff said "the store copies main_feature_rmse into the m
- What: [crew-builder-ml] My handoff said "the store copies main_feature_rmse into the metrics", and main read it as "the result has it". A probe of the unsaved result found no such key => rule: a number the UI draws is put on the result object first; a store copy is said as "stored only" when it is only there.
- Why: the handoff of W3-ml-registry said "the store copies main_feature_rmse into the metrics"; main read it as "the result has it", and a probe of the unsaved `res.metrics` found no such key, while builder-ui's summary needs it before the result is saved (run 20261215-004942-42034f)
- How to apply: put a number the UI draws on `ValidationResult` (`metrics["main_feature_rmse"]` from the `main_feature:<name>` baselines row, NaN without a baseline) and test it on an unsaved result (`tests/ml/test_alpha_main.py` `MainFeatureTest.test_metrics_on_the_result`); in a handoff write "stored only" for a value only `ExperimentStore` holds
- Rule: A number the UI draws is put on the result object first; a value only the store holds is reported as stored only
- Source: handoff-rule of run 20261215-004942-42034f#e6fa9903b0

## L-86 — 2026-12-15 — [crew-builder-ml] An end of the alpha grid read as an ordinary choice. A wider g
- What: [crew-builder-ml] An end of the alpha grid read as an ordinary choice. A wider grid resolved the 3 upper-end folds but validated worse (R2 0.562 -> 0.533) => rule: a grid end gets a note with the inner error's trend there; a warning about a wider grid says "may", and the numbers that tested it are quoted.
- Why: in main's D-30 case (30,000 rows, LOWO, selection none) the chosen alpha sat at the top of the grid in 3 of 8 folds and read as an ordinary choice; the Wide grid (1e-5..1e5) resolved those folds but validated worse, R2 0.5616 -> 0.5325, per-wafer mean RMSE 1.158 -> 1.227 (run 20261215-004942-42034f)
- How to apply: `semlab/ml/validate.py` `_alpha_edge` marks an end of a grid of 3 or more values and its trend ("flat" within `ALPHA_FLAT` = 1e-3 relative MSE of the next value inwards, else "falling"); the fold note, `_edge_warnings` and `FinalModel.alpha_note` say a wider grid "may fit better", and the handoff quotes the numbers of the wider grid that was tried
- Rule: An alpha at an end of its grid gets a note with the inner error trend there; a warning about a wider grid says may and quotes the numbers that tested it
- Source: handoff-rule of run 20261215-004942-42034f#36118b8947

## L-87 — 2026-12-15 — [crew-builder-ui] A PowerShell `.Replace` loop over a one-element array flattene
- What: [crew-builder-ui] A PowerShell `.Replace` loop over a one-element array flattened into a string replaced every "p" with "a" in alignment.py, with no backup; it took a token-by-token restore against the repo vocabulary and the stale pyc => rule: edit source only with the Edit/Write tools, never with shell string replacement.
- Why: there is no git history to restore from; a one-element array flattened into a string turned the replace into a letter swap across the whole of alignment.py, and the file had to be rebuilt by hand from the repo's vocabulary and a stale .pyc
- How to apply: before any scripted or multi-place edit, copy the file to the run's scratch folder; edit with the Edit tool one place at a time, and a script that rewrites a file runs on the copy first and is diffed before it touches the source
- Rule: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Source: handoff-rule of run 20261215-001958-0ebe4a#7f1b7a1654

## L-88 — 2026-12-15 — [crew-builder-ui] The status thread job running pandas beside chart redraws push
- What: [crew-builder-ui] The status thread job running pandas beside chart redraws pushed the Tk stall to 145 ms => rule: a non-urgent thread job waits (debounced) until the search and its drawing jobs are done.
- Why: pandas in a thread job holds the GIL in long stretches; the Alignment status job running beside the search's chart redraws pushed the Tk stall to 145 ms, against a 100 ms ceiling
- How to apply: a job the user did not just ask for (a status table, a summary) is debounced and waits until no search or drawing job is busy (`alignment.py` `_refresh_status` waits for no `BUSY_JOBS`); measure with StallMonitor while the search runs
- Rule: A thread job the user did not just ask for is debounced until no search or drawing job is busy
- Source: handoff-rule of run 20261215-001958-0ebe4a#6681e8d9f2

## L-89 — 2026-12-15 — [crew-builder-ui] Every test passed while the walk showed phantom wafers (catego
- What: [crew-builder-ui] Every test passed while the walk showed phantom wafers (categorical groupby) and an off-by-one band => rule: walk the collection case after any data-shape change and read each chart against the numbers in shots.txt.
- Why: a collection frame has categorical LOTID/WAFERID; under the target's pandas 2.0.3 a groupby without `observed=True` made a phantom "LOT03 / W02" map of empty dies, and a band drew one step left of its line; tests on one-csv fixtures passed and only the walk on sample_data showed both
- How to apply: after a change to the shape of the data a tab reads (a collection, a new key), walk the collection case ("All SEM csv") under `.venv\Scripts\python.exe`, write the numbers each chart should show to shots.txt, and read each capture against them
- Rule: Walk the real application on sample_data at 1280x775 and 2048x1100 under .venv, write the expected numbers to shots.txt first, and read every capture against them before hand-back
- Source: handoff-rule of run 20261215-001958-0ebe4a#be9bf23a7c

## L-90 — 2026-12-15 — [crew-builder-plot] The x axis title was anchored to the canvas bottom (`h - 6k`
- What: [crew-builder-plot] The x axis title was anchored to the canvas bottom (`h - 6k`) and every test used a chart whose plot filled the canvas, so a square plot left it 250 px under its axis and only the walk's screenshot showed it => rule: place a text relative to the rectangle it labels, and test the placement at a tall and a wide canvas as well as the reference size.
- Why: a square plot leaves free space in a tall canvas; the parity x title stood 248 px under its axis at 640x760 and 404 px at 300x700. The wafer and die map widen their view (`fit_equal_aspect`), so their plot fills the canvas and every test passed there (run 20261215-011141-2c090d)
- How to apply: place axis titles from the plot rectangle (`semlab/plot/core.py` `square_rect`, `title_shift`, `_draw_axes(..., full=)`), not from `w` or `h`; tests/plot/test_band_titles.py checks the title's distance to its axis at five canvas sizes, tall and wide included
- Rule: Place a text from the rectangle it labels and the labels actually drawn there, and test it at a tall and a wide canvas as well as the reference
- Source: handoff-rule of run 20261215-011141-2c090d#4ef85c35e9

## L-91 — 2026-12-15 — [crew-builder-plot] The band took positions 0..n-1 while its series had x = 1..4
- What: [crew-builder-plot] The band took positions 0..n-1 while its series had x = 1..4; the gallery only used category positions, where both agree => rule: when a mark is drawn by index, test it with series that carry x not starting at 0.
- Why: the "Wafers needed" band was drawn at positions 0..3 under a line at x 1..4, so the band polygon began at 48 px instead of 159 px; the gallery's category charts have x = 0..n-1, where index and x agree, so nothing showed it (run 20261215-011141-2c090d)
- How to apply: take a mark's x from its series (`semlab/plot/line.py` `band_points(band, series)`), and give every test of an index-placed mark series with x = 1..n or uneven x, plus a NaN in x (tests/plot/test_band_titles.py)
- Rule: Test a mark drawn by index with series whose x does not start at 0
- Source: handoff-rule of run 20261215-011141-2c090d#62aba9b5fe

## L-92 — 2026-12-15 — [crew-builder-data] The fix named three dataset.py callers of die_aggregate. Str
- What: [crew-builder-data] The fix named three dataset.py callers of die_aggregate; the new test on a copy without the fix showed only its direct callers saw phantom dies => rule: to say whether shipped numbers were wrong, run the new test against a copy of the old code under the target interpreter instead of reasoning from call sites
- Why: the fix named three dataset.py callers as at risk; on a scratch copy with the 29 observed=True stripped, only die_aggregate failed ("64 != 20"): the builders `_norm()` the keys to text first, so their numbers were never wrong (run 20261215-011131-6e532a)
- How to apply: copy the old code to scratch, strip the fix, run the new test there under `.venv`, and report which tests fail as the answer to "could shipped numbers have been wrong"
- Rule: To say whether shipped numbers were wrong, run the new test against a copy of the old code under the target interpreter
- Source: handoff-rule of run 20261215-011131-6e532a#2adacd5306

## L-93 — 2026-12-15 — [crew-builder-data] pandas 2.0.3 materialises unobserved categories in size/agg/
- What: [crew-builder-data] pandas 2.0.3 materialises unobserved categories in size/agg/unstack but not in iteration, `.indices` or ngroup => rule: probe which groupby operations a dtype fault reaches before ranking the call sites; fix all of them anyway, since observed=True costs nothing on text keys
- Why: on pandas 2.0.3 with categorical keys, size/agg/mean/unstack materialise unobserved categories, while iteration, `.indices`, ngroups and ngroup() do not; so tem_coverage and die_codes were right and die_aggregate was wrong (run 20261215-011131-6e532a)
- How to apply: probe each groupby operation on a two-lot categorical frame (test_observed's fixture) to rank the call sites, then pass observed=True on all of them anyway
- Rule: Take every pandas result from .venv as well as py -3.12, and pass observed=True on every groupby whose keys may be categorical
- Source: handoff-rule of run 20261215-011131-6e532a#3a0b5cabd8

## L-94 — 2026-12-15 — [crew-steward] Three always topics of 7 do-first lines each got 5 of 23 lines in
- What: [crew-steward] Three always topics of 7 do-first lines each got 5 of 23 lines into the role's brief, so the rule the main wanted in every run would have been cut => rule: after a digest apply, run `crew skills <role>` and keep the always do-first lists short enough that each says "in the brief of every run"; prefer two always topics of about 3 short lines each.
- Why: the brief gives the do-first lists of all always topics together about 1,600 characters (crewlib/brief.py SHARES "every"); in the builder-ui digest three always lists of 7 lines got 5 of 23 lines in, so the line the main wanted in every run was cut without any error
- How to apply: give a role at most two always topics with about 3 short do-first lines each, run `crew skills <role>` after the apply and read for each always skill "its do-first list is in the brief of every run"; shorten or drop `always` until both say so
- Rule: Give a role at most two always topics of about three short do-first lines, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Source: handoff-rule of run 20261215-011331-b9c671#9ea75fb6e5

## L-95 — 2026-12-15 — [crew-steward] I set rule texts with `--set-rule` after the apply, and the skill
- What: [crew-steward] I set rule texts with `--set-rule` after the apply, and the skills' references then read as stale => rule: run `--set-rule` / `--index` for the role's lessons before `--plan --apply`, or apply again after them.
- Why: `--plan --apply` copies each lesson as docs/lessons.md reads at that moment into the skill's references/lessons.md; a `--set-rule` after it leaves the references "as docs/lessons.md read before", and `crew skills <role>` reports them as stale (builder-ui digest, run 20261215-011331-b9c671)
- How to apply: in a digest, fill stubs and run `--set-rule` per lesson and `--index` before `crew skills <role> --plan --apply`; when a rule text changes later in the run, run `--plan --apply` once more
- Rule: Set rule texts and run --index for the role lessons before --plan --apply, or apply again after them
- Source: handoff-rule of run 20261215-011331-b9c671#50043dfe80

## L-96 — 2026-12-15 — [crew-qa] The first window-free baseline flagged every quiet sample as loaded: 1
- What: [crew-qa] The first window-free baseline flagged every quiet sample as loaded: 1 ms sleeps come back about 15 ms late on Windows (timer tick 15.6 ms) at 2 % CPU => rule: judge a window-free baseline by machine CPU % and by lateness above two ticks (32 ms), never by one tick.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-012410-ec25f7#ea0fec593d

## L-97 — 2026-12-15 — [crew-qa] A sparse text column in the fixture (NOTE, empty in its first 50 rows)
- What: [crew-qa] A sparse text column in the fixture (NOTE, empty in its first 50 rows) showed that the loader's 50-row role guess turns text into an all-NaN feature and loses it from the inference output => rule: fixtures carry one sparse text column so role detection is tested beyond its sample.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-012410-ec25f7#298189ff70

## L-98 — 2026-12-15 — [crew-qa] An acceptance line the product cannot meet would have left the role ch
- What: [crew-qa] An acceptance line the product cannot meet would have left the role check red for every role => rule: give it a test of its own with `@unittest.expectedFailure` and a docstring naming the role, so the check stays OK and the fix shows up as an unexpected success.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-012410-ec25f7#56fbd18f10

## L-99 — 2026-12-15 — [crew-builder-data] The first warm read after a load that corrected the roles pa
- What: [crew-builder-data] The first warm read after a load that corrected the roles parsed every csv again (2.85 s for 20 members), because the Workspace stores the corrected roles and the cache key includes the roles => rule: when a load changes anything that goes into the cache key, store the result under the new key as well, and run the bench with several warm reads to see it
- Why: `Workspace.load_sem` stored the corrected roles and the cache key includes the roles, so the first warm read after the load parsed every csv again: 2.85 s for 20 members against a 2 s budget (run 20261215-014430-d8aec1)
- How to apply: when a load changes anything that goes into the cache key (roles, name map), store the result under the new key as well, and run the bench with several warm reads in a row, not one
- Rule: When a load changes anything in the cache key, store the result under the new key too and bench several warm reads
- Source: handoff-rule of run 20261215-014430-d8aec1#66ad0c8c9e

## L-100 — 2026-12-15 — [crew-builder-data] pandas reads TRUE/FALSE next to empty cells as Python boolea
- What: [crew-builder-data] pandas reads TRUE/FALSE next to empty cells as Python booleans, which `pd.to_numeric` turns into 1.0/0.0, so a parse-failure test calls them numbers => rule: check object columns for bool cells separately before calling a column numeric
- Why: pandas reads TRUE/FALSE next to empty cells as Python booleans, and pd.to_numeric turns them into 1.0/0.0, so a parse-failure count called a boolean column numeric (run 20261215-014430-d8aec1)
- How to apply: count bool cells as text before calling a column numeric, as `schema.text_cells` does, and keep a TRUE/FALSE case in test_text_columns
- Rule: Count bool cells as text before calling a column numeric
- Source: handoff-rule of run 20261215-014430-d8aec1#9f718b681c

## L-101 — 2026-12-15 — [crew-builder-ui] `Tcl_AsyncDelete` aborted a later test because a destroyed roo
- What: [crew-builder-ui] `Tcl_AsyncDelete` aborted a later test because a destroyed root left in a garbage cycle was collected by `gc` in another thread (the watcher, a job thread), so Tcl was deleted off its creating thread => rule: every Tk root is kept by `semlab.ui.tkthread` from creation and let go only on its own thread after a gc there; no Tk object is put in a job's arguments or result.
- Why: the role's check died intermittently with `Tcl_AsyncDelete: async handler deleted by the wrong thread` and no test result; W3-ui-flow found a destroyed root whose last reference sat in a garbage cycle (a chart's photo list, a bound method stored on a widget) freed by the next test's watcher thread. The control child with the keeper off aborts; with `semlab/ui/tkthread.py` 4 full suites and 9 partial runs had no crash (run 20261215-012318-52892a)
- How to apply: make every `tk.Tk` through `App` or `background.make_background`, which call `tkthread.keep(root)` right after creation; `tkthread.release()` runs on the root's own thread after destroy (last close step of `App.close`); job functions get plain data, never a widget, Variable, PhotoImage or a tab's bound method; `tests/ui/test_tkthread.py` with `_tk_cycle_child.py` holds it
- Rule: Keep every Tk root in semlab.ui.tkthread from creation and release it on its own thread; no Tk object in a job's arguments or result
- Source: handoff-rule of run 20261215-012318-52892a#1cb8a38116

## L-102 — 2026-12-15 — [crew-builder-ui] Each fix of the 1280 Alignment layout moved "Too small" to ano
- What: [crew-builder-ui] Each fix of the 1280 Alignment layout moved "Too small" to another chart (fit, then die map; at 2048 the pooled line did it) => rule: after a layout change, walk both sizes and read every chart of every step, including the transient lines (pooled best, suggestions, options open).
- Why: in W3-ui-flow each 1280x775 fix of the Alignment layout moved "Too small" to another chart (the fit, then the die map; at 2048 the pooled line took a row), and it took ten walks (walk1..walk10); two runs later (W3-ui-models) the Positions diagram and the die map still read "Too small" at 1280, because each walk was read for the chart just changed (runs 20261215-012318-52892a, 20261215-025647-35ffeb)
- How to apply: after a layout change, open every capture of the tab at 1280x775 and 2048x1100 and write each chart's state in shots.txt, the transient states too (pooled best, suggestions, options open, status table shown); "Too small" anywhere at the reference size is a failed walk, fixed before hand-back, not a line under left
- Rule: Read every chart of every capture of the tab at both sizes, not only the one changed; "Too small" at 1280x775 fails the walk
- Source: handoff-rule of run 20261215-012318-52892a#5f112b20ae

## L-103 — 2026-12-15 — [crew-builder-ui] The All SEM csv pool listed 3 of 12 features while every test
- What: [crew-builder-ui] The All SEM csv pool listed 3 of 12 features while every test passed, because the tests use one csv => rule: check the brief's numbers in the walk on the collection, not only on a single csv.
- Why: in W3-ui-flow walk1 on the All SEM csv collection showed 3 of the 12 features in the Model pool (features common to every csv) while every test passed, because the tests load one csv; the expected "12 in the pool" written in shots.txt before the walk caught it, and `prepare_table` now loads collections with `features="union"` (run 20261215-012318-52892a)
- How to apply: write the brief's numbers into shots.txt before the walk, and walk the collection (All SEM csv) as well as a single csv; a number that differs is a finding to fix before any layout work
- Rule: Walk the real application on sample_data at 1280x775 and 2048x1100 under .venv, write the expected numbers to shots.txt first, and read every capture against them before hand-back
- Source: handoff-rule of run 20261215-012318-52892a#4a6d4812a0

## L-104 — 2026-12-15 — [crew-builder-ui] Two suggestion buttons per line widened column 0 beyond the 12
- What: [crew-builder-ui] Two suggestion buttons per line widened column 0 beyond the 1280 window and cut every right-hand button => rule: content in a weight-0 grid column must fit the narrowest window; check the right edge of each 1280 capture.
- Why: in W3-ui-flow the Alignment suggestions put two buttons per line in a weight-0 grid column; at 1280 the column grew past the window and cut every button on the right of the tab, which no test reads (run 20261215-012318-52892a)
- How to apply: size content of a weight-0 grid column (button rows, suggestion lists, labels without wraplength) for the 1280 window at 125 %, one button per line or wrapped; Read the right edge of every 1280 capture
- Rule: Fit a weight-0 column, a toolbar and a table's leading columns inside 1280 at 125 %: free text last, a second toolbar row
- Source: handoff-rule of run 20261215-012318-52892a#4b86cb9ae5

## L-105 — 2026-12-15 — [crew-builder-data] The E-131 build followed a rule main wrote ("any text makes
- What: [crew-builder-data] My handoff called main's E-131 rule ("any text makes a column not a feature") the owner's, and the cost I noted under left was the sign it was wrong => rule: attribute a rule to the decision that set it (D-number or main), never to the owner unless it quotes the owner; when a rule removes real data, raise a Request to main in the same run
- Why: the E-131 build followed main's rule "any text makes a column not a feature" and the handoff called it the owner's; the cost noted under left (one ERR removes a feature for a whole wafer) was the sign the rule was wrong, and D-33 replaced it one run later (run 20261215-015855-03e724)
- How to apply: in a handoff name the D-number or main as a rule's source, the owner only with a quote; when a cost you note shows a rule drops real data, write it as a Request to main in the same run, not under left
- Rule: Attribute a rule to the decision that set it, and raise a Request to main in the same run when it removes real data
- Source: handoff-rule of run 20261215-015855-03e724#2ce2a750ca

## L-106 — 2026-12-15 — [crew-builder-data] Reading every non-key column over the whole file put to_nume
- What: [crew-builder-data] Reading every non-key column over the whole file put to_numeric on text columns and cost 0.04 s per 30,000-row csv. Reading each distinct value once (`pd.factorize`) brought the load back to 0.137 s => rule: when a per-cell parse widens to text columns, parse distinct values and map back by code, and bench before and after
- Why: reading every non-key column over the whole file put to_numeric on text columns: 0.171 s per 30,000-row csv against 0.132 s before; reading each distinct value once with `pd.factorize` brought it to 0.137 s (run 20261215-015855-03e724)
- How to apply: when a per-cell parse widens to text columns, parse the distinct values and map back by code (`semcsv._read_column`), and bench `load_sem_csv` on 30,000 rows x 44 columns before and after
- Rule: When a per-cell parse widens to text columns, parse distinct values once and map back by code, and bench before and after
- Source: handoff-rule of run 20261215-015855-03e724#b89f38afa3

## L-107 — 2026-12-15 — [crew-builder-data] qa's D8 test counted warnings holding "7"; my first refusal
- What: [crew-builder-data] qa's D8 test counted warnings holding "7"; my first refusal message named only coordinates and broke it, though the row number is what the reader knows the alignment by => rule: a message that replaces grid numbers with coordinates keeps the numbers the user saw ("Row 7 ... on the grid it was found on") beside the new ones
- Why: qa's D8 test counted warnings holding "7"; the first refusal message named only coordinates and broke it, though the row number is what the reader knows the alignment by (run 20261215-021324-531f81)
- How to apply: when a message gains coordinates, keep the grid numbers the user saw beside them ("(Row 7, forward, offset +2 on the grid it was found on)"), and Grep tests/ (e2e too) for asserts on the old text
- Rule: A message that adds coordinates keeps the grid numbers the user saw beside them
- Source: handoff-rule of run 20261215-021324-531f81#842fd42f2a

## L-108 — 2026-12-15 — [crew-builder-data] The first anchored search built an anchor (np.median, datacl
- What: [crew-builder-data] The first anchored search built an anchor (np.median, dataclasses.replace) for each of 900 candidates and cost +14 ms (40 %); caching each series' coordinates once brought it to +1-3 ms => rule: per-candidate work in the search is computed per series and reused, and benched against the old path (origin NaN) before hand-back
- Why: building an anchor (np.median, dataclasses.replace) for each of 900 candidates cost +14 ms (40 %) per search; caching each series' coordinates once (`coords_of` in search_alignment) brought it to +1-3 ms (run 20261215-021324-531f81)
- How to apply: compute what depends only on the series once per series and reuse it per candidate; bench the search against the old path (grid origin NaN) before hand-back
- Rule: Compute per-candidate search work once per series and bench it against the old path
- Source: handoff-rule of run 20261215-021324-531f81#3a8d8cfd0b

## L-109 — 2026-12-15 — [crew-builder-data] A frozen spec used as a dict key would have merged two wafer
- What: [crew-builder-data] A frozen spec used as a dict key would have merged two wafers whose specs have equal numbers but different anchors => rule: when a dataclass field is kept out of equality, group by its full serialisation (`to_json()`), never by the object
- Why: `AlignmentSpec.anchor` is `field(compare=False)`, so two specs equal in numbers but anchored at different places compare and hash alike; used as a dict key they would have merged two wafers (run 20261215-021324-531f81)
- How to apply: when a dataclass field is kept out of equality, group by the full serialisation (`spec.to_json()`, as `dataset._by_spec` does), never by the object
- Rule: Group by to_json() when a dataclass field is kept out of equality, never by the object
- Source: handoff-rule of run 20261215-021324-531f81#60a7ad2302

## L-110 — 2026-12-15 — [crew-builder-ui] walk1 at 1280x775 showed the new Predict page with a "Too smal
- What: [crew-builder-ui] walk1 at 1280x775 showed the new Predict page with a "Too small" wafer map and an Output table with no rows, while all 11 new tests passed => rule: a new page gets its 1280 walk before its tests are called done; fold lists and notes on a short tab first.
- Why: in W3-ui-tabs-c the 11 new Predict tests passed while walk1 at 1280x775 showed a "Too small" wafer map and an Output table with no rows; the run-list fold, the notes fold and the one-line Output toolbar came from that walk (run 20261215-021305-91c45e)
- How to apply: walk a new page or tab at 1280x775 before calling its tests done; on a short tab fold lists to one line and notes to the first ("Show runs", "All 6 notes") before a chart is shrunk
- Rule: Read every chart of every capture of the tab at both sizes, not only the one changed; "Too small" at 1280x775 fails the walk
- Source: handoff-rule of run 20261215-021305-91c45e#9eed461c60

## L-111 — 2026-12-15 — [crew-builder-ui] The run list folded at 2048x1100 too, because `theme.px(800)`
- What: [crew-builder-ui] The run list folded at 2048x1100 too, because `theme.px(800)` is 1000 real px at the owner's 125 % and the tab is about 915 => rule: set fold thresholds from the real tab heights the walk measures, not from window sizes in 100 % px.
- Why: the Experiments run list folded at 2048x1100 as well as at 1280, because `theme.px(800)` is 1000 real px at the owner's 125 % and the tab there is about 915 px high; `LIST_FOLD_HEIGHT` is 640 now (run 20261215-021305-91c45e)
- How to apply: read the tab's real height at both sizes in the walk (`frame.winfo_height()`), choose the threshold between the two, compare against `theme.px(THRESHOLD)`, and write both heights in the handoff
- Rule: Set fold thresholds from the tab heights the walk measures at 125 %, not from window sizes in 100 % px
- Source: handoff-rule of run 20261215-021305-91c45e#ac02d89850

## L-112 — 2026-12-15 — [crew-builder-ui] The per_wafer walk gave RMSE 1.71 against truth until the shif
- What: [crew-builder-ui] The per_wafer walk gave RMSE 1.71 against truth until the shifted wafer's csv was re-aligned, and "Use this alignment" first stored the in-use row again => rule: in a walk, read every "to check" status row and act on it as the owner would, before reading the model's numbers.
- Why: in W3-ui-tabs-c the per_wafer walk gave RMSE 1.71 (then 0.69) against truth.json until the shifted LOT01 W02 (R2 0.003, "to check") was re-aligned to offset +4; "Use this alignment" first stored the in-use row again because the in-use candidate was preselected. W3-ui-models then made "Use own best" one step (run 20261215-021305-91c45e)
- How to apply: in a walk, read the Alignment status card first and act on each "to check" row as the owner would (re-align, Use own best), then read the Model and Predict numbers against shots.txt
- Rule: In a walk, act on every "to check" status row as the owner would before reading the model's numbers
- Source: handoff-rule of run 20261215-021305-91c45e#197093d6fc

## L-113 — 2026-12-15 — [crew-builder-ui] I named a widget's test-hook method `state` on a ttk.Frame sub
- What: [crew-builder-ui] I named a widget's test-hook method `state` on a ttk.Frame subclass; the shadow scan caught it => rule: a widget's test hook is `page_state` / `test_state`, never a ttk method name.
- Why: in W3-ui-tabs-c `PredictPage.state` on a ttk.Frame subclass shadowed ttk's `state()`; the shadow scan caught it before the check and it became `page_state` (run 20261215-021305-91c45e)
- How to apply: name a widget's test hook `page_state` (widgets) or `test_state` (tabs), and run shadow_scan.py after adding a method or attribute to a widget subclass
- Rule: Never name a widget-subclass attribute after a tkinter internal (_options, state, _w, _name, tk, children, master)
- Source: handoff-rule of run 20261215-021305-91c45e#5f679472f9

## L-114 — 2026-12-15 — [crew-builder-data] My first sample_data comparison failed on 9 % of rows that h
- What: [crew-builder-data] My first sample_data comparison failed on 9 % of rows that had nothing to do with numbering: groups exist on the csv alone that the collection does not have, and I had aligned them on one side only => rule: a "same as the csv alone" comparison gives both sides the same alignments, and a difference is first sorted into numbering vs which groups exist before it is called a fault
- Why: the first sample_data comparison failed on 9 % of rows (3,050 of 33,050): LOT01_grid's groups B and C exist on the csv alone but not on the collection (D-25), and had been aligned on one side only (run 20261215-024308-694bc6)
- How to apply: in a "same as the csv alone" test give both sides the same alignments (group A only, as test_output_rowcol does), and sort any difference into numbering vs which groups exist before calling it a fault
- Rule: A same-as-the-csv-alone comparison gives both sides the same alignments and sorts a difference into numbering or groups before calling it a fault
- Source: handoff-rule of run 20261215-024308-694bc6#667fa766ec

## L-115 — 2026-12-15 — [crew-builder-data] The old `fake_prediction` is built from ROW/COL, so it diffe
- What: [crew-builder-data] The old `fake_prediction` is built from ROW/COL, so it differs between frames by construction => rule: a test comparing outputs across selections uses a prediction made from the measured values and the die, never from grid numbers
- Why: `fake_prediction` in test_inference is built from ROW/COL, so its values differ between frames by construction, and a comparison across selections would fail on the fixture, not on the code (run 20261215-024308-694bc6)
- How to apply: in a test comparing outputs across selections, make the prediction from the measured value and the die (test_output_rowcol `_prediction`), never from grid numbers
- Rule: A test comparing outputs across selections makes its prediction from measured values and the die, never from grid numbers
- Source: handoff-rule of run 20261215-024308-694bc6#0cee725972

## L-116 — 2026-12-15 — [crew-builder-plot] Bar value labels were placed in the plot and the margin mask
- What: [crew-builder-plot] Bar value labels were placed in the plot and the margin mask cut them, so "-1.24" read ".24"; no test looked at a label's extent against the plot => rule: for every text drawn beside a mark, test that its bbox lies inside the area that shows it, at 240 px wide as well as the reference.
- Why: the value labels "1.86" and "-1.24" were cut at 200, 240 and 250 px wide, so a negative coefficient read as a positive one; tests counted labels and never compared a label's extent with the plot (run 20261215-023534-aa765d)
- How to apply: a text beside a mark is whole or absent: draw it only when it fits (`semlab/plot/bar.py` `_labels_fit`, `_share_shown`; the hover keeps the value); tests/plot/test_ticks_labels.py and test_fit.py `text_faults` assert each text's bbox inside its area at 240, 320 and 480 px
- Rule: Test a text rule on every widget class and at 240 px wide: each text beside a mark lies whole inside the area that shows it, or is not drawn
- Source: handoff-rule of run 20261215-023534-aa765d#863dad2594

## L-117 — 2026-12-15 — [crew-builder-plot] The y title was placed from the first-guess tick labels, and
- What: [crew-builder-plot] The y title was placed from the first-guess tick labels, and the square plot then got wider labels ("20.0" against "20") => rule: measure labels on the rectangle they will be drawn beside, and place a title from the labels actually drawn.
- Why: the first layout guessed tick labels on the full rectangle; the square plot then drew other ticks ("20.0" against "20"), and the y title "Predicted" stood 5 px over its labels at 300x700 (run 20261215-023534-aa765d)
- How to apply: `semlab/plot/core.py` `_layout_rect` measures the y tick labels a second time on the rectangle they stand beside, and `_draw_axes` puts the y title 4 k left of the widest label drawn
- Rule: Place a text from the rectangle it labels and the labels actually drawn there, and test it at a tall and a wide canvas as well as the reference
- Source: handoff-rule of run 20261215-023534-aa765d#eb44c3ac7d

## L-118 — 2026-12-15 — [crew-steward] An inline Bash call with `--set-rule ... "<role> ..."` was refuse
- What: [crew-steward] An inline Bash call with `--set-rule ... "<role> ..."` was refused by the owned-path guard, which read `<role>` as a redirect => rule: put rule texts in a scratch script file and run it, never inline.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-025701-b7704f#4a24a14ad6

## L-119 — 2026-12-15 — [crew-steward] I edited a skill's description in SKILL.md and the next `--plan -
- What: [crew-steward] I edited a skill's description in SKILL.md and the next `--plan --apply` reset it to the plan's when => rule: change a description through the topic's `when` in plan.json, never in SKILL.md alone.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-030148-cfe7e7#4e6ef466ec

## L-120 — 2026-12-15 — [crew-builder-ml] The scan's five groupbys were all on keys already turned into
- What: [crew-builder-ml] The scan's five groupbys were all on keys already turned into text, so they changed nothing. The real difference was one step earlier: a categoric [cut here: 118 of 518 characters] => rule: when a dtype hazard is reported at a groupby, test the whole path from the caller's column to the label, with the same frame both plain and categorical (unused categories, float categories), and compare results field by field.
- Why: `observed=True` on the five groupbys the scan named (curve.py, imgfeat.py, validate.py) changed no number, as their keys were text already; the fault sat in `validate._label_strings`, where a categorical XINDEX of floats gave die labels "L|W|0.0|-2.0" against "L|W|0|-2", so `worst_group` changed and `predict_report` said 'wafer' for training dies (2 of 8 new tests failed on the old code; run 20261215-031055-cfd71d)
- How to apply: build the same frame plain and categorical (tests/ml/test_categorical.py `_categorical(df, site, xy_float)`: unused categories in reversed order, float XINDEX/YINDEX) and compare the results with `_same_result` field by field to 1e-12, over every scheme, the wafer curve, the permutation test and `predict_report`
- Rule: When a dtype hazard is reported at a groupby, test the whole path from the caller column to the label with the same frame plain and categorical, and compare results field by field
- Source: handoff-rule of run 20261215-031055-cfd71d#b91f584c93

## L-121 — 2026-12-15 — [crew-builder-ml] On per_wafer, auto selection reported "3 features", but that c
- What: [crew-builder-ml] On per_wafer, auto selection reported "3 features", but that came from the |r| ranking placing the true SITE_AVG_CD 3rd; without one die it fell to 6th and 5 noise features came in with it => rule: when judging a selection result, read where each true feature sits in the ranking and the inner error per k, and rerun with the smallest group left out.
- Why: on qa's per_wafer table (LOWO, auto) "3 features" rested on the |r| ranking placing SITE_AVG_CD 3rd; without the one-die wafer LOT03-W01 it ranked 6th and auto kept 8 (5 noise, EDGE_LWR_L1 -0.30), and the folds holding out small wafers kept 5 or 8; this led to D-34's backward pruning (run 20261215-031055-cfd71d)
- How to apply: before reporting a selection, give each true feature's rank in the |r| ranking (`select._auto_prefix`), the inner error per k and `k_ranked` / `pruned` per fold; rerun with the smallest wafer or die left out and quote both; `validate._unstable_warnings` names a final feature fewer than half the folds picked
- Rule: Judge a selection result by where each true feature ranks and the inner error per k, and rerun with the smallest group left out
- Source: handoff-rule of run 20261215-031055-cfd71d#0a70ac9ce4

## L-122 — 2026-12-15 — [crew-builder-ui] In the Models list, `list_table.select` fired on_select, which
- What: [crew-builder-ui] In the Models list, `list_table.select` fired on_select, which called act_select again: infinite recursion on the first test run => rule: set the selection state before calling a table's `select` from inside its own handler, or select without firing.
- Why: in W3-ui-models `act_select` called `list_table.select`, whose `_selection_changed` fired on_select, which called `act_select` again: infinite recursion on the first test run (run 20261215-025647-35ffeb)
- How to apply: inside a table's own handler set the state the handler compares (`self.sel_name = name`) before calling `select`, and let the click handler return when nothing changed (`semlab/ui/tabs/models.py` `_list_clicked`)
- Rule: Set the state a table's handler compares before calling its select from inside that handler
- Source: handoff-rule of run 20261215-025647-35ffeb#b51ac5ce0e

## L-123 — 2026-12-15 — [crew-builder-ui] walk1 at 1280 put the formula buttons and the status table's R
- What: [crew-builder-ui] walk1 at 1280 put the formula buttons and the status table's R2 / Own best columns off the right edge, while all tests passed => rule: a long free-text column goes last in a table, and a toolbar wider than 1280 at 125 % gets a second row before the tests are called done.
- Why: in W3-ui-models walk1 at 1280 put the Models formula buttons and the Alignment status table's R2 here / Own best columns off the right edge while all 114 tests passed; the status columns were reordered so the long STR label comes last (run 20261215-025647-35ffeb)
- How to apply: put a long free-text column last in a table; give a toolbar wider than 1280 at 125 % a second row; Read the right edge of the 1280 capture before calling the tests done
- Rule: Fit a weight-0 column, a toolbar and a table's leading columns inside 1280 at 125 %: free text last, a second toolbar row
- Source: handoff-rule of run 20261215-025647-35ffeb#96afae3c2b

## L-124 — 2026-12-15 — [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list
- What: [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list => rule: when I add a tab, grep tests/ui for tab counts before running the check.
- Why: in W3-ui-models Models became the seventh tab and the first check run failed in tests/ui/test_app.py, which hard-coded six tabs (`[True] + [False] * 5`) (run 20261215-025647-35ffeb)
- How to apply: after adding a tab to `TAB_SPECS`, grep tests/ui for tab counts (`\* 5`, `n_tabs`, `six`) and update them, or derive them from `len(TAB_SPECS)`, before running the check
- Rule: When you add a tab, grep tests/ui for tab counts before running the check
- Source: handoff-rule of run 20261215-025647-35ffeb#6421d9f59c

## L-125 — 2026-12-15 — [crew-steward] After `--plan --apply` my Writes to three SKILL.md files were ref
- What: [crew-steward] After `--plan --apply` my Writes to three SKILL.md files were refused as changed since read, because the apply had rewritten their descriptions => rule: Read each SKILL.md again after the apply before writing it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-033303-c63ebe#2309ebb760

## L-126 — 2026-12-15 — [crew-builder-ml] I first used the textbook one-standard-error rule (SE of the b
- What: [crew-builder-ml] I first used the textbook one-standard-error rule (SE of the best set's error over the held-out units). On wafers with a TEM offset, that SE (0.21 of an MSE of 0.69) came from the offsets both s [cut here: 56 of 456 characters] => rule: when a rule compares two models on the same held-out units, use the standard error of their paired per-unit difference, and do not read a standard error from fewer than 10 units.
- Why: the unpaired SE of the best set's error over 8 wafers was 0.21 against an inner MSE of 0.69, carried by the wafer offsets both sets share, and pruning dropped the true GLR_BSW_L0 whose removal cost +0.10; the paired SE from 5-9 units still lost a true feature in 3 of 8 folds, from 10 or more none (run 20261215-032233-ba2680)
- How to apply: `semlab/ml/select.py` `_prune_backward` takes the SE of d_u = m_u(smaller set) - m_u(lowest set) with weights n_u/n, margin = max(se, `prune_floor` x lowest), and below `PRUNE_MIN_UNITS` (10) units the floor alone; the per-unit errors come from `unit_errors` / `drop_one_units` on `_GroupLoo` and `_RowLoo`
- Rule: A rule that compares two models on the same held-out units uses the standard error of their paired per-unit difference, and reads no standard error from fewer than 10 units
- Source: handoff-rule of run 20261215-032233-ba2680#0465139207

## L-127 — 2026-12-15 — [crew-builder-ml] Pruning scored the k subsets per step with a fresh solve each,
- What: [crew-builder-ml] Pruning scored the k subsets per step with a fresh solve each, and the scale suite went from 160 s to past the 240 s limit (one test 286 s) => rule: a backward step scores all drop-one candidates from one inverse (downdate), and before handing back I time each test module of the suite against the check's limit.
- Why: pruning first scored the k drop-one subsets of each step with a fresh solve each; the builder-ml check went from 160 s past its 240 s limit, one test_scale test 286 s; with one inverse and one matmul `_RowLoo.drop_one_units` costs 0.16 s per step at k=24 (first version 0.69 s), and the check is at 179 s of 240 s (run 20261215-032233-ba2680)
- How to apply: score all drop-one candidates from one inverse, dropping j as beta - Minv[:, j] beta_j / Minv[j, j] (`drop_one_units` on both scorers, tested equal to `score_many_units` to 1e-9); before hand-back time each tests/ml module and quote the check's total against 240 s; a new slow test goes behind SEMLAB_SLOW
- Rule: A backward step scores all drop-one candidates from one inverse (downdate), and each test module of the suite is timed against the check limit before hand-back
- Source: handoff-rule of run 20261215-032233-ba2680#9a00f98ca2

## L-128 — 2026-12-15 — [crew-builder-ui] walk1 at 1280 showed "Too small" on Alignment and a squeezed E
- What: [crew-builder-ui] walk1 at 1280 showed "Too small" on Alignment and a squeezed Experiments summary while every test passed => rule: a layout change is done only after the 1280 walk is read chart by chart.
- Why: in W3-ui-experiments (run 20261215-034331-9bc012) every test passed while walk1 at 1280x775 showed "Too small" on Alignment's charts and a squeezed Experiments summary; five walks later walk5 showed the die map, positions, fit and candidates all drawn. The same fault as L-102 and L-110, a third run in a row
- How to apply: after any layout change, read every chart of the tab in the 1280x775 capture and write its state in shots.txt; "Too small" there fails the walk and is fixed in the same run
- Rule: Read every chart of every capture of the tab at both sizes, not only the one changed; "Too small" at 1280x775 fails the walk
- Source: handoff-rule of run 20261215-034331-9bc012#6192196970

## L-129 — 2026-12-15 — [crew-builder-ui] A debounce cancelled by hand stayed held, so `wait_idle` never
- What: [crew-builder-ui] A debounce cancelled by hand stayed held, so `wait_idle` never became idle => rule: whoever cancels a debounce timer by hand calls `app.release(key)`.
- Why: `TabBase.debounce` holds its key with `app.hold` until the timer fires; the Experiments notes flush (`_flush_notes`) cancelled the "save" timer by hand with `after_cancel`, so the key stayed held and `wait_idle` waited until its timeout (W3-ui-experiments, run 20261215-034331-9bc012)
- How to apply: run timers through `TabBase.debounce`; code that cancels one itself calls `self.app.release(self.key(name))` right after `after_cancel`, as `semlab/ui/tabs/experiments.py` `_flush_notes` does
- Rule: Run timers through TabBase.debounce: release a timer cancelled by hand with app.release(key), and give work that must follow a continuous gesture a throttle as well
- Source: handoff-rule of run 20261215-034331-9bc012#2b03343ff4

## L-130 — 2026-12-15 — [crew-builder-ui] The Experiments tab, built before the store was open, listed n
- What: [crew-builder-ui] The Experiments tab, built before the store was open, listed nothing after a reopen => rule: a tab that reads the store at build runs its reload through `app.when_ready`.
- Why: the tabs are built before `_after_first_paint` opens the project and its store; an Experiments tab that reloaded in its constructor read no store and listed nothing after the App was closed and reopened (W3-ui-experiments, run 20261215-034331-9bc012; test_experiments test 7 now reopens the App with 2,000 runs)
- How to apply: a tab whose build reads the store, the workspace or the project calls `self.app.when_ready(self.act_reload)` instead of reloading at once (experiments.py, models.py, images.py and registry.py do); a test closes and reopens the App and reads the list back
- Rule: A tab that reads the store or the project at build runs that read through app.when_ready
- Source: handoff-rule of run 20261215-034331-9bc012#7afa8a5594

## L-131 — 2026-12-15 — [crew-builder-ui] The UI's runs sent no "prune", and `ValidationConfig.from_dict
- What: [crew-builder-ui] The UI's runs sent no "prune", and `ValidationConfig.from_dict` reads a missing key as an old record (off) => rule: when ml adds a config field with a back-compat default, the UI sends it explicitly and a test reads it back from the stored config.
- Why: after D-34 every run started from the Model tab went out with pruning off and no error, because the UI built its config without "prune" (W3-ui-experiments, run 20261215-034331-9bc012); D-36's `nested_rank` repeated it: before W3-ui-tabs-e the UI sent no key, so every UI run used the old auto
- How to apply: when builder-ml adds a config field, the Model tab's run config (`semlab/ui/tabs/model.py`, the dict with "prune" and "nested_rank") sends it with its value, and a test reads it back from the store (`rec.config["selection"]["nested_rank"] is True`)
- Rule: Send every ml config field explicitly, a back-compat default included, and have a test read it back from the stored config
- Source: handoff-rule of run 20261215-034331-9bc012#4b7a123496

## L-132 — 2026-12-15 — [crew-builder-ui] A two-line prune note under the bars left 2 of 3 bars at 1280;
- What: [crew-builder-ui] A two-line prune note under the bars left 2 of 3 bars at 1280; one line plus weight 0 on the hidden scatter's row gave 3 of 3 (which of the two mattered is not measured) => rule: a line under a chart is one line on a short tab, and a hidden chart's row weight goes to 0.
- Why: on the Model Result page at 1280x775 (E-161) the two-line prune note took the room of a coefficient bar, 2 of 3 bars were drawn; with the note on one line, cut in the middle with the whole text on hover, and weight 0 on the row of the hidden parity scatter, all 3 showed (W3-ui-experiments, run 20261215-034331-9bc012)
- How to apply: on a short tab a note under a chart is one line cut in the middle (`tooltip.ellipsize_middle`, whole text in a tooltip; model.py `_fit_prune_note`, `_set_line` / `_fit_line`); a chart that is hidden gets `rowconfigure(row, weight=0)` so the shown one takes the height
- Rule: On a short tab keep a line under a chart to one line and give a hidden chart's row weight 0
- Source: handoff-rule of run 20261215-034331-9bc012#e554d04d7e

## L-133 — 2026-12-15 — [crew-qa] The dispatch wanted a feature with ERR to "still train and predict". I
- What: [crew-qa] The dispatch wanted a feature with ERR to "still train and predict". It did both, but only an assertion on the coefficient and on `report["enters"]` showed that the feature had left its location group => rule: an acceptance test for a data fault also asserts how the feature enters the table and recovers its true coefficient, not only that a model runs.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-043442-9c932b#f79bc16f5f

## L-134 — 2026-12-15 — [crew-qa] `qa.py` prints only the tail of unittest's output, so a skip there can
- What: [crew-qa] `qa.py` prints only the tail of unittest's output, so a skip there cannot be named. A verbose rerun outside the check ran without the watcher => rule: name skips from a run of checks/qa.py's own log (ask main for a verbose flag in qa.py) and never run the full e2e suite outside checks/qa.py.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-043442-9c932b#db2d668a57

## L-135 — 2026-12-15 — [crew-qa] The STR table took 0.83 s in a fresh process and 0.96 s inside the sui
- What: [crew-qa] The STR table took 0.83 s in a fresh process and 0.96 s inside the suite on equally quiet baselines => rule: quote a budget's headroom from the suite's own run, since the measurement that counts is taken in that process.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-043442-9c932b#a3ddf97679

## L-136 — 2026-12-15 — [crew-builder-data] The literal 90 % rule merged the structure group into a code
- What: [crew-builder-data] The literal 90 % rule merged the structure group into a code column filled on every row (FSW covered 90.6 % of LAYER_CODE's rows), which I saw only beca [cut here: 75 of 475 characters] => rule: a change to location_groups is compared against the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), and each difference is named before the change counts as done
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-045719-6c7cd3#d666c0de28

## L-137 — 2026-12-15 — [crew-builder-data] Sharing one sort between gap_tolerance and cluster_1d and co
- What: [crew-builder-data] Sharing one sort between gap_tolerance and cluster_1d and counting with integer codes took the STR table from 0.81 to 0.52 s with the same table => rule: speed work on a public step saves the result first and asserts value-for-value equality after each change, and reruns the fixture comparison
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-045719-6c7cd3#72bbc0ff29

## L-138 — 2026-12-15 — [crew-steward] The listing asked for "always" on two lesson skills while the rol
- What: [crew-steward] The listing asked for "always" on two lesson skills while the role already had an always code map, and my R-55 allows two => rule: when the listing suggests always beyond two topics, the code map gives way first and becomes a path-triggered skill, and the handoff says so for main to reverse.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-052418-ec5ce3#631b6b319e

## L-139 — 2026-12-15 — [crew-builder-ui] The Tk canvas re-reads -image on any itemconfigure, so hiding
- What: [crew-builder-ui] The Tk canvas re-reads -image on any itemconfigure, so hiding a slot whose PhotoImage was dropped raised "image doesn't exist" => rule: a hidden canvas image item gets image="" before its photo can be freed, and a slot is painted before it is shown.
- Why: the Images tab's ThumbGrid keeps at most the photos on screen plus 160 recent; a slot hidden with its old -image still set raised "image doesn't exist" once that PhotoImage was dropped, because Tk re-reads -image on any itemconfigure (W3-ui-tabs-d, run 20261215-045803-5c279a)
- How to apply: when a canvas slot goes hidden, `itemconfigure(img, image="", state="hidden")` in one call (`semlab/ui/widgets/thumbgrid.py` `_release_row`); give a reused slot its new image before setting it to normal
- Rule: Blank a hidden canvas image item (image="") before its PhotoImage can be freed, and paint a slot before it is shown
- Source: handoff-rule of run 20261215-045803-5c279a#40495f9729

## L-140 — 2026-12-15 — [crew-builder-ui] A debounce restarted on every scroll event never fired during
- What: [crew-builder-ui] A debounce restarted on every scroll event never fired during a long scroll, so few thumbnails were made => rule: work that must follow a continuous gesture gets a throttle (at least every N ms) as well as the debounce.
- Why: each scroll event restarted the "thumbs" debounce, so during a long scroll of the 20,000-name grid it never fired and few thumbnails were made; with a throttle the test made 252 thumbnails from cell 12000 in 1.23 s with a longest Tk gap of 8.5 ms (W3-ui-tabs-d, run 20261215-045803-5c279a)
- How to apply: a handler of a continuous gesture (scroll, drag, slider) asks at least every N ms and debounces in between, as `semlab/ui/tabs/images.py` `_range_changed` does with `THUMBS_EVERY_MS` (debounce 1 ms when due, else 40 ms); the request before it is superseded
- Rule: Run timers through TabBase.debounce: release a timer cancelled by hand with app.release(key), and give work that must follow a continuous gesture a throttle as well
- Source: handoff-rule of run 20261215-045803-5c279a#e41dc2829b

## L-141 — 2026-12-15 — [crew-builder-ui] The image columns were dropped by ml's max_missing (20 %) when
- What: [crew-builder-ui] The image columns were dropped by ml's max_missing (20 %) when one wafer had no images, and the run said nothing => rule: when the UI joins sparse columns, the readiness line states the missing share and what ml will do with it.
- Why: ml's `ValidationConfig.max_missing` (0.2) drops a feature missing on more than 20 % of rows; when one wafer had no images every IMG_ column was dropped and the run gave no sign (W3-ui-tabs-d, run 20261215-045803-5c279a). In W3-ui-tabs-e a walk with one of two image folders selected got "12 of 24 training dies" and the columns were dropped again, this time said by the line
- How to apply: the readiness line names how many training dies have the joined columns and, under the threshold, that the run would drop them and what to untick (`semlab/ui/tabs/model_jobs.py` `image_readiness`, `MAX_MISSING = 0.2` kept equal to ml's)
- Rule: When the UI joins sparse columns for ml, the readiness line states the missing share and what ml will do with it
- Source: handoff-rule of run 20261215-045803-5c279a#b90c0e7de4

## L-142 — 2026-12-15 — [crew-builder-ui] The walk found five layout faults that every test passed: the
- What: [crew-builder-ui] The walk found five layout faults that every test passed: the zoom digit under the image, a stale selection frame, a one-row folder tree, a size not restored, and a cut title => rule: a new tab is done only after its walk screenshots at 1280 and 2048 are read, and each fault gets a test or state key where one can say it.
- Why: the Images tab's tests passed while the walk showed a zoom digit covered by the image, a stale selection frame, a folder tree one row high at 1280, a remembered size that did not reach the cells (96 px thumbnails in 128 px cells) and a cut title (W3-ui-tabs-d, run 20261215-045803-5c279a)
- How to apply: read all screenshots of the new tab at both sizes (19 per size there); for each fault add an assert where a state can say it, as LargeGridTest now presets size 96 and checks it after the App opens
- Rule: Make the walk check itself: assert each step's preconditions before its shot, and give each fault it finds a test or a test_state key where one can say it
- Source: handoff-rule of run 20261215-045803-5c279a#6b6b31d42e

## L-143 — 2026-12-15 — [crew-builder-ml] I timed one 30k fold before building but found the DIE-level c
- What: [crew-builder-ml] I timed one 30k fold before building but found the DIE-level cost (50 dies x 40: 0.47 s -> 6.95 s at first) only through the test => rule: time the few-rows x many-features case as well as 30k before building a selection change.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-054924-6ae27a#ac42fb4bdd

## L-144 — 2026-12-15 — [crew-builder-ml] A greedy best-of-candidates prune on the honest nested score s
- What: [crew-builder-ml] A greedy best-of-candidates prune on the honest nested score still overfit (inner 0.305 -> 0.101, fold RMSE 1.59) => rule: a step that searches subsets with the score it reports uses a fixed order or a held-out check.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-054924-6ae27a#7456257cb2

## L-145 — 2026-12-15 — [crew-builder-ml] "Smallest k within one SE of the lowest" chose k=1 when the lo
- What: [crew-builder-ml] "Smallest k within one SE of the lowest" chose k=1 when the lowest was a noisy large k => rule: compare k stepwise against the current choice, not against the grid's minimum.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-054924-6ae27a#8dc3df3bb8

## L-146 — 2026-12-15 — [crew-builder-data] The new rule changed two old asserts (detector `''` and `TOP
- What: [crew-builder-data] The new rule changed two old asserts (detector `''` and `TOPO%d` in test_names) that I found by grepping tests/ before running => rule: when a value rule changes (not a column), grep tests/ for literal values of the old rule too, not only names
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-063243-f341f1#ddcca3118c

## L-147 — 2026-12-15 — [crew-builder-ui] check2 failed StallWithRealJobsTest because a Features wafer-m
- What: [crew-builder-ui] check2 failed StallWithRealJobsTest because a Features wafer-map job finished after the switch and drew while hidden (65-89 ms) => rule: a job's on_done for a hidden tab keeps the result and draws it in on_show, in its own slice.
- Why: in W3-ui-tabs-e check2 failed with max over 100 ms on a quiet machine: the maps of 2 wafers drawn hidden held Tk 65-89 ms beside the next tab's paint; after the fix the test gave max 41 ms run alone, twice, and passed check3 and check4, yet at integration it missed its budget again on a quiet machine (switch paint at the 50 ms limit)
- How to apply: a job callback checks `self.visible`; hidden, it keeps the result (`semlab/ui/tabs/features.py` `_map_done` sets `_map_waiting`) and `on_show` draws it one event later through `debounce("map_late", 1, ...)`, so the switch paints first
- Rule: Draw only the page shown and only when its content changed; a hidden tab catches up one event after it is shown
- Source: handoff-rule of run 20261215-054934-e2478c#fe38bc4959

## L-148 — 2026-12-15 — [crew-builder-ui] A tag_bind lambda with a required event argument raised TypeEr
- What: [crew-builder-ui] A tag_bind lambda with a required event argument raised TypeError in a Tk callback, which the App's error list did not record => rule: Tk callbacks of tag_bind and widgets take `e=None`, and a test run uses report_callback_exception that names the callback.
- Why: a tag_bind lambda on the Experiments Summary link took a required event argument; Tk reported a TypeError in a callback, which `App.errors` (filled only by job, bus and `_report_error` errors) did not hold, so the test passed and only the log of img1 named it (W3-ui-tabs-e, run 20261215-054934-e2478c)
- How to apply: write every bound lambda as `lambda e=None: ...` (`semlab/ui/tabs/experiments.py` "ref_link" bindings); read a test run's stderr for "Exception in Tkinter callback"; `semlab/ui/app.py` sets no `report_callback_exception` yet
- Rule: Give every Tk callback of tag_bind and widget bindings a default event argument (e=None), and read a test run stderr for Tk callback errors, which App.errors does not record
- Source: handoff-rule of run 20261215-054934-e2478c#3873de72be

## L-149 — 2026-12-15 — [crew-builder-ui] Two walk steps changed silently (a target label, and a sample_
- What: [crew-builder-ui] Two walk steps changed silently (a target label, and a sample_data folder layout) and the numbers missed shots.txt => rule: the walk asserts the step's preconditions (target offered, folders selected) and stops the step's shot when one fails.
- Why: in W3-ui-tabs-e the app offered "All SEM csv (8 wafers)" where the walk script chose "All SEM csv", so Predict ran on 8 wafers instead of the 2 unseen ones; and sample_data's images became two folders, the script selected one, giving 25 images (expected 50) and 12 of 24 dies, so the D-36 numbers main asked for were not produced (run 20261215-054934-e2478c)
- How to apply: before each step's shot the walk script asserts what the step needs (the target label offered, the folder count selected, the n expected) and writes a failed step as failed, with no shot, instead of shooting what came
- Rule: Make the walk check itself: assert each step's preconditions before its shot, and give each fault it finds a test or a test_state key where one can say it
- Source: handoff-rule of run 20261215-054934-e2478c#bb95ef3c7c

## L-150 — 2026-12-15 — [crew-builder-ui] I edited experiments_jobs.py by script before copying it to sc
- What: [crew-builder-ui] I edited experiments_jobs.py by script before copying it to scratch => rule: copy every file a scripted edit touches into scratch/bak before the script runs, even for one line.
- Why: L-87 (a PowerShell replace that ruined alignment.py, rebuilt by hand with no git history) was already a rule, and in W3-ui-tabs-e the role still ran a script on `semlab/ui/experiments_jobs.py` before copying it, judging a one-line change too small to need the copy (run 20261215-054934-e2478c)
- How to apply: the first line of any script that edits source copies each file it touches to `<scratch>/bak/`; one-line changes included. A rule that recurs after it was taught is a candidate for a guard
- Rule: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Source: handoff-rule of run 20261215-054934-e2478c#c978600331

## L-151 — 2026-12-15 — [crew-steward] My names check of the inbox and the lessons found `report_callbac
- What: [crew-steward] My names check of the inbox and the lessons found `report_callback_exception`, named in L-148's rule as if it existed, nowhere in the code; written into the skill as is, it would have sent the role looking for a hook that is not there => rule: check every code name of a lesson's rule and How against the code too, not only the inbox's, before a skill states it as fact.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-070604-211ab4#a6bad9461f

## L-152 — 2026-12-15 — [crew-builder-plot] E-208 said `set_selected` re-renders the whole map. The prob
- What: [crew-builder-plot] E-208 said `set_selected` re-renders the whole map. The probe showed it already painted only the overlay, at 0.47 ms for 8 maps, so the request's premise was wrong => rule: measure the named path before changing it, and report the before number even when it already meets the budget.
- Why: `WaferMap.set_selected` already repainted only the 'overlay' tag: 0.47 ms median, 0.92 ms worst for 8 maps at user 1.0 (budget 5 ms); the Features tab's 65-89 ms was a hidden draw (L-147), so a rewrite of the map would have fixed nothing (run 20261215-070620-3becf0)
- How to apply: before changing a path a request names, probe it in a cloaked root (a scratch probe: 30 moves, median and worst) and put the before and after numbers in the handoff; when the premise is wrong, say so to the requester with the number
- Rule: Measure the path a change targets before changing it: report its before number, and profile a slow one by phase and by item class hidden
- Source: handoff-rule of run 20261215-070620-3becf0#4fdb536825

## L-153 — 2026-12-15 — [crew-builder-plot] The fit search measured with Tk widths, but the export rende
- What: [crew-builder-plot] The fit search measured with Tk widths, but the export rendered with Pillow widths. The export of a die map that fitted with 1 px to spare then said "Too small" => rule: a decision taken from text widths is taken with the widths of the painter that draws it.
- Why: Tk and Pillow widths of the same text differ by a pixel or two; the export of the die map at 2.15 fitted by Tk widths with 1 px to spare and said "Too small" when Pillow drew it (run 20261215-070620-3becf0)
- How to apply: pass the painter whose widths decide: `semlab/plot/core.py` `_fit_scale(w, h, want, painter=None)` takes the canvas painter by default, and `export_png` passes the Pillow one; any fit, cut or thinning decision reads `p.text_width` of the painter `p` that draws
- Rule: Measure text through the cached text_width of the painter that draws it, never font.measure directly in a draw path
- Source: handoff-rule of run 20261215-070620-3becf0#be2b9fed1d

## L-154 — 2026-12-15 — [crew-builder-plot] A bisection over factors cost 7 layouts and 8-22 ms cold, be
- What: [crew-builder-plot] A bisection over factors cost 7 layouts and 8-22 ms cold, because each new factor brings new Tk fonts. A linear guess from the two ends cost 3-5 layouts and 1.7-4.3 ms => rule: when every try brings new font sizes, count the tries and time the search with cold caches.
- Why: each new factor makes new Tk fonts, and a font and its first measures cost far more than a cached width; a bisection took 7 layouts and 8-22 ms, a linear guess from the room at both ends 3-5 layouts; warm, both cost 0.16-0.28 ms, so a warm timing hid the difference (run 20261215-070620-3becf0)
- How to apply: a test counts the layouts of `_fit_scale` (at most 8, tests/plot/test_fit.py) and a scratch probe in a fresh process times the first draw; quote cold and warm apart
- Rule: Count the tries of a search, time it in a fresh process, and say next to every cold timing what cold means
- Source: handoff-rule of run 20261215-070620-3becf0#db0b85412b

## L-155 — 2026-12-15 — [crew-builder-plot] The last run read its own contact sheets and wrote down "Pre
- What: [crew-builder-plot] The last run read its own contact sheets and wrote down "Pre...m)" as following rule R-30, but the contract said titles end at a word; the main caught it => rule: before calling a cut text right, check it against the contract sentence for that kind of text, not against a rule for another kind.
- Why: R-30 (cut in the middle) was written for heat map column names; read as a rule for titles it made the middle cut "Pre...m)" look right, while contracts 3.3 says a title is whole, else cut after a whole word, else left out (run 20261215-072304-5787ee)
- How to apply: find the contracts 3.3 sentence for the kind of text (title, axis or colour bar title: `core.truncate_words`; legend and category names: `truncate_text`, an end cut; heat map column names only: `heatmap.truncate_middle`) and judge each cut text in a capture against it
- Rule: Check a cut text against the contracts 3.3 sentence for its kind: a title, an axis title or a colour bar title is cut only by core.truncate_words (whole, else after a whole word with "...", else left out)
- Source: handoff-rule of run 20261215-072304-5787ee#3418e550bb

## L-156 — 2026-12-15 — [crew-builder-plot] The new all-widget walk found overlapping colour bar ticks o
- What: [crew-builder-plot] The new all-widget walk found overlapping colour bar ticks on a 320x260 heat map that no earlier test covered => rule: a text rule gets a walk over every widget class, not only the charts the bug was seen in.
- Why: the fit tests built four charts (parity, die map, bars, line); the heat map's colour bar ticks ("-0.5" over "0.0") at 320x260 lay outside them until `tests/plot/test_title_rule.py` walked all 9 widget classes (run 20261215-072304-5787ee)
- How to apply: a test of a text rule loops over every widget class (tests/plot/test_title_rule.py `make_more` plus test_fit.py `make_chart`) at 320x260, 480x360 and 640x480, 100/150/250 %, displays 1.0 and 1.25, and asserts `text_faults` and `ellipsis_faults` empty
- Rule: Test a text rule on every widget class and at 240 px wide: each text beside a mark lies whole inside the area that shows it, or is not drawn
- Source: handoff-rule of run 20261215-072304-5787ee#dba1d18145

## L-157 — 2026-12-15 — [crew-builder-plot] The last run gave the fit search a "cold" cost of 1.7-4.3 ms
- What: [crew-builder-plot] The last run gave the fit search a "cold" cost of 1.7-4.3 ms, but in a fresh process it is 11-17 ms => rule: say what "cold" means (a fresh process, or fonts already made) next to every cold timing.
- Why: the 1.7-4.3 ms "cold" cost of the fit search was measured with Tk fonts partly made; in a fresh process the same search took 11.3-16.7 ms, and a bar chart that newly falls back went from 2.4 ms to 16.0 ms on its first draw (run 20261215-072304-5787ee)
- How to apply: label every timing as "fresh process", "fonts made" or "warm", time the first draw in a new process (a scratch probe), and give the warm figure beside it
- Rule: Count the tries of a search, time it in a fresh process, and say next to every cold timing what cold means
- Source: handoff-rule of run 20261215-072304-5787ee#e4c4459af7

## L-158 — 2026-12-15 — [crew-builder-data] The row filter passed on the 20 x 238k set and on per_wafer,
- What: [crew-builder-data] The row filter passed on the 20 x 238k set and on per_wafer, but per_wafer_edge's 4 kept dies per wafer read a 156-row grid in [cut here: 66 of 466 characters] => rule: a change that hands a builder fewer rows than today is compared value for value on every fixture (per_wafer_edge included) before it counts, and any decision read from the points (groups, grid tolerances) is checked on the whole data or guarded
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-082536-648b91#2d9d040743

## L-159 — 2026-12-15 — [crew-builder-data] The first stack check compared each member's grid size with
- What: [crew-builder-data] The first stack check compared each member's grid size with the stack's and threw away the filter on real (LOT03 has 28 rows, the stack 30) => rule: a guard against "reads otherwise" is itself run on every fixture, and a guard that turns off the gain on a normal fixture is too strict
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-082536-648b91#6560e5a9c3

## L-160 — 2026-12-15 — [crew-builder-ui] A Model result page was drawn in on_show's first slice while i
- What: [crew-builder-ui] A Model result page was drawn in on_show's first slice while its charts were 1x1, then drawn again on <Configure> (74 ms wasted) => rule: a draw in on_show waits until the chart has a size, and a debounced redraw checks `visible` before it runs.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-071635-d0fd7f#a640ad1715

## L-161 — 2026-12-15 — [crew-builder-ui] I added a canvas veil without a measure that showed its gain;
- What: [crew-builder-ui] I added a canvas veil without a measure that showed its gain; lat2-lat4 showed none and it was reverted => rule: a stall fix is kept only when a probe shows its gap shrink, and the numbers go in the handoff either way.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-071635-d0fd7f#08d2483e11

## L-162 — 2026-12-15 — [crew-builder-ui] One quiet run of the three-jobs test had a 226 ms tick that th
- What: [crew-builder-ui] One quiet run of the three-jobs test had a 226 ms tick that three probe runs did not reproduce => rule: a timing miss with a quiet baseline is counted, probed, and the five in a row starts again from zero.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-071635-d0fd7f#b0946da182

## L-163 — 2026-12-15 — [crew-builder-ui] The guard refused shell writes to "$S/..." because it reads th
- What: [crew-builder-ui] The guard refused shell writes to "$S/..." because it reads the variable unexpanded => rule: write scratch paths in full in every shell command that writes.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-071635-d0fd7f#6868d1e0d9

## L-164 — 2026-12-15 — [crew-steward] The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were na
- What: [crew-steward] The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were named as if they lasted, but a role's scratch folder is removed at integration, so a skill citing them would send the role looking for nothing => rule: fold a Discovered line naming a scratch file into a skill only as "write it again", never as a path to open.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-085326-a9cfc3#f8a1943a45
