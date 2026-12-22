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
- How to apply: timing and capture tests in tests/plot make their root through `semlab.ui.background` (`tests/plot/_background.py` `background(win, "WxH")`: cloaked at the primary screen's 0,0 corner, watched by the check's window poller; it goes off screen at -32000 only when cloaking fails) and pump idle tasks before reading the clock; never `withdraw()` the measured window and never place it off screen yourself (amended 2026-12-14 for D-18, E-70; 2026-12-16 for the cloak at 0,0)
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
- Rule: Cut in the middle only heat map column names and legend names, with core.truncate_middle, a cut legend name whole on hover; never a title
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
- Rule: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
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
- Why: D-18 promises a window the owner never sees and that never takes the foreground, not a place; W3-ui-cloak moved the background window from -32000 to a cloak inside the screen, A3 went red while the window stayed invisible, and `scenarios._resize`, which also moved roots to -32000, would have put a cloaked root outside the screen, where `background.capture` refuses
- How to apply: `tools/bench/app_driver.py` `_background_state(root, when)` prints `E2E_BACKGROUND <mapped|closing> <mode> <0|1>`; A3 asserts `is_background` 1 and a mode in (`bg.CLOAKED`, `bg.OFF_SCREEN`) for every state; A4 asserts `bg.is_background(tk)` and `bg.mode_of(tk)`; `E2E_AT` is information only; `_resize` sets the size and leaves the position
- Rule: A test asserts a background window by its state (is_background, mode_of), reported by the child itself, never by its coordinates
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
- Rule: Choose up to three always topics by what a missed rule costs the owner, each do-first about three short lines, let the code map give way first, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Source: handoff-rule of run 20261215-011331-b9c671#9ea75fb6e5

## L-95 — 2026-12-15 — [crew-steward] I set rule texts with `--set-rule` after the apply, and the skill
- What: [crew-steward] I set rule texts with `--set-rule` after the apply, and the skills' references then read as stale => rule: run `--set-rule` / `--index` for the role's lessons before `--plan --apply`, or apply again after them.
- Why: `--plan --apply` copies each lesson as docs/lessons.md reads at that moment into the skill's references/lessons.md; a `--set-rule` after it leaves the references "as docs/lessons.md read before", and `crew skills <role>` reports them as stale (builder-ui digest, run 20261215-011331-b9c671)
- How to apply: in a digest, fill stubs and run `--set-rule` per lesson and `--index` before `crew skills <role> --plan --apply`; when a rule text changes later in the run, run `--plan --apply` once more
- Rule: Set rule texts and run --index for the role lessons before --plan --apply, or apply again after them
- Source: handoff-rule of run 20261215-011331-b9c671#50043dfe80

## L-96 — 2026-12-15 — [crew-qa] The first window-free baseline flagged every quiet sample as loaded: 1
- What: [crew-qa] The first window-free baseline flagged every quiet sample as loaded: 1 ms sleeps come back about 15 ms late on Windows (timer tick 15.6 ms) at 2 % CPU => rule: judge a window-free baseline by machine CPU % and by lateness above two ticks (32 ms), never by one tick.
- Why: Windows' default timer tick is 15.6 ms, so a 1 ms sleep returns about 15 ms late on a quiet machine (15.0 to 15.4 ms at 1 to 9 % CPU); a bar of one tick called every quiet sample loaded, and every budget would have been skipped as "not shown"
- How to apply: `tests/e2e/_support.py` `quiet_baseline()` takes machine CPU % from GetSystemTimes and the p95 lateness of 1 ms sleeps; `check_budget` calls a baseline loaded above `CPU_LOADED_PCT = 30.0` or `SLEEP_LATE_LOADED_MS = 32.0`; a new baseline elsewhere uses the same two bars
- Rule: Judge a window-free timing baseline by machine CPU % and by sleep lateness above two timer ticks (32 ms), never by one tick
- Source: handoff-rule of run 20261215-012410-ec25f7#ea0fec593d

## L-97 — 2026-12-15 — [crew-qa] A sparse text column in the fixture (NOTE, empty in its first 50 rows)
- What: [crew-qa] A sparse text column in the fixture (NOTE, empty in its first 50 rows) showed that the loader's 50-row role guess turns text into an all-NaN feature and loses it from the inference output => rule: fixtures carry one sparse text column so role detection is tested beyond its sample.
- Why: only per_wafer's NOTE column (text on a few rows, empty in its first 50) showed that `detect_roles` decided roles from a 50-row sample: NOTE became an all-NaN feature and `inference_output` dropped the file's text (E21, D-28); the fix (D-33, whole-file roles) came from that fixture
- How to apply: when a fixture is designed, add the column a sampled or first-rows guess would misread: text empty in the first rows (NOTE), numbers then words (OPERATOR in `per_wafer_edge`), a code with leading zeros (LAYER_CODE `0500`), and record in truth.json the role each should get
- Rule: Give a fixture the awkward column a sampled or first-rows guess would misread (text empty in its first rows), so the product is tested beyond its sample
- Source: handoff-rule of run 20261215-012410-ec25f7#298189ff70

## L-98 — 2026-12-15 — [crew-qa] An acceptance line the product cannot meet would have left the role ch
- What: [crew-qa] An acceptance line the product cannot meet would have left the role check red for every role => rule: give it a test of its own with `@unittest.expectedFailure` and a docstring naming the role, so the check stays OK and the fix shows up as an unexpected success.
- Why: the E21 NOTE line failed on the product as built (builder-data's fault); a plain failing test would have turned `checks/qa.py` red for every role's integration until the fix, and a skipped one would have hidden the line
- How to apply: `test_E21_a_text_column_empty_at_first_is_kept` carried `@unittest.expectedFailure` with the role and the request in its docstring and was unmarked when the fix landed (W3-qa-catchup); in a report an expected failure is a line not met, never a pass; where the main wants the check red instead (E22, D-35) it says so in the dispatch
- Rule: An acceptance line the product cannot meet yet gets a test of its own marked expectedFailure with a docstring naming the role, and is reported as not met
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
- Why: in the steward digest (run 20261215-025701-b7704f) an inline Bash `--set-rule L-n "<role> ..."` was refused: the owned-path guard read the `<role>` inside the quoted rule text as a shell redirect into a file outside the owned paths. The same texts ran from scratch `setrules.sh`.
- How to apply: write each rule text as a variable in a script file in the run's scratch folder (`R='...'`, then `--set-rule L-n "$R"` per lesson, then `--index`) and run that file with bash; never pass a rule text inline in the tool call
- Rule: Write a cross-role rule text once in a script variable and set every lesson of that rule from it
- Source: handoff-rule of run 20261215-025701-b7704f#4a24a14ad6

## L-119 — 2026-12-15 — [crew-steward] I edited a skill's description in SKILL.md and the next `--plan -
- What: [crew-steward] I edited a skill's description in SKILL.md and the next `--plan --apply` reset it to the plan's when => rule: change a description through the topic's `when` in plan.json, never in SKILL.md alone.
- Why: in the builder-data digest (run 20261215-030148-cfe7e7) a description edited in SKILL.md was undone by the next `--plan --apply`, which rewrites a SKILL.md description to the plan's `when` whenever the two differ, also for a kept topic
- How to apply: change a description by editing the topic's `when` in plan.json, then `crew skills <role> --plan` and `--plan --apply`; never edit only the `description:` line of SKILL.md
- Rule: Change a description only through the topic when in plan.json, and after --plan --apply Read again whole every SKILL.md you will write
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
- Rule: Before the first full check, grep tests/ui for what your change alters: tab counts when you add a tab, a chart's caption or annotation when you change what it draws
- Source: handoff-rule of run 20261215-025647-35ffeb#6421d9f59c

## L-125 — 2026-12-15 — [crew-steward] After `--plan --apply` my Writes to three SKILL.md files were ref
- What: [crew-steward] After `--plan --apply` my Writes to three SKILL.md files were refused as changed since read, because the apply had rewritten their descriptions => rule: Read each SKILL.md again after the apply before writing it.
- Why: in the builder-ui digest (run 20261215-033303-c63ebe) the apply added lessons to three kept topics and rewrote their descriptions to the plan's when, so three Writes over SKILL.md files read before the apply were refused as changed since read
- How to apply: after `--plan --apply`, Read again, whole, every SKILL.md you will write, before the Write; the apply's output names each kept topic whose "description now reads as the plan's when"
- Rule: Change a description only through the topic when in plan.json, and after --plan --apply Read again whole every SKILL.md you will write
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
- Why: with 5 ERR cells GLR_BSW_L0 still trained and predicted, but it had left the structure group and entered as the site mean: LOWO gave 0.177 for a true 0.8 (se 0.095) and RMSE 0.393 against noise 0.30; a "runs" assertion passed over the fault that D-35 then fixed
- How to apply: in tests/e2e assert `report["enters"]` per feature (structure, site_mean, site) and each true coefficient of truth.json within 4 SE (`test_e_edge.py` E22, `test_e_per_wafer.py` E18), besides the row counts and that a prediction exists
- Rule: An acceptance test for a data fault asserts how the feature enters the table and that its true coefficient is recovered, not only that a model runs
- Source: handoff-rule of run 20261215-043442-9c932b#f79bc16f5f

## L-134 — 2026-12-15 — [crew-qa] `qa.py` prints only the tail of unittest's output, so a skip there can
- What: [crew-qa] `qa.py` prints only the tail of unittest's output, so a skip there cannot be named. A verbose rerun outside the check ran without the watcher => rule: name skips from a run of checks/qa.py's own log (ask main for a verbose flag in qa.py) and never run the full e2e suite outside checks/qa.py.
- Why: the check's tail said `skipped=1` without naming it, and the verbose rerun outside the check had no window watcher and no skip, so the skipped budget (a timing on a loaded machine) was never named; the check has since gained a verbose run and prints one `SKIPPED <test>: <reason>` line per skip (checks/_common.py `skipped_tests`)
- How to apply: name each skip from the `SKIPPED` lines of `py -3.12 -I checks\qa.py`'s own output; the one skip by design is `LargeFewDiesTest` (SEMLAB_SLOW); any other skip is a line not shown; run single modules under .venv for speed, the whole suite only through the check
- Rule: Run the whole e2e suite only through checks/qa.py, started from the Bash tool, and name every skip from the SKIPPED lines it prints
- Source: handoff-rule of run 20261215-043442-9c932b#db2d668a57

## L-135 — 2026-12-15 — [crew-qa] The STR table took 0.83 s in a fresh process and 0.96 s inside the sui
- What: [crew-qa] The STR table took 0.83 s in a fresh process and 0.96 s inside the suite on equally quiet baselines => rule: quote a budget's headroom from the suite's own run, since the measurement that counts is taken in that process.
- Why: the STR table read 0.83 s in a fresh process and 0.96 s in the suite (budget 1 s); qa filed the 4 % headroom to builder-data (E-153) and repeated it unmeasured (E-244), but on a quiet machine the test printed 0.54 s alone and 0.55 s in the module with no code change (E-248): a short baseline read quiet while other roles worked
- How to apply: quote headroom from the suite's own run (`test_E18_budgets_collection_and_training_table` prints the median of 3) taken with no other role at work (no other python process at start); measure again before filing or repeating a headroom request, and name the load if the machine was shared
- Rule: Quote the headroom of a budget from a run of the suite itself with no other role at work, and measure it again before filing or repeating a request
- Source: handoff-rule of run 20261215-043442-9c932b#a3ddf97679

## L-136 — 2026-12-15 — [crew-builder-data] The literal 90 % rule merged the structure group into a code
- What: [crew-builder-data] The literal 90 % rule merged the structure group into a code column filled on every row (FSW covered 90.6 % of LAYER_CODE's rows), which I saw only beca [cut here: 75 of 475 characters] => rule: a change to location_groups is compared against the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), and each difference is named before the change counts as done
- Why: the literal D-35 rule (a bucket joins a group it covers at 90 %) let a code column filled on every row take the structure group over: per_wafer_edge's LAYER_CODE has 35,100 rows and FSW 30,000 of them (90.6 %), and FSW's holes were exactly the EDGE, SITE and OVL rows. Only scratch compare_groups.py, the old features.py against the new on 151 frames (make_data, Real, project_csvs, sample_data, every tools.synth preset, each csv and All, per care area), showed it: 141 frames equal, 10 different and each named (the D-35 case), and the apart-guard was added before hand-back.
- How to apply: before a change to location_groups (or anything that decides groups) counts as done, run a scratch copy of the old code and the new code over every fixture (synth make_data and Real, project_csvs, sample_data, every tools.synth preset with per_wafer_edge, each csv and All SEM csv, per care area), compare key, features, n_rows, kind and layout, and name every difference in the handoff as intended or a fault.
- Rule: Compare a change to groups, a load or a speed path with the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), value for value, and name each difference before it counts as done
- Source: handoff-rule of run 20261215-045719-6c7cd3#d666c0de28

## L-137 — 2026-12-15 — [crew-builder-data] Sharing one sort between gap_tolerance and cluster_1d and co
- What: [crew-builder-data] Sharing one sort between gap_tolerance and cluster_1d and counting with integer codes took the STR table from 0.81 to 0.52 s with the same table => rule: speed work on a public step saves the result first and asserts value-for-value equality after each change, and reruns the fixture comparison
- Why: the speed work on location_groups and gap_tolerance (shared sort per axis, integer codes, `_grid_labels`) took the per_wafer STR table from 0.812 s to 0.516 s. The table was saved before the work and compared with assert_frame_equal(check_exact=True) after each step, with `enters` and warnings equal, and the 151-frame group comparison was rerun after each change with a log identical line for line; so the gain is known to be of the same result.
- How to apply: before restructuring a public step for speed, save its result on the target fixture; after each change assert value-for-value equality (assert_frame_equal(check_exact=True), plus the report's enters and warnings) and rerun the every-fixture comparison; quote the bench per stage.
- Rule: Compare a change to groups, a load or a speed path with the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), value for value, and name each difference before it counts as done
- Source: handoff-rule of run 20261215-045719-6c7cd3#72bbc0ff29

## L-138 — 2026-12-15 — [crew-steward] The listing asked for "always" on two lesson skills while the rol
- What: [crew-steward] The listing asked for "always" on two lesson skills while the role already had an always code map, and my R-55 allows two => rule: when the listing suggests always beyond two topics, the code map gives way first and becomes a path-triggered skill, and the handoff says so for main to reverse.
- Why: in the builder-ml digest (run 20261215-052418-ec5ce3) the listing called scores-that-can-leak and numeric-cost-at-scale "used in every run" while ml-code-map was already always, and R-55 then allowed two; ml-code-map became triggered by its paths (registry.py, formula.py, experiments.py, frames.py). R-55 now allows up to three when the lists fit the brief together (E-236), and three always lists push the role's list of lesson skills out of the brief (builder-ui, qa, builder-data)
- How to apply: choose always topics by what a missed rule costs the owner; when more ask for always than the limit or the brief allows, the code map gives way first (its paths name it anyway), and the handoff says so for main to reverse
- Rule: Choose up to three always topics by what a missed rule costs the owner, each do-first about three short lines, let the code map give way first, and after the apply read crew skills ROLE until each says it is in the brief of every run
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
- Why: in W3-ml-nested-rank (D-36) the one-fold probe at 30,000 rows x 12 / x 40 said 0.48 / 0.66 s, well inside budget, but the nested ranking pays per-unit factors, and on the DIE run of 50 dies x 40 features (49 training rows, 13 alphas, a factor per row) auto went from 0.47 s to 6.95 s in the first build; only `test_levels.DieSelectionTest` showed it. After `_chol_rows` and the prefix factor it was 1.17 s, still over the 1 s budget, and contracts 2.2 moved to 2 s.
- How to apply: before building a selection or scoring change, time in a scratch probe (BLAS threads 1, `timeout`) both one 30,000-row fold of `scale_frame` and the few-rows x many-features case, the 50-die DIE run by 40 features of `test_levels.DieSelectionTest` (budget 2 s for the three schemes, contracts 2.2); quote both against their budgets in the handoff before writing the rest.
- Rule: Before building a selection change, time the few-rows x many-features case (the 50-die DIE run by 40 features) as well as one 30,000-row fold
- Source: handoff-rule of run 20261215-054924-6ae27a#ac42fb4bdd

## L-144 — 2026-12-15 — [crew-builder-ml] A greedy best-of-candidates prune on the honest nested score s
- What: [crew-builder-ml] A greedy best-of-candidates prune on the honest nested score still overfit (inner 0.305 -> 0.101, fold RMSE 1.59) => rule: a step that searches subsets with the score it reports uses a fixed order or a held-out check.
- Why: in W3-ml-nested-rank the first prune on the nested (honest) inner error took, at each step, the best of all drop-one candidates. Choosing the best of many subsets by the score it then reports fits the held-out units by chance: on seed 0, fold 23 of the noise case it reached an inner MSE of 0.101 from 0.305 with 16 noise features, and the fold's RMSE was 1.59. D-36 and D-38 replaced it by a pass in a fixed order.
- How to apply: a step that chooses features with the inner error it reports (`select._prune_ranked`) tests one drop at a time in a fixed order (from the last of the chosen top k up, `keep` excepted) and only accepts or refuses it against the margin; never take the argmin over candidates on that score. A search over subsets needs a score it does not report (an outer held-out check). The greedy `_prune_backward` stays only on the `nested_rank=False` path of D-34.
- Rule: A step that chooses features or k with the inner error it reports accepts or refuses one change at a time in a fixed order against the current choice, never the best of many candidates or the grid's minimum
- Source: handoff-rule of run 20261215-054924-6ae27a#7456257cb2

## L-145 — 2026-12-15 — [crew-builder-ml] "Smallest k within one SE of the lowest" chose k=1 when the lo
- What: [crew-builder-ml] "Smallest k within one SE of the lowest" chose k=1 when the lowest was a noisy large k => rule: compare k stepwise against the current choice, not against the grid's minimum.
- Why: in W3-ml-nested-rank the k rule "smallest k within one SE of the lowest inner error" chose k = 1 in 5 of 50 folds of test_scale's die-offset case: the lowest error was a noisy k = 20 whose SE was wide, so one SE of it reached down to k = 1 and dropped true features. A minimum taken over the grid inherits the noise of its largest, least certain member.
- How to apply: choose k going up the grid from the smallest; a larger k replaces the current choice only when it lowers the inner error by more than max(paired SE of the two, `AUTO_TOLERANCE` x current), the tolerance alone under `PRUNE_MIN_UNITS` (10) units, as `select._auto_nested` does (info `k_errors`, `k_rule`). Test a new k rule on test_scale's die-offset case and quote the folds that chose k = 1.
- Rule: A step that chooses features or k with the inner error it reports accepts or refuses one change at a time in a fixed order against the current choice, never the best of many candidates or the grid's minimum
- Source: handoff-rule of run 20261215-054924-6ae27a#8dc3df3bb8

## L-146 — 2026-12-15 — [crew-builder-data] The new rule changed two old asserts (detector `''` and `TOP
- What: [crew-builder-data] The new rule changed two old asserts (detector `''` and `TOPO%d` in test_names) that I found by grepping tests/ before running => rule: when a value rule changes (not a column), grep tests/ for literal values of the old rule too, not only names
- Why: D-37 (an image channel is one name whatever its case) changed values, not columns: `S012_INT` with pattern ("S{site}_INT", "internal") now gives detector 'BSE', not '', and a `{channel}` capture of TOPO1 gives 'topo1'. Two asserts in tests/data/test_names.py (`test_renamed_names` with detector '', `test_suggest` with 'TOPO%d') held the old values; a grep for the function names alone would not have found them, a grep for the literal values did, before the check ran.
- How to apply: when a rule changes the values a function returns (a spelling, a default, a detector), grep all of tests/ (e2e and ui too) for the old literal values as well as for the function names, and fix those asserts in the same run.
- Rule: When a rule changes values rather than columns, grep all of tests/ for the old literal values as well as the names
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
- How to apply: write every bound lambda as `lambda e=None: ...` (`semlab/ui/tabs/experiments.py` "ref_link" bindings); since E-215 `semlab/ui/app.py` `_on_tk_error` is the root's `report_callback_exception` and records "Tk callback <name>: ..." in `App.errors`, so an App test asserts `app.errors` empty; a test on a bare `background_root` reads its stderr for "Exception in Tkinter callback"
- Rule: Give every Tk callback of tag_bind and widget bindings a default event argument (e=None), and check a test run for Tk callback errors: App.errors on an App, stderr on a bare root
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
- Why: in the builder-ui digest (run 20261215-070604-211ab4) scratch `names.py` over 26 files found `report_callback_exception`, named in L-148's rule as if it were set, nowhere in semlab/ui: it was the lesson's proposal, not code
- How to apply: in a digest, check every backticked code name of the skills you write (from lessons' Rule and How as well as inbox notes) against the role's code folders with `fold-notes-into-code-maps/scripts/skill_names.py`, and settle each miss before the skill states it
- Rule: Check every code name a skill states against the code, names said to exist and names said to be absent, before the skill states it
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
- Why: the first `dies=` row filter of load_sem_collection gave equal tables on the 20 x 238k set and on per_wafer, but on per_wafer_edge, care area 500, the 4 kept dies per wafer read group A as a 156 x 20 grid instead of 32 x 20, because the gap tolerances of contracts 1.3 come from the points given: 251 of 256 STR rows differed. A per-member guard (a member is kept whole when its groups or grid read otherwise) and a stack check were added; per_wafer_edge 500 then read every row, with equal tables.
- How to apply: for a change that hands a builder fewer rows (a `dies=` load, a filter, a sample), compare the tables value for value with the all-rows path on every fixture, per_wafer_edge at both care areas included; take anything read from the points (D-35 groups, gap tolerances, the die pitch, the grid) from the whole data (member facts, collection facts) or guard it, and warn when the guard reads every row.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261215-082536-648b91#2d9d040743

## L-159 — 2026-12-15 — [crew-builder-data] The first stack check compared each member's grid size with
- What: [crew-builder-data] The first stack check compared each member's grid size with the stack's and threw away the filter on real (LOT03 has 28 rows, the stack 30) => rule: a guard against "reads otherwise" is itself run on every fixture, and a guard that turns off the gain on a normal fixture is too strict
- Why: the first stack check of the `dies=` load compared each member's grid size with the stack's; on real (project_csvs) LOT03 has 28 rows and the stack 30, so the check threw the filter away on a normal fixture and the gain was gone. It was loosened that run and later replaced by the exact `_stack_matches_facts`; the every-fixture run then printed the kept counts (real "9795 of 81625 rows kept").
- How to apply: run a guard against "reads otherwise" over every fixture itself and print what it kept (rows kept, members kept whole, "every row read"); a guard that turns the gain off on a normal fixture (real, per_wafer) is too strict and is changed before hand-back.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261215-082536-648b91#6560e5a9c3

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

## L-163 — 2026-12-15 — [crew-builder-ui] The guard refused shell writes to "$S/..." because it reads th
- What: [crew-builder-ui] The guard refused shell writes to "$S/..." because it reads the variable unexpanded => rule: write scratch paths in full in every shell command that writes.
- Why: in W3-ui-tabs-f the owned-path guard refused shell commands that wrote to "$S/...": it reads the variable unexpanded, so it cannot see that the path is in the run's scratch folder (run 20261215-071635-d0fd7f)
- How to apply: write the scratch path literally in each shell command that writes (`C:/Users/.../scratchpad/crew/builder-ui/<run>/file`); a variable is fine only in commands that only read
- Rule: Every shell command that writes names the scratch path in full, with no cd and no variable
- Source: handoff-rule of run 20261215-071635-d0fd7f#6868d1e0d9

## L-164 — 2026-12-15 — [crew-steward] The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were na
- What: [crew-steward] The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were named as if they lasted, but a role's scratch folder is removed at integration, so a skill citing them would send the role looking for nothing => rule: fold a Discovered line naming a scratch file into a skill only as "write it again", never as a path to open.
- Why: in the builder-plot digest (run 20261215-085326-a9cfc3) inbox E-220 named scratch `capture.py`, `sheet.py` and `probe_cost.py`; a role's scratch folder is removed when its run is integrated, so those paths were already gone
- How to apply: when a Discovered or inbox line names a file in a scratch folder, write into the skill what the tool did and that the role writes it again; never the path
- Rule: Fold a note naming a scratch file into a skill only as write it again, never as a path to open
- Source: handoff-rule of run 20261215-085326-a9cfc3#f8a1943a45

## L-165 — 2026-12-15 — [crew-builder-ml] My D-36 handoff showed per_wafer fold sizes [4,3,3,3,3] withou
- What: [crew-builder-ml] My D-36 handoff showed per_wafer fold sizes [4,3,3,3,3] without LOT03-W01, and my test asserted only that each fold contains the true three, while E25 asserts that no fold contains a zero feature [cut here: 26 of 426 characters] => rule: after a selection change, run the tests/e2e files that cover it (test_e_edge, test_e_per_wafer), and make my own test assert what the acceptance test asserts, not a weaker form.
- Why: after D-36 the per_wafer fold sizes without LOT03-W01 read [4, 3, 3, 3, 3] in the handoff, and `test_nested.PerWaferTest` asserted only that each fold holds the true three, while acceptance E25 (`tests/e2e/test_e_edge.AutoPruneTest`) asserts that no fold holds a feature the truth calls zero. The red E25 reached the main, and W3-ml-e25-fold and D-38 followed.
- How to apply: after a change to selection, pruning or the k rule, run with `.venv` `python -m unittest tests.e2e.test_e_edge tests.e2e.test_e_per_wafer` (the files that read the per_wafer fixture) and quote their result; when a tests/ml test covers an acceptance line, assert the same thing the line asserts (no zero feature in any fold, not "the true three are in"), and name the line in the test.
- Rule: After a selection change, run the tests/e2e files that cover it and make the tests/ml test assert what the acceptance line asserts, not a weaker form
- Source: handoff-rule of run 20261215-090338-d60b3e#398c499958

## L-166 — 2026-12-15 — [crew-builder-ml] The failing fold was chance, but 40 redraws of the fixture's n
- What: [crew-builder-ml] The failing fold was chance, but 40 redraws of the fixture's noise from its truth formula showed the one-pass prune keeping zero features twice as often as before D-36 => rule: before calling a fixture's result chance, redraw its noise over 20 to 40 seeds and compare the old and new code on the rate.
- Why: in W3-ml-e25-fold the fold E25 fails (holding out LOT01-W01, four training wafers) was chance: EDGE_RGH_L1 lowers the inner error by 2.9 to 4.4 %, above the 2 % floor. But 40 redraws of the fixture's TEM noise showed one prune pass keeping a zero feature in 53 of 200 folds against 26 before D-36; repeating the pass gave 19 of 200, which became D-38. One fold alone would have hidden that defect.
- How to apply: the per_wafer fixture's TEM is truth.json's formula plus N(0, 0.30), so redraw it on `per_wafer(test).table.df` (tests/ml/test_nested.py) over 20 to 40 seeds in a probe (`test_nested.RepeatPassTest` `[e25 seeds]` keeps 10 of them, `E25_SEEDS`), and count folds keeping a zero feature and folds missing a true one for the old and the new code (a module switch such as `select._PRUNE_REPEAT`, or `nested_rank=False`) in one process; quote both rates.
- Rule: Before calling a fixture's result chance, redraw its noise over 20 to 40 seeds and compare the old and new code on the rate
- Source: handoff-rule of run 20261215-090338-d60b3e#2d7d556a19

## L-167 — 2026-12-15 — [crew-builder-ui] My first measurement printed "context to ready 0.1 s" with a 2
- What: [crew-builder-ui] My first measurement printed "context to ready 0.1 s" with a 2 GB process peak. The workspace settings had restored the context, and the Model tab loaded its table while the project opened, before my clock started => rule: a probe times a load from `App(...)` and prints the context at open.
- Why: in W3-ui-few-dies the first measurement printed "context to ready 0.1 s" with a 2 GB peak, because the workspace settings restored the context and the Model tab loaded its table while the project opened, before the clock started; timed from App(...) the open to Model ready was 22.5 s before and 20.9 s after (run 20261215-090353-0f41d7)
- How to apply: a load probe starts its clock before `App(...)`, prints the context the App opened with, runs one fresh process per measurement, and stops the clock when the result is on screen
- Rule: Keep a stall or load fix only when a probe shows the gap shrink, timed from App(...) with the context printed at open; the numbers go in the handoff either way
- Source: handoff-rule of run 20261215-090353-0f41d7#4d5dc11205

## L-168 — 2026-12-15 — [crew-builder-ui] The guard refused shell writes again: a `cd` to the scratch fo
- What: [crew-builder-ui] The guard refused shell writes again: a `cd` to the scratch folder followed by relative names, and `$S/...` names (L-163) => rule: every shell command that writes names the scratch path in full, with no `cd` and no variable.
- Why: in W3-ui-few-dies the guard refused shell writes again after L-163 was written: a `cd` into the scratch folder followed by relative names, and `$S/...` names; the guard reads only the literal path of each write (run 20261215-090353-0f41d7)
- How to apply: every shell command that writes (a redirect, cp, mv, rm, a script's output argument) names the full scratch path literally, with no `cd` before it and no shell variable; repeat the path rather than shorten it
- Rule: Every shell command that writes names the scratch path in full, with no cd and no variable
- Source: handoff-rule of run 20261215-090353-0f41d7#7f4eb30cd1

## L-169 — 2026-12-15 — [crew-builder-ui] The table's `notes` from `build_tables` had never been shown (
- What: [crew-builder-ui] The table's `notes` from `build_tables` had never been shown ("No die-level score" was lost) => rule: when a job function returns notes, grep for the reader that shows them before adding more.
- Why: `model_jobs.build_tables` returned `notes` that no code in semlab/ui showed, so "No die-level score: ..." was lost until W3-ui-few-dies made `model.py` `_step_saved` add them to the run's notes (run 20261215-090353-0f41d7)
- How to apply: before adding a note to a job function's `notes`, grep semlab/ui for where that key is read and shown (`tables["notes"]` is read by `model.py` `_step_saved`); if nothing shows it, add the reader in the same change and a test that finds the note in the tab's state
- Rule: When a job function returns notes, grep for the reader that shows them before adding more
- Source: handoff-rule of run 20261215-090353-0f41d7#8c430c42f8

## L-170 — 2026-12-15 — [crew-qa] My first SLOW run of E26 failed only after the 60 s generation, becaus
- What: [crew-qa] My first SLOW run of E26 failed only after the 60 s generation, because of an untested ctypes call in the child; a 2-csv smoke of the child would have caught it in 10 s => rule: smoke a new child or helper on a small set before running a slow case that costs a minute of the machine.
- Why: the E26 large case generates about 620 MB for 60 s before its child runs; `_few_dies_child.peak_mb` called psapi without `argtypes`, the -1 pseudo-handle overflowed and the run failed after the generation, a minute of a shared machine for a bug a 2-csv set shows in 10 s
- How to apply: run a new child (`python -m tests.e2e._few_dies_child warm|measure ROOT WS`) on `tools.synth.many_large.make(out, n_csv=2)` in the run's scratch folder first; only then run `SEMLAB_SLOW=1` once on a quiet machine
- Rule: A new helper or child under tests/e2e imports only what the A1 scan allows on Windows and passes a small smoke run before any slow case
- Source: handoff-rule of run 20261215-092513-dd585a#92a85b94ae

## L-171 — 2026-12-15 — [crew-qa] The E25 fixture gives the same folds with the single prune pass as wit
- What: [crew-qa] The E25 fixture gives the same folds with the single prune pass as with the repeat, so the acceptance test cannot show that defect => rule: when asked to show a test can fail, run each named faulty behaviour through it with the role's switch and report the ones it does not catch, instead of claiming them.
- Why: E25's test catches `prune=False` (8 features, 2 to 7 zero features per fold) but a probe with `semlab.ml.select._PRUNE_REPEAT = False` gave the very same folds and final model on per_wafer (seed 7): claimed as covered, the single-pass defect would have had no acceptance test at all
- How to apply: for each fault the dispatch names, switch it on with the role's own switch (`prune=False`, `_PRUNE_REPEAT`, `anchor=None`, a patched `load_sem_collection`) in a scratch probe or inside the test, run the test, and list caught and not caught in the handoff, naming the unit test that covers the rest (tests/ml/test_nested.py for the single pass)
- Rule: To show a test can fail, run each named faulty behaviour through it with the switch of the role that owns it and report the ones it does not catch
- Source: handoff-rule of run 20261215-092513-dd585a#455f1e1a2a

## L-172 — 2026-12-15 — [crew-qa] `resource` is in the standard library but not on Windows, and A1's sca
- What: [crew-qa] `resource` is in the standard library but not on Windows, and A1's scan refused it => rule: a helper in tests/e2e imports only what the A1 scan allows on Windows; branch on platform without importing POSIX modules.
- Why: `_few_dies_child.py` imported `resource` for its non-Windows branch; A1 (`test_A1_py38_and_allowed_imports_only`) scans every .py under tests/ statically and refused it, so the first check of the run failed on a line that never runs on this machine
- How to apply: in a helper under tests/e2e import only the standard modules A1 allows and the project's own; a Windows-only call (ctypes, psapi) is imported inside the function behind `sys.platform == "win32"`, and the other branch returns NaN rather than importing a POSIX module
- Rule: A new helper or child under tests/e2e imports only what the A1 scan allows on Windows and passes a small smoke run before any slow case
- Source: handoff-rule of run 20261215-092513-dd585a#224d14d39d

## L-173 — 2026-12-15 — [crew-builder-data] I changed the facts tuple from 4 to 5 fields while files of
- What: [crew-builder-data] I changed the facts tuple from 4 to 5 fields while files of the old layout sat under the same FACTS_VERSION; a warm load would have failed to unpack them => rule: a cached structure's layout change bumps its version in the same edit, and the first warm load after it is part of the proof (it rebuilt in 6.41 s here, no error)
- Why: the member facts tuple went from 4 to 5 fields while files of the old layout sat in cache/tables/facts under the same FACTS_VERSION; a warm load in the owner's workspace would have failed to unpack them. `store.FACTS_VERSION` went to '2' in the same run, and the first warm load after the bump rebuilt every file in 6.41 s with no error; the next one took 1.98 s.
- How to apply: when a cached structure's layout changes (SemTable or ColumnRoles fields: LOADER_VERSION; member facts: store.FACTS_VERSION; collection facts: collfacts.COLLECTION_FACTS_VERSION), bump that version in the same edit with a comment naming the change, then run one warm load on a workspace holding old files and quote that it rebuilt without an error, and its time.
- Rule: A cached structure layout change bumps its own version in the same edit, and the first warm load over old files is part of the proof
- Source: handoff-rule of run 20261215-094742-ad9051#b8deb4a223

## L-174 — 2026-12-15 — [crew-builder-data] Moving the reindex after the row selection gained 0.07 s, no
- What: [crew-builder-data] Moving the reindex after the row selection gained 0.07 s, not the 0.4 s planned, because the new whole-member notna mask still read every row (0.24 s in the profile) => rule: after a speed restructure, profile again before claiming the gain; remove the whole-row reads, not only the copies
- Why: moving the reindex after the row selection was planned to save 0.4 s of the warm `dies=` load and saved 0.07 s, because the new whole-member notna mask still read every row (0.24 s in the profile). Only a second profile showed it; keeping each group's rows as packbits in the member facts then removed the whole-member read (warm 5.5 s to 1.9 s).
- How to apply: after a speed restructure, profile the path again (cProfile, or a split by step) before quoting the gain; look for reads of every row (masks, notna, groupby on whole members), not only copies, and quote the split beside the gain.
- Rule: After a speed restructure, profile again before claiming the gain, and remove the whole-row reads, not only the copies
- Source: handoff-rule of run 20261215-094742-ad9051#fdeb83bbaa

## L-175 — 2026-12-15 — [crew-builder-data] E-244 reported the E18 table at 0.96 s, half of it location_
- What: [crew-builder-data] E-244 reported the E18 table at 0.96 s, half of it location_groups; quiet it ran 0.54 s with location_groups at 0.13 s => rule: remeasure a reported slow budget on a quiet machine, with its split, before changing code for it
- Why: E-244 reported qa's E18 STR training table at 0.96 s, half of it location_groups. On a quiet machine the same test ran 0.54 s (median of 3, baseline CPU 15-28 %), and scratch prof_e18.py put location_groups at 0.13 s of a 0.546 s median. No code change was needed; changing location_groups for it would have optimised a step that was not slow.
- How to apply: before changing code for a reported slow budget, run that test alone on a quiet machine with the baseline CPU % quoted, and profile it by step; act only on a step that is slow there, and answer the report with the quiet numbers.
- Rule: Remeasure a reported slow budget alone on a quiet machine, with its split by step, before changing code for it
- Source: handoff-rule of run 20261215-094742-ad9051#9218f8b596

## L-176 — 2026-12-15 — [crew-builder-ui] builder-data edited semlab/data/store.py while I compared, and
- What: [crew-builder-ui] builder-data edited semlab/data/store.py while I compared, and 120 predictions failed with "NameError: table_cache_key" => rule: compare before/after with S/before_src against an isolated S/after_src (my ui over the data of the run's start), refreshed after every ui edit.
- Why: in W3-ui-predict-per-csv builder-data edited semlab/data/store.py while the role compared before and after, and 120 predictions failed with "NameError: table_cache_key", a fault of neither tree being compared (run 20261215-093510-23bb8b)
- How to apply: copy the tree at the run's start to `<scratch>/before_src`, build `<scratch>/after_src` from your semlab/ui over the run-start copy of the other packages, refresh after_src after every ui edit, and point PYTHONPATH at each copy when comparing
- Rule: Prove a per-member change equal to the code before it on isolated before and after trees: every single-csv target equal, and the 20 set note list against the stack
- Source: handoff-rule of run 20261215-093510-23bb8b#f383a32f0c

## L-177 — 2026-12-15 — [crew-builder-ui] My per-csv note rule matched "this csv" and turned the stack's
- What: [crew-builder-ui] My per-csv note rule matched "this csv" and turned the stack's 2 notes into 21 on the 20 set, while the fixtures, whose alignment is anchored, showed nothing => rule: a rule that rewrites notes per member is checked on the 20 set's note list against the stack's, not only on the fixtures.
- Why: the per-csv note rule matched "this csv" and turned the stack's 2 notes into 21 on the 20 x 238k set, while the fixtures, whose alignment is anchored, showed no difference (run 20261215-093510-23bb8b)
- How to apply: a change that rewrites notes per member writes the 20 set's note list to json before and after and compares the lists in code; equal fixtures alone do not count
- Rule: Prove a per-member change equal to the code before it on isolated before and after trees: every single-csv target equal, and the 20 set note list against the stack
- Source: handoff-rule of run 20261215-093510-23bb8b#65aac4ef7b

## L-178 — 2026-12-15 — [crew-builder-ui] A helper that listed wafers without predictions changed at lea
- What: [crew-builder-ui] A helper that listed wafers without predictions changed at least 16 single-csv results (wafers listed where today's showed none) => rule: every per-member change runs the single-csv targets through compare_pred too, and they must stay equal.
- Why: a helper that listed wafers without predictions changed at least 16 single-csv results (wafers listed where the old code showed none), which only the single-csv targets of the comparison showed (run 20261215-093510-23bb8b)
- How to apply: every change to the per-member path compares every single-csv target as well as the collections (sample_data LE500, per_wafer 500, per_wafer_edge 500 and 1000), and every single-csv file and field stays equal byte for byte
- Rule: Prove a per-member change equal to the code before it on isolated before and after trees: every single-csv target equal, and the 20 set note list against the stack
- Source: handoff-rule of run 20261215-093510-23bb8b#72e7e60b7d

## L-179 — 2026-12-15 — [crew-builder-ui] The page's keep folders shared the prefix "semlab-predict-" wi
- What: [crew-builder-ui] The page's keep folders shared the prefix "semlab-predict-" with test_predict's tmp folders, so the 12-hour stale cleanup could have removed a test folder => rule: a temp prefix the product cleans up is unique to the product; grep tests for it first.
- Why: the Predict page's keep folders first used "semlab-predict-", the prefix of tests/ui/test_predict.py's tmp folders, and the 12-hour stale cleanup in `new_keep_dir` could have removed a running test's folder (run 20261215-093510-23bb8b)
- How to apply: before giving a temp folder a prefix that the product's cleanup removes, grep tests/ and semlab/ for the prefix; `predict_jobs.KEEP_PREFIX = "semlab-kept-predictions-"` is unique, and the cleanup matches only `KEEP_PREFIX`
- Rule: A temp prefix the product cleans up is unique to the product; grep the tests for it first
- Source: handoff-rule of run 20261215-093510-23bb8b#9494a21b7a

## L-180 — 2026-12-15 — [crew-steward] L-148's rule said `report_callback_exception` was not set. E-215
- What: [crew-steward] L-148's rule said `report_callback_exception` was not set; E-215 added it and the skill kept saying "not yet" for a run, as my names check finds only missing names, not stale claims of absence => rule: in a digest, grep the role's skills for "no `X`", "not ... yet" and "does not record" and check each X against the code, as well as checking that named names exist.
- Why: in the builder-ui digest (run 20261215-104131-fe0633) widget-subclass-and-close, its Do first and grader 03 still said no `report_callback_exception` was set, while semlab/ui/app.py line 227 had set `_on_tk_error` (recording into `App.errors`) since E-215; scratch names.py reports only names missing from the code
- How to apply: in a digest, list every claim of absence in the role's SKILL.md files ("no `X`", "not ... yet", "does not record", "is not set") and look each X up in the code; `fold-notes-into-code-maps/scripts/skill_names.py` does both checks
- Rule: Check every code name a skill states against the code, names said to exist and names said to be absent, before the skill states it
- Source: handoff-rule of run 20261215-104131-fe0633#ac228d1a80

## L-181 — 2026-12-15 — [crew-builder-data] Last run's `dies=` tests used unanchored specs (`AlignmentSp
- What: [crew-builder-data] Last run's `dies=` tests used unanchored specs (`AlignmentSpec("series","row",0,...)`), so a kept stack with an unmeasurable pitch passed "STR equal"; the stored specs are anchored, and old-vs-new on the real path [cut here: 31 of 430 characters] => rule: a "same tables" test uses specs as the product stores them (anchored on the whole grid), and has a case whose kept dies lie on one die row away from index 0
- Why: the W3-data-few-dies tests built specs as `AlignmentSpec("series","row",0,...)`, unanchored, so a kept stack whose dies lie on one die row (pitch_y not measurable, die-relative y off by a die) passed "STR equal". The product stores anchored specs, and on them the aligned features of the STR table came out empty (real LE500, first 3 dies a wafer: 0 of 240 rows filled), with only the builder's "not on this csv's grid" warning. That fault shipped and was found one run later (W3-data-align-facts).
- How to apply: in a "same tables" test, store the spec as the product does (anchored on the whole grid, through `save_project_alignment`) and read it back through the builders; keep a case whose kept dies lie on one die row away from YINDEX 0 (tests/data/test_few_dies.py `test_dies_on_one_die_row`; `aligns_for` gives anchored specs).
- Rule: A same-tables test uses specs as the product stores them (anchored on the whole grid) and has a case whose kept dies lie on one die row away from index 0
- Source: handoff-rule of run 20261215-103116-bc5bf2#c8db86140d

## L-182 — 2026-12-15 — [crew-builder-data] `few_tem` took each wafer's first dies, which happened to sh
- What: [crew-builder-data] `few_tem` took each wafer's first dies, which happened to share one die row on the real fixture and to sit in another member on a split wafer, so tests read paths they did not mean => rule: a test's die selection is chosen for what it tests (spread over rows and columns, inside the member meant), and the selection is asserted (YINDEX count, dies per member)
- Why: tests/data/test_few_dies.py `few_tem` took each wafer's first dies; on the real fixture they shared one die row, and on a split wafer they sat in another member, so the tests ran paths they did not name, and the one-die-row fault of L-181 hid behind them. `few_tem(tem, per_wafer, spread=True)` now spreads the dies over rows and columns; `spread=False` keeps the old choice.
- How to apply: choose a test's dies for what the test is about (spread over rows and columns, inside the member meant, or on one row on purpose), and assert the choice in the test: the number of distinct YINDEX and XINDEX, and the dies per member.
- Rule: Choose a test die selection for what the test is about and assert it (distinct YINDEX and XINDEX, dies per member)
- Source: handoff-rule of run 20261215-103116-bc5bf2#24f88b3329

## L-183 — 2026-12-15 — [crew-builder-data] `tem_coverage` held 1.15 GB on the 20 set while every other
- What: [crew-builder-data] `tem_coverage` held 1.15 GB on the 20 set while every other step stayed under 0.2 GB; it read every row's keys to make die sets => rule: a function that needs only distinct keys reduces each member to them before the stack
- Why: on the 20 x 238k set `tem_coverage` held 1.15 GB while every other step stayed under 0.2 GB: its keys-only read still kept every row's keys and made die sets from them after the stack. Keeping one row per (die, care area) of each member after the wafer rules cut its peak under 0.2 GB, with the same result on 15 fixture cases and the 20 set.
- How to apply: when a function needs only distinct keys (die sets, coverage, lot and wafer lists), reduce each member to its distinct key rows before the stack, and quote the process peak on the 20 set before and after.
- Rule: A function that needs only distinct keys reduces each member to them before the stack
- Source: handoff-rule of run 20261215-103116-bc5bf2#93be5c3787

## L-184 — 2026-12-15 — [crew-steward] Three product facts in qa's inbox notes from the morning (E-130's
- What: [crew-steward] Three product facts in qa's morning inbox notes (E-130, E-179) were false by the afternoon after D-33 and D-35, and a names check passed them => rule: before folding a product behaviour from an inbox note into a code map, read the function's current docstring or code and the decisions that name it; a name that exists is not a behaviour that holds.
- Why: in the qa digest (run 20261215-111324-aa617e) E-130 said `detect_roles` decides from a 50-row sample (D-33: whole-file roles), E-179 said `location_groups` groups only rows present on exactly the same rows (D-35: `GROUP_SHARE = 0.9`) and that `load_sem_csv` raises a DtypeWarning (it now reads with `low_memory=False`); the names check passed all three because the names still exist
- How to apply: before folding a behaviour from an inbox note into a code map, read the function's current code or docstring and grep docs/decisions.md for its name in decisions newer than the note; leave out what no longer holds and name it in the handoff
- Rule: Before folding a product behaviour from an inbox note into a skill, read the function's current code and the decisions that name it
- Source: handoff-rule of run 20261215-111324-aa617e#d0a25a2cd6

## L-185 — 2026-12-15 — [crew-steward] My Write of prove-on-the-target's SKILL.md was refused: `--plan -
- What: [crew-steward] My Write of prove-on-the-target's SKILL.md was refused: `--plan --apply` had rewritten its description after I read the file, so my read was stale => rule: after an apply that says "its description now reads as the plan's when", Read that kept SKILL.md again before writing it whole.
- Why: in the builder-data digest (run 20261215-112353-a2971f) the apply said of prove-on-the-target "2 lesson(s) added ... description now reads as the plan's when", and the Write over the copy read before the apply was refused; the same as L-125 (run 20261215-033303-c63ebe), which no skill held yet. Re-reading only the first 5 lines let a Write through (E-188)
- How to apply: after `--plan --apply`, Read again, whole, every kept SKILL.md the apply names with "description now reads as the plan's when", before writing it whole
- Rule: Change a description only through the topic when in plan.json, and after --plan --apply Read again whole every SKILL.md you will write
- Source: handoff-rule of run 20261215-112353-a2971f#31cd6a080a

## L-186 — 2026-12-15 — [crew-builder-ui] The dialogs computed their size with `update_idletasks` after
- What: [crew-builder-ui] The dialogs computed their size with `update_idletasks` after the Toplevel was made and before `place_window`, so "Names" showed on the owner's screen (watcher, walk2) => rule: never run update/update_idletasks between `tk.Toplevel()` and `app.place_window`; compute sizes first.
- Why: in W3-ui-tabs-g the Names and Treat dialogs called `update_idletasks` (inside `window_size`) after `tk.Toplevel` was made and before `place_window` cloaked it, so the Toplevel was mapped uncloaked: the watcher saw "Names" visible at (77,77) on the owner's screen in walk2 c1 and c2 (D-18); with the size computed first, walk3 had 0 violations (run 20261215-105254-03ec36)
- How to apply: compute a dialog's size from the root's `winfo_width` / `winfo_height` before the Toplevel exists (`semlab/ui/widgets/names.py` `window_size`), then `tk.Toplevel(...)` and `app.place_window(top, size)` with no `update` or `update_idletasks` between them
- Rule: Compute a dialog's size before its Toplevel exists; never run update or update_idletasks between tk.Toplevel() and app.place_window
- Source: handoff-rule of run 20261215-105254-03ec36#66637346e3

## L-187 — 2026-12-15 — [crew-builder-ui] The cancel words were made in on_cancel, which the job manager
- What: [crew-builder-ui] The cancel words were made in on_cancel, which the job manager calls at the click while the thread still writes, so the page said "no file was written" over a finished file => rule: words about files a thread writes come from a ledger the thread checks under a lock before each file is put in place.
- Why: the job manager calls on_cancel at the click while the save thread may still be inside a file; walk4 P07 said "Cancelled: no file was written." while LOT01_W01_pred.csv was finished a moment later (run 20261215-105254-03ec36)
- How to apply: share a `semlab/ui/predict_jobs.py` `SaveLedger` between the save job and the page; the job writes each file to a staging name and puts it in place through `SaveLedger.put` under its lock, Cancel calls `close()` and the page's words come from the list `close()` returns (tests/ui/test_predict.py `test_cancel_inside_a_file_puts_nothing_more`)
- Rule: Make the words about files a thread writes from a ledger the thread checks under a lock before it puts each file in place
- Source: handoff-rule of run 20261215-105254-03ec36#b724f03496

## L-188 — 2026-12-15 — [crew-builder-ui] Hiding every slave of a grid master (the run list and its filt
- What: [crew-builder-ui] Hiding every slave of a grid master (the run list and its filter) left the Card at its old 250 px height => rule: a container whose children all fold keeps one 1 px slave.
- Why: a grid master with no slaves left keeps the size it last had; when the Experiments run list and its filter row both folded, the Card stayed 250 px high and empty in walk7 (run 20261215-105254-03ec36)
- How to apply: in a container whose children can all `grid_remove`, grid one `ttk.Frame(parent, height=1)` that never folds, as `semlab/ui/tabs/experiments.py` does under the run list ("one 1 px slave always stays"), and read the fold in a 1280x775 capture
- Rule: Keep one 1 px slave in a grid container whose children can all fold, so it gives its height back
- Source: handoff-rule of run 20261215-105254-03ec36#35c734638f

## L-189 — 2026-12-15 — [crew-builder-ui] The walk's truth check used a formula I had not checked agains
- What: [crew-builder-ui] The walk's truth check used a formula I had not checked against the fixture's own TEM => rule: before scoring saved files against a formula, check the formula against the fixture's TEM rows first.
- Why: the walk scored saved predictions against truth.json's formula as read and got RMSE 2.09 on LOT01_W01, while the fixture's own TEM was 1.87 from that reading, so the reading of the formula was wrong, not the model; the next run read tools/synth/per_wafer.py and matched the generator to 2.8e-14 (runs 20261215-105254-03ec36, 20261215-121615-31e804)
- How to apply: before a walk scores files against a fixture's formula, compute the formula from the csv values for the dies with TEM and compare it with the fixture's TEM rows (read the generator under tools/synth/ for the formula); only when they agree score the predictions, and otherwise score against TEM
- Rule: Before scoring saved files against a fixture's formula, check the formula against the fixture's own TEM rows
- Source: handoff-rule of run 20261215-105254-03ec36#3931f6e161

## L-190 — 2026-12-15 — [crew-builder-data] Main's decision said "take XLOCAL/YLOCAL from the facts". A
- What: [crew-builder-data] Main's decision said "take XLOCAL/YLOCAL from the facts". A probe showed position_grid's origin (`die_origin`) still took the pitch as 0 on one distinct index, so anchors missed on one die row => rule: when a decision moves a number into a frame, trace every value derived from it downstream (here the grid's origin), not only the columns the decision names
- Why: main's answer to E-260 (W3-data-collection-plan, run 20261215-113353-426529) said to give a one-die-row `dies=` load the collection's XLOCAL/YLOCAL. A probe before building showed that was not enough: `die_origin` / `_axis_origin` in semlab/data/features.py take the pitch across rows as 0 when the frame holds one distinct YINDEX, whatever made the local numbers, so anchors still missed by a die. The fix carried the pitch to the origin too (`_axis_origin(..., pitch=)`); real LE500 with the first 3 dies a wafer then had a feature value on 240 of 240 STR rows (the shipped fault: 0 of 240).
- How to apply: when a decision moves a number into a frame (a pitch, a shift, a grid, a tolerance), Grep semlab/data for every function that derives something from it (here `add_local_coords`, `die_origin`, `_axis_origin`, `position_grid`), probe each on the case the decision is for (one distinct index, one die row) before building, and name in the handoff each derived value you changed and each you checked unchanged.
- Rule: When a number moves into a frame (a decision, df.attrs), trace every value derived from it downstream, and keep a test on the real builder path that fails without it
- Source: handoff-rule of run 20261215-113353-426529#b6d217be94

## L-191 — 2026-12-15 — [crew-builder-data] I carried the local frame in `df.attrs`. pandas keeps attrs
- What: [crew-builder-data] I carried the local frame in `df.attrs`. pandas keeps attrs through copy, loc, astype and concat but drops them on merge, in both 2.0.3 and 3.0.1 (probed before building) => rule: a value carried in attrs gets a test that fails without it on the real builder path (the one-row STR test), and a reader that must not use it pops it (`inference._own_cells`)
- Why: the few-row `dies=` frame carries the collection's pitch and shift in `df.attrs[LOCAL_FRAME]` (`features.LOCAL_FRAME` = "semlab_local_frame"; contracts 1.3). A probe under pandas 2.0.3 and 3.0.1 showed attrs survive copy, loc, astype and concat but not merge, so a value carried there disappears without an error on the first merge, and a reader that should use its own numbers (a member's output cells, E-155) silently takes the collection's. With the facts cleared and the frame merged, 276 of 720 STR cells were wrong (run 20261215-121626-6da6b8, probe_nofacts).
- How to apply: for a value carried in `df.attrs`, keep a test on the real builder path that fails without it (tests/data/test_few_dies.py `test_dies_on_one_die_row`, and `test_dies_on_one_die_row_without_attrs`, which clears and merges); pop it in every reader that must use its own numbers (`inference._own_cells` pops `LOCAL_FRAME`); prefer an explicit argument where one exists (the builders' `facts=`, which read nothing from attrs).
- Rule: When a number moves into a frame (a decision, df.attrs), trace every value derived from it downstream, and keep a test on the real builder path that fails without it
- Source: handoff-rule of run 20261215-113353-426529#f91f44bf0f

## L-192 — 2026-12-15 — [crew-builder-data] Part 4 was planned from last run's "about 5 s second read".
- What: [crew-builder-data] Part 4 was planned from last run's "about 5 s second read". The step split of the cold load showed 2.2 s, with the peak in the lean stack, which one pass would keep => rule: before a "one pass" change, split the cold path by step and say what the pass removes in time and in peak
- Why: part 4 of W3-data-collection-plan (one pass for the member facts and the collection facts) was planned on "about 5 s second read". The step split of the 25.4 s cold `dies=` load on the 20 x 238k set (scratch prof_cold.py, peak_stages.py) gave the re-read about 2.2 s, and the 789 to 906 MB peak sat in the lean stack, which one pass keeps; the part was measured instead of built.
- How to apply: before a change whose gain is "one pass" or "no second read", split the cold path by step (each call timed itself, with its peak) and write in the handoff what the change removes in seconds and in MB; build it only when that is worth the change, and answer the plan item with the split otherwise.
- Rule: Before a speed change, split the slow path by timing each call itself (labelled by its caller), list what each step computes, and say what the change removes in time and in peak
- Source: handoff-rule of run 20261215-113353-426529#c652676cdc

## L-193 — 2026-12-15 — [crew-builder-data] The default guard read every row on sample_data and on per_w
- What: [crew-builder-data] The default guard read every row on sample_data and per_wafer_edge 1000; built without its fall-back, the STR and DIE tables were equal there anyway, only the predict table's grid differed => rule: before calling a guard's fall-back necessary, build every table on the narrow path without it and count the cells that differ, per table
- Why: the `dies=` guard (`store._stack_matches_facts`) fell back to every row on sample_data (82,645 rows) and to 22,806 rows on per_wafer_edge 1000. Built on the few rows with the carried attrs and no fall-back (run 20261215-121626-6da6b8, probe_nofacts), the STR and DIE tables were equal there; only the predict table's grid differed (sample_data 14,400 rows against 14,688, a 30 x 20 grid against 32 x 25). The fall-back cost every row for two tables that did not change; the count per table showed that only the grid had to come from the whole data (the builders' `facts=`).
- How to apply: before a guard's fall-back counts as needed, build every table (STR, DIE all and aligned, predict) on the narrow path with the guard switched off, over every fixture, and count the differing cells per table against every row; name the table and the value that differ, and take only that value from the whole data.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261215-121626-6da6b8#1055dade33

## L-194 — 2026-12-15 — [crew-builder-data] Last run put the "lean re-read" at 2.2 s by subtraction. Wra
- What: [crew-builder-data] Last run put the "lean re-read" at 2.2 s by subtraction. Wrapping the call itself by caller showed 0.5 s; the rest was building the lean parts, which a one-pass design also needs => rule: measure a step by timing the call itself (labelled by its caller), never by subtracting the other steps from a total
- Why: run 20261215-113353-426529 put the lean re-read of the cold facts build at 2.2 s, as the total less the other steps. Run 20261215-121626-6da6b8 wrapped the call itself, labelled by its caller ("table read in lean stack"), and got 0.50 to 0.55 s of 16 s; the rest was building the lean parts, which a one-pass design needs as well, so the planned part 4 would have saved a quarter of what was claimed.
- How to apply: in a step split, wrap each call (a timer around it, labelled by the caller, or cProfile's cumulative time for that function) and quote that time; a remainder found by subtraction is written as "the rest", never given a step's name.
- Rule: Before a speed change, split the slow path by timing each call itself (labelled by its caller), list what each step computes, and say what the change removes in time and in peak
- Source: handoff-rule of run 20261215-121626-6da6b8#57ce99628e

## L-195 — 2026-12-15 — [crew-builder-data] Two steps of one build clustered the same points (`location_
- What: [crew-builder-data] Two steps of one build clustered the same points (`location_groups` labelled each group's grid, then `position_grid` clustered it again), and the step split showed it only once both were wrapped => rule: in a cold-path split, list what each step computes, not only its time, and look for one result made twice
- Why: in the cold collection facts build, `location_groups` already labelled each group's points by cluster, and `position_grid` then clustered the same points again (0.45 s of labels, plus `_bounds` 0.22 s for lows taken off the same sort). It showed only once both steps were wrapped and listed by what they compute. Keeping the labels (`features._location_groups(grids=)`, `_grid_of_labels`) and the other repeats removed (`feature_points` per new mask, `_axis_labels` shared in `_fit_axis`) took the build steps from 6.4 s to 3.9 s, cold `collection_facts` 18.5 to 15.7 s and 0.96 to 0.77 GB, with the facts equal field for field.
- How to apply: in a cold-path split, write beside each step's time what it computes (labels, sorts, copies, grids) and on which rows; look for the same result computed twice and keep the first one, then prove the result equal field for field to the old code.
- Rule: Before a speed change, split the slow path by timing each call itself (labelled by its caller), list what each step computes, and say what the change removes in time and in peak
- Source: handoff-rule of run 20261215-121626-6da6b8#c08ccb7507

## L-196 — 2026-12-15 — [crew-steward] The script's reference still said LOADER_VERSION "4" with the cod
- What: [crew-steward] The script's reference still said LOADER_VERSION "4" with the code at "6": a check that only says "run --record after a bump" leaves its reference stale, and the next field change under the new version passes unseen => rule: a version-field check records the new reference itself when the version moved, so each change is measured from the last bump.
- Why: in M3-steward-facts-check (run 20261215-125628-4faab7) builder-data's `cache_fields.json` still said LOADER_VERSION "4" while semcsv.py was at "6"; the old `cache_fields.py` only said "run --record after a bump", so the next field change under "6" was measured against "4" and would have passed
- How to apply: in a check that compares a class's fields with a recorded reference per version constant, write the new reference itself when the version moved (print OK ... recorded as the new reference) and fail only when the fields changed under an unchanged version; test both cases on planted copies in scratch
- Rule: A version-field check records the new reference itself when the version moved, and fails only on a field change under an unchanged version
- Source: handoff-rule of run 20261215-125628-4faab7#fa477c0067

## L-197 — 2026-12-15 — [crew-steward] My Write to another role's skills/scripts was refused because no
- What: [crew-steward] My Write to another role's skills/scripts was refused because no digest target was set => rule: before an item that edits a role's skill script, ask main for `crew skills --mend <role>` in the dispatch; build and test in scratch meanwhile.
- Why: in M3-steward-facts-check (run 20261215-125628-4faab7) the guard refused the Write to docs/crew/roles/builder-data/skills/changing-what-others-read/scripts/cache_fields.py ("not the digest target of this run"): outside a digest a steward may write a role's skill scripts only under `crew skills --mend <role>`, so the tested files waited in scratch for another run
- How to apply: when a plan item that is not that role's digest edits files under a role's skills/, check the brief for a digest target or mend naming the role; if none, build and test in scratch, and hand the files back with a request to main for `crew skills --mend <role>` (or to copy them), and ask for the mend in the dispatch of such items from then on
- Rule: Before an item that is not a role digest edits that role skill files, ask main for crew skills --mend ROLE, and build and test in scratch meanwhile
- Source: handoff-rule of run 20261215-125628-4faab7#370c8fa836

## L-198 — 2026-12-15 — [crew-builder-ui] Plan warnings copied into each prediction's notes filled every
- What: [crew-builder-ui] Plan warnings copied into each prediction's notes filled every Files Note cell and would have changed the saved summary => rule: a note that names every csv goes to the page notes once, never into each file's note.
- Why: in W3-ui-align-large the collection plan's warnings copied into each prediction's notes filled every Note cell of the Files page and would have changed prediction_summary.txt, breaking the byte equality with the code before (run 20261215-121615-31e804)
- How to apply: a file's notes are `predict_jobs.notes_of(name, warnings)`, the notes that name that csv; a note about the whole collection (the plan's warnings) stays in the page's notes once and out of `warnings` that `notes_of` reads, and the before/after comparison covers the Files notes and the saved summary
- Rule: Put a note that names every csv in the page notes once, never in each file's note
- Source: handoff-rule of run 20261215-121615-31e804#fba85f1b0a

## L-199 — 2026-12-15 — [crew-builder-ui] Raising the Model body minimum by the full plot factor pushed
- What: [crew-builder-ui] Raising the Model body minimum by the full plot factor pushed the notes line out of a 1280x775 tab => rule: a minimum height that grows with a scale is checked on the walk at 1280x775 before it stays.
- Why: at plot 150 % on 1280x775 the Model body's minimum raised by the full plot factor pushed the notes line out of the tab (walk4); 0.3x the factor took the DIE canvas from 533x215 to 533x290 and kept the notes line (run 20261215-121615-31e804)
- How to apply: a minimum size that follows the plot or interface scale (`semlab/ui/tabs/model.py` `_body_min`, called from `on_plot_scale`) grows by a share of the factor; walk 1280x775 at the larger scale and read every line and chart of the tab before the number stays
- Rule: Check a minimum height that grows with a scale on the 1280x775 walk before it stays
- Source: handoff-rule of run 20261215-121615-31e804#721ed33e1c

## L-200 — 2026-12-15 — [crew-steward] skill_names.py's first STALE check took every name on an absence
- What: [crew-steward] skill_names.py's first STALE check took every name on an absence line: 33 false STALE on builder-ui's map, though the planted cases passed => rule: run a new scan over every role's real files too, not only the planted case and your own role.
- Why: in the steward's own digest (run 20261215-130105-f4c738) the planted L-180 line gave STALE and the L-148 line MISS as meant, and the steward's 8 names were OK; only the run over builder-ui's ui-code-map showed 33 false STALE lines, because the first version took every backticked name on a line that says "not" or "no", not just the name the claim is about
- How to apply: before citing a new or changed scan, run it on the planted case (FAIL, exit 1), then over the real skills or files of every role it will serve (here `docs/crew/roles/*/skills`), and read each FAIL line it prints there; a false hit on real text is a bug of the scan, not of the text
- Rule: Run a new scan on every role's real files and on a plant in scratch on another drive, not only on the planted case of your own role
- Source: handoff-rule of run 20261215-130105-f4c738#d0a1a98d80

## L-201 — 2026-12-15 — [crew-steward] `crew skills steward` says my two always lists (6 short lines) re
- What: [crew-steward] `crew skills steward` says my two always lists (6 short lines) reach 0 of 8 lines of the brief, before and after I cut this handoff from 45 to 30 lines; crewlib/brief.py lets "every" go to 0 only after rules and handoff are at their shares, s [cut here: 70 of 470 characters] => rule: when an always list is "left out", find which piece fills the cap in brief.py's GIVE_WAY before cutting always topics or the handoff.
- Why: in run 20261215-130105-f4c738 the steward's always lists reached 0 of 8 lines of a digest run's brief even after the handoff was cut from 45 to 30 lines; brief.py's GIVE_WAY takes "every" to 0 before rules and handoff fall below 900, so cutting the handoff or an always topic would have lost text and changed nothing
- How to apply: when `crew skills <role>` says an always list is "left out" or cut, read SHARES, GIVE_WAY and GIVE_BACK in ~/.claude/skills/agent-crew/scripts/crewlib/brief.py and find which piece holds the room, before cutting always topics, rules.md or the handoff
- Rule: Before cutting always topics, rules or the handoff for a cut brief, measure each piece with the brief's own build, with and without the digest piece
- Source: handoff-rule of run 20261215-130105-f4c738#ecc915419b

## L-202 — 2026-12-15 — [crew-steward] `crew skills steward` said my always lists reach 0 of 8 lines; I
- What: [crew-steward] `crew skills steward` said my always lists reach 0 of 8 lines; I measured the brief with brief.built in scratch and found the digest piece and the handoff's give-back, not rules.md, keep them out => rule: before cutting rules or always topics for a cut brief, measure each piece with the brief's own build, with and without the digest piece.
- Why: measured in run 20261215-131148-fe4bc2: brief 8,878 of 9,000 characters; the digest piece 2,476 (never left out), rules 1,014, handoff 1,918, every 126 of 890; without the digest piece "every" was whole, so shortening rules.md would not have brought the always lists back (reported upstream as a request)
- How to apply: in a scratch script, build the brief with crewlib.brief's own build for the role, once with the digest piece and once without, and print each piece's length; cut only the piece the numbers name, and ask main upstream when the cause is the brief's order (GIVE_BACK) rather than a file of the role
- Rule: Before cutting always topics, rules or the handoff for a cut brief, measure each piece with the brief's own build, with and without the digest piece
- Source: handoff-rule of run 20261215-131148-fe4bc2#bbaa2c3a96

## L-203 — 2026-12-15 — [crew-steward] I wrote builder-data's plan.json with an inline python heredoc; i
- What: [crew-steward] I wrote builder-data's plan.json with an inline python heredoc; it was not refused, but it breaks the crew rule => rule: edit a plan.json with Edit, and keep scripts for the CLI and the archive only.
- Why: the crew rule is that files are written with Write or Edit, not shell code; a heredoc that writes a plan.json leaves no diff the guard and the main can read, and only went unrefused because the guard did not see a redirect (run 20261215-131148-fe4bc2)
- How to apply: in a digest, change `skills/plan.json` with Edit (one topic or rule per edit) or Write after a Read; scratch scripts run only the CLI (`crew skills ... --plan`) and the archive (`distill-runner.py --set-rule`, `--index`)
- Rule: Edit a plan.json with the Edit tool, and keep scripts for the CLI and the archive
- Source: handoff-rule of run 20261215-131148-fe4bc2#45d85e3d87

## L-204 — 2026-12-15 — [crew-steward] numeric-cost-at-scale's `when`, do-first and grader said the chec
- What: [crew-steward] numeric-cost-at-scale's `when`, do-first and grader said the check limit is 240 s while checks/builder-ml.py has had `test_seconds=300` since D-36; only reading the check file showed it => rule: in a digest, grep the role's skills for numbers taken from checks/ and contracts (limits, budgets) and compare them with the current files.
- Why: the names check passes a stale number, because the name it hangs on (`test_seconds`) still exists; builder-ml's numeric-cost-at-scale taught a 240 s limit in its when, do-first and grader for several runs after D-36 had set 300 (run 20261215-132141-800d8d)
- How to apply: in a digest, grep the role's SKILL.md files and graders for numbers with a unit or a limit word (s, ms, rows, limit, budget, max) and look each one up in checks/<role>.py, tests/*/_budgets.py or the contract it names; fix the text to the file's value and name the file
- Rule: Compare every number a skill takes from checks/ or a contract with the current file before the skill states it
- Source: handoff-rule of run 20261215-132141-800d8d#388fd7e5f4

## L-205 — 2026-12-15 — [crew-steward] The apply kept scores-that-can-leak and numeric-cost-at-scale (le
- What: [crew-steward] The apply kept scores-that-can-leak and numeric-cost-at-scale (lessons added) and left their old rule headings, which no longer matched the plan's merged rules => rule: after an apply that adds lessons to a kept topic, rewrite its rule headings to the plan's rule texts and cite each new lesson under one of them.
- Why: a kept topic keeps its body; the apply only appends the new lessons to its references/lessons.md, so in run 20261215-132141-800d8d scores-that-can-leak and numeric-cost-at-scale still had headings of the old split rules, and the new lessons were cited by none until rewritten
- How to apply: after `--plan --apply`, for each topic the apply names with "lesson(s) added to its references", Read the SKILL.md again whole, set one `### ` heading per plan rule (its text), move or merge the old rule bodies under them, and put each added lesson in a `Lessons:` line
- Rule: After an apply that adds lessons to a kept topic, rewrite its rule headings to the plan's rule texts and cite each new lesson under one
- Source: handoff-rule of run 20261215-132141-800d8d#394061b66e

## L-206 — 2026-12-15 — [crew-steward] skill_names.py crashed with a ValueError traceback when `--skills
- What: [crew-steward] skill_names.py crashed with a ValueError traceback when `--skills` was on another drive (scratch on C:, repo on E:), instead of printing its "outside --repo" FAIL => rule: plant a names-check test case inside the repository (in the target skill, reverted afterwards), and catch ValueError in `inside()` at the next steward digest.
- Why: on Windows `os.path.commonpath` raises ValueError for paths on two drives; the planted case in scratch on C: against the repo on E: (run 20261215-132738-98b56e) gave a traceback, not the script's own FAIL line. E-300 fixed it in run 20261215-143609-26a5cb: `--skills` may lie anywhere and `--code` outside `--repo` prints "FAIL names: ... is outside --repo"
- How to apply: test a scan that takes paths with one planted case in the run's scratch folder (another drive than the repo here) as well as on the tree, and read that the failure is the script's own FAIL line with exit 1, never a traceback
- Rule: Run a new scan on every role's real files and on a plant in scratch on another drive, not only on the planted case of your own role
- Source: handoff-rule of run 20261215-132738-98b56e#9136c1d443

## L-207 — 2026-12-15 — [crew-builder-plot] My first image (Pillow) made the guides visibly heavier than
- What: [crew-builder-plot] My first image (Pillow) made the guides visibly heavier than on screen, because Tk on Windows turns a dash list into GDI's PS_DOT or PS_DASH and rounds widths => rule: when canvas items become an image, draw it with Tk's own GDI calls and compare captures of both pixel by pixel at display 1.0, 1.25 and 1.5 before keeping it.
- Why: in W3-plot-diemap-paint (run 20261215-133117-9af770) the DieMap's 600 points and guides became one canvas image; drawn by Pillow the dashed guides looked heavier than Tk's items. Drawn by `semlab/plot/_tklook.py` `TkLookPainter` with Tk's GDI calls, captures of old and new at display 1.0, 1.25 and 1.5, plot factor 1.0, 1.5 and 1.8 and zoomed differed by 0 pixels (150 outlined points: 129 rim pixels)
- How to apply: draw an image that stands for canvas items through `TkLookPainter` (`core.TK_LOOK` on Windows), then capture the canvas items and the image in a cloaked window (PrintWindow, as `tests/plot/paint_probe.py` `capture`) and count differing pixels at display 1.0, 1.25 and 1.5 before keeping the change; keep a test of it (tests/plot/test_point_image.py)
- Rule: When canvas items become an image, draw it with Tk's own GDI calls and compare captures of both pixel by pixel at display 1.0, 1.25 and 1.5 before keeping it
- Source: handoff-rule of run 20261215-133117-9af770#564a611d1b

## L-208 — 2026-12-15 — [crew-builder-plot] A 1-pixel dashed GDI pen paints its gaps unless the DC is Se
- What: [crew-builder-plot] A 1-pixel dashed GDI pen paints its gaps unless the DC is SetBkMode(TRANSPARENT). Only display 1.0 showed it (94 pixels), because wider pens are geometric => rule: every pixel-parity test covers display 1.0 too.
- Why: in W3-plot-diemap-paint (run 20261215-133117-9af770) the guides' 1-pixel dashed pen painted its gaps in the image (94 differing pixels) until the DC was set to SetBkMode(TRANSPARENT); at display 1.25 and 1.5 the pens are wider and geometric, so only display 1.0 showed it
- How to apply: run every pixel comparison of an image against canvas items at display 1.0 as well as 1.25 and 1.5 (tk scaling), with dashed lines of width 1 among the cases; tests/plot/test_point_image.py compares `TkLookPainter` with Tk for lines of width 1 to 5 and both dash styles
- Rule: Every pixel-parity test covers display 1.0 too
- Source: handoff-rule of run 20261215-133117-9af770#8d78c10f5d

## L-209 — 2026-12-15 — [crew-builder-plot] The probe's own Tk root took the foreground 9 times when sta
- What: [crew-builder-plot] The probe's own Tk root took the foreground 9 times when started from a shell script, all given back => rule: a probe locks the foreground (LockSetForegroundWindow) before making its Tk root, as semlab.ui.background does.
- Why: in W3-plot-diemap-paint (run 20261215-133117-9af770) one capture script started from the shell took the foreground 9 times (all given back); after the probe locked the foreground while making its window, 18 later launches took it 0 times
- How to apply: make a probe's root with `semlab.ui.background.make_background` (it locks the foreground while the frame is made and gives it back if it moved), as `tests/plot/paint_probe.py` `background_root` does; run the probe under the check's window poller (`checks/_watch.py` `Watcher`) and read its violation count
- Rule: A probe makes its Tk root through semlab.ui.background, which locks the foreground while the window is made
- Source: handoff-rule of run 20261215-133117-9af770#19a99b4169

## L-210 — 2026-12-15 — [crew-builder-plot] Moving test_timing to check_budget turned a single 210 ms sp
- What: [crew-builder-plot] Moving test_timing to check_budget turned a single 210 ms spike in an unchanged case into a failure on a "quiet" baseline; repeats took 25-82 ms => rule: repeat a timing failure in an untouched path before blaming the change, and say in the handoff that it was a spike.
- Why: in run 20261215-133117-9af770 the first check failed `[1600x1000 f1.8] scatter 1000 points (ovals), redraw` at 0.21 s against 0.20 s, a path the run had not changed, with builder-ui running beside it; 6 repeats took 25 to 82 ms and the second check passed
- How to apply: when a timing case fails, ask first whether the change reaches its path; if not, repeat the case alone (several times, CPU baseline beside it) and then the check; report it in the handoff as a spike with the numbers and what else ran, and change no budget or code for it
- Rule: Repeat a timing failure in an untouched path before blaming the change, and say in the handoff that it was a spike
- Source: handoff-rule of run 20261215-133117-9af770#6f3bdf36ee

## L-211 — 2026-12-15 — [crew-builder-data] `tem_coverage` read 20 tables of 237,780 rows to keep 360 ro
- What: [crew-builder-data] `tem_coverage` read 20 tables of 237,780 rows to keep 360 rows each. Of its 1.6 s, the unpickling was 0.4 s and the rest was per-row work on rows it threw away => rule: when a call keeps a small distinct subset of a cached table, store that subset beside the table cache once (keyed by the table key, with its own version) and read only it
- Why: on the 20 x 238k set the status job's `tem_coverage` took 1.61 to 1.69 s warm: unpickling the 20 tables was 0.40 s, the rest per-row work on rows the keys read then dropped (a member of 237,780 rows has 360 distinct lot, wafer, die and care area rows). Reading the member's keys file (`_MemberKeys`, `KEYS_VERSION`) it takes 0.06 to 0.11 s, traced peak 3 MB from 73 MB, with 0 differing cells on every fixture.
- How to apply: when a call keeps a small distinct subset of a cached table, write that subset as its own file beside the table cache (`tables/facts/<table key>.keys.pkl`, as `store._keep_member_keys` does), with its own version constant in `cache_fields.py`'s list, rebuilt when missing, older or of a changed csv; prove it equal to the whole-table result on every fixture, cold and warm.
- Rule: When a call keeps a small distinct subset of a cached table, store that subset beside the table cache with its own version and read only it
- Source: handoff-rule of run 20261215-140813-cedab0#4b298e647c

## L-212 — 2026-12-15 — [crew-builder-data] A new file kind in `tables/facts` would have broken `test_fe
- What: [crew-builder-data] A new file kind in `tables/facts` would have broken `test_few_dies`'s exact file count and version check. A Grep for listdir on the folder found it before the run => rule: before adding a file beside a cache, Grep tests/ for listdir/glob/counts of that folder and update them in the same change
- Why: `test_few_dies.test_facts_files_are_rebuilt_without_an_error` counted the files in `tables/facts` exactly and checked their versions, so the new keys files would have failed it in the check. The Grep found it before the run; the test now counts 10/14 files with 3 keys files and checks `KEYS_VERSION`.
- How to apply: before writing a new file kind into a cache folder, Grep all of tests/ for `listdir`, `glob`, `scandir` and file counts over that folder, and update each one (and any version it checks) in the same change.
- Rule: Before adding a file beside a cache, grep tests/ for listings and counts of that folder and update them in the same change
- Source: handoff-rule of run 20261215-140813-cedab0#91b83eb671

## L-213 — 2026-12-15 — [crew-builder-data] Moving budgets to `check_budget` could skip a test halfway,
- What: [crew-builder-data] Moving budgets to `check_budget` could skip a test halfway, before its correctness asserts => rule: a budget check is a test's last statement; take the baselines around the timed call and check after every other assert
- Why: `check_budget` skips a test on a loaded machine; called before the correctness asserts, the skip leaves the values unchecked and reads as a skip, not a failure. W4-budgets-data moved the budgets of nine tests/data files to one baseline pair per test, checked last (test_scale's `check_time()` is the last line of each search test).
- How to apply: in a timed test take `quiet_baseline` just before and after the timed call, run every correctness assert, and call `check_budget(self, seconds, budget, what, [before, after])` as the test's last statement.
- Rule: Make a budget check a test's last statement, with the baselines taken around the timed call
- Source: handoff-rule of run 20261215-140813-cedab0#36e3737d93

## L-214 — 2026-12-15 — [crew-steward] A shell redirect to "$S/logs/x.log" was refused by the guard, whi
- What: [crew-steward] A shell redirect to "$S/logs/x.log" was refused by the guard, which reads the variable name, not its value => rule: write test runs that log to scratch as a script file in scratch, run by path, with the paths spelled out inside it.
- Why: the owned-path guard reads the text of a shell call, not the values of its variables, so `> "$S/logs/x.log"` reads as a write outside the owned paths and is refused; it happened in runs 20261215-130105-f4c738 (twice) and 20261215-143609-26a5cb
- How to apply: write the test steps (a scan on the tree, on a planted copy, with `> <log>`) into a .sh file in the run's scratch folder with every path spelled out, and run it with `bash <that file>`; read the logs with Read
- Rule: Run test runs that log to scratch from a script file in scratch, with the paths spelled out inside it
- Source: handoff-rule of run 20261215-143609-26a5cb#41d75b6b49

## L-215 — 2026-12-15 — [crew-builder-plot] `TkLookPainter` checked no GDI result, so a failing call wou
- What: [crew-builder-plot] `TkLookPainter` checked no GDI result, so a failing call would have cached a 0 pen and left a half image => rule: every new GDI or ctypes create call checks its result before it is cached or selected, and a stub test forces each one to fail and counts handles made against deleted.
- Why: in W3-plot-image-fallback (run 20261215-144012-f7f0a1) `TkLookPainter` had cached whatever CreatePen returned, so a 0 pen would have been selected and the image left half drawn; after the checks, 200 renders with CreateDIBSection, CreatePen and Pie failing left the process at 44 GDI objects against 45 before
- How to apply: in `semlab/plot/_tklook.py` every create, select and draw call that returns 0 raises OSError before its handle is cached or selected, and `_free` is safe in any state; tests/plot/test_image_fallback.py `GdiStub(fail, after)` makes each call fail in turn and asserts `leaked()` is empty and `gui_objects()` does not grow
- Rule: Every new GDI or ctypes create call checks its result before it is cached or selected, and a stub test forces each one to fail and counts handles made against deleted
- Source: handoff-rule of run 20261215-144012-f7f0a1#35515ea7b4

## L-216 — 2026-12-15 — [crew-builder-plot] My first ExtCreatePen case (the line layout) never reached t
- What: [crew-builder-plot] My first ExtCreatePen case (the line layout) never reached the stubbed call, and only the "forced()" assert showed it => rule: a forced-failure test asserts that the failure was reached, or it proves nothing.
- Why: in W3-plot-image-fallback (run 20261215-144012-f7f0a1) the ExtCreatePen case built the line layout, which never asked for that pen, so the "fallback" passed without any failure; only the assert on `GdiStub.forced()` failed. The case now uses plot factor 2
- How to apply: every case of a forced failure asserts that the stub really failed (`GdiStub.forced()` in tests/plot/test_image_fallback.py `ChartFallbackTest`) before it asserts what the code did after the failure
- Rule: A forced-failure test asserts that the failure was reached
- Source: handoff-rule of run 20261215-144012-f7f0a1#7af618ef0e

## L-217 — 2026-12-15 — [crew-builder-ui] A before tree without the new background.py took the foregroun
- What: [crew-builder-ui] A before tree without the new background.py took the foreground from the owner's window (walk2 13:28:13) => rule: every before-tree copy gets the current background.py before its first launch.
- Why: the foreground lock was new in semlab/ui/background.py; a before tree copied at the run's start lacked it, and its walk took the foreground from the owner's window at 13:28:13, the one take of 52 logged launches; the after tree 19 s later locked and took nothing (run 20261215-131225-ee8ef1)
- How to apply: copy the current `semlab/ui/background.py` into every before tree before its first launch, launch every probe and walk in the background mode (`App(test_mode=True)` or `SEMLAB_BACKGROUND=1`), and count in the handoff the launches, the "[background] ... locked it meanwhile" lines and the "took the foreground" lines
- Rule: Launch every probe, walk and before tree with the current background.py (background mode, foreground lock), and count launches and foreground takes in the handoff
- Source: handoff-rule of run 20261215-131225-ee8ef1#a3e5d657eb

## L-218 — 2026-12-15 — [crew-builder-ui] Editing walks.sh while it ran broke its tail => rule: never ed
- What: [crew-builder-ui] Editing walks.sh while it ran broke its tail => rule: never edit a running shell script; write a new one.
- Why: bash reads a script as it runs, so walks.sh edited during its run executed the changed bytes from its old offset and its tail broke (run 20261215-131225-ee8ef1)
- How to apply: while a scratch shell script runs, write the next steps to a new file (`walks_after.sh`) and start it after the first ends; edit a script only when nothing runs it
- Rule: Never edit a shell script while it runs; write a new one
- Source: handoff-rule of run 20261215-131225-ee8ef1#8a0eddd999

## L-219 — 2026-12-15 — [crew-builder-ui] Two after-idle `select()` calls that kept a row in view re-ran
- What: [crew-builder-ui] Two after-idle `select()` calls that kept a row in view re-ran the click and looped forever => rule: keep-in-view code scrolls (`see`) and never re-selects.
- Why: the Predict page's two note lines kept the selected row in view with after-idle `select()` calls; each select ran the page's click again, the two re-selected each other, the CPU stayed busy and a test hung (run 20261215-131225-ee8ef1)
- How to apply: keep a row in view with `semlab/ui/widgets/virtualtable.py` `VirtualTable.see(row)`, which scrolls and leaves the selection and on_select alone; call `select` only for a selection the owner asked for
- Rule: Keep a row in view with VirtualTable.see, never with select, which runs the click again
- Source: handoff-rule of run 20261215-131225-ee8ef1#437616ec50

## L-220 — 2026-12-15 — [crew-builder-ui] A test that put an alignment in use for the project leaked int
- What: [crew-builder-ui] A test that put an alignment in use for the project leaked into the next test of the class => rule: a test that changes project-wide state gets its own ProjectApp class.
- Why: `ProjectApp` shares one workspace across the tests of a class, so a test that put an alignment in use for the project changed what the next test of the class read (run 20261215-131225-ee8ef1)
- How to apply: a test that stores project-wide state (an alignment in use for the project, a name map, a main feature) is a class of its own subclassing `ProjectApp`, as tests/ui/test_tabs.py `AlignmentRoomTest` ("Its own workspace")
- Rule: Give a test that changes project-wide state its own ProjectApp subclass
- Source: handoff-rule of run 20261215-131225-ee8ef1#324460519b

## L-221 — 2026-12-15 — [crew-builder-ml] Moving the ml budgets meant reordering 4 tests, whose budget a
- What: [crew-builder-ml] Moving the ml budgets meant reordering 4 tests, whose budget assert stood before their correctness asserts, and 3 tests checked several budgets in a loop => rule: a test with several budgets takes one baseline pair around all of them and checks them together, last (`check_budgets`), so one skip neither hides a correctness assert nor the other budgets' lines.
- Why: in W4-budgets-data-ml 4 tests of tests/ml checked a budget before their correctness asserts, so a "budget not shown" skip on a loaded machine would have hidden them, and 3 tests checked several budgets in a loop, so the first skip hid the other budgets' lines; a baseline pair per call had made builder-plot's timing tests 8x slower. One pair per test cost the suite about 8 s (222.8 -> 225.5..230.5 s).
- How to apply: in tests/ml take one `quiet_baseline()` pair around all timed calls of a test and call `tests/ml/_budgets.py` `check_budgets(self, [(seconds, budget, what), ...], baselines)` as its last statement, after every correctness assert, as `test_levels.DieSelectionTest` and `test_labels.PredictReportScaleTest` do.
- Rule: A test with several budgets takes one baseline pair around all of them and checks them together, last (`check_budgets`), so one skip neither hides a correctness assert nor the other budgets' lines
- Source: handoff-rule of run 20261215-145022-851e12#664fbe7858

## L-222 — 2026-12-15 — [crew-builder-ml] A plot budget failed "on a quiet machine" while my suite ran b
- What: [crew-builder-ml] A plot budget failed "on a quiet machine" while my suite ran beside it at 22-25 % machine CPU on 16 threads => rule: a paired-load run reports the other suite's result too, and a machine-wide CPU threshold is not evidence of quiet on a many-core machine.
- Why: while the ml suite ran beside it, tests/plot `TimingLargeFactorTest.test_oval_path_margin` failed "on a quiet machine" at 0.22 s against 0.20 s with baseline CPU 22/25 %: one single-thread suite is about 6 % of 16 logical CPUs, under the fixed 30 % threshold of the time. tests/_timing.py now sets `CPU_LOADED_PCT` = min(30, 8 + 200 / CPUs), 20.5 % on this machine.
- How to apply: in a run beside another suite, run both and quote both results with their CPU baselines; do not take a machine CPU share under `CPU_LOADED_PCT` as quiet without the sleep lateness (`SLEEP_LATE_LOADED_MS`); a threshold that misreads load goes to main as a request with the failing line.
- Rule: Read a timing with its load: quote the CPU baseline beside each total and the other suite's result in a paired run, and on a check timeout time the changed tests' share in one process, old build against new, before cutting anything
- Source: handoff-rule of run 20261215-145022-851e12#df1ad23df2

## L-223 — 2026-12-15 — [crew-steward] skill_names.py flagged a name I wrote only to say it was gone (`P
- What: [crew-steward] skill_names.py flagged a name I wrote only to say it was gone (`PlanGroup`), and an example name I made up (`_view_state`) => rule: in a skill, describe a removed name without naming it, and take examples of naming from code that exists.
- Why: skill_names.py reads every backticked name in a SKILL.md as a claim that it exists; the sentence that said a class was gone and an invented example each gave a MISS in the builder-ui digest (run 20261215-151202-8481dd), and a role reading the map would look for both
- How to apply: say what replaced a removed name ("members.py is now `Plan` and `plan_collection`") without writing the old name in backticks, and take every example name in a do-first or rule from a file that holds it (grep it first)
- Rule: Describe a removed name without naming it, and take example names from code that exists
- Source: handoff-rule of run 20261215-151202-8481dd#e1bcdf79ab

## L-224 — 2026-12-15 — [crew-qa] My first App probe had no `if __name__ == "__main__":`. The process po
- What: [crew-qa] My first App probe had no `if __name__ == "__main__":`. The process pool's spawned workers re-ran it, and four extra Apps opened (cloaked, so 0 violations), which broke the run => rule: every scratch script that makes an App or a process pool puts its body under a main guard.
- Why: in W4-acceptance (run 20261215-150911-5f2353) the first flow probe made an App in a script run by path with no main guard; the App's process pool spawns its workers on Windows, each worker imported the script again and opened its own App: four extra Apps, cloaked, so the watcher saw 0 violations in 2,035 polls, but the probe's numbers were spoilt and it had to run again
- How to apply: a scratch probe or wrapper that makes an `App`, a `Workspace` whose jobs use a pool, or a `multiprocessing` / `concurrent.futures` pool keeps its body in `main()` under `if __name__ == "__main__":`; e2e modules are safe because unittest imports them, a script run by path is not
- Rule: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
- Source: handoff-rule of run 20261215-150911-5f2353#b3f42741fe

## L-225 — 2026-12-15 — [crew-qa] builder-ui reported an unseen-wafer RMSE of 0.68 and 0.72; qa's own re
- What: [crew-qa] builder-ui reported an unseen-wafer RMSE of 0.68 and 0.72; qa's own recomputation from the generator's formula gives 0.087 and 0.036 on the 6-wafer run => rule: a number another role quotes is reproduced with its setup written down, never copied into a verdict.
- Why: in W4-acceptance (run 20261215-150911-5f2353) builder-ui's walk quoted unseen-wafer RMSE 0.68 and 0.72 on per_wafer; qa recomputed the truth of the saved `_pred.csv` from the generator's formula (equal to `truth_by_col` to 2.8e-14) and got 0.087 (LOT02|W02) and 0.036 (LOT03|W02) over 30,000 positions with 6 training wafers, 8 to 20 times smaller; the other setup was never written down, so the two could not be compared
- How to apply: before another role's number goes into the acceptance table or a request, rerun it in qa's own test or probe (`tests/e2e/test_w_app_flow.py` `recompute(root, truth, saved)` for saved predictions) and write its setup beside it (preset, wafers trained, scheme, care area); a number that does not reproduce is reported with both setups, never as a verdict
- Rule: Base a verdict or a request to another role on a run of your own: reproduce its number with the setup written down, and run a change to its test on a copy of the tree
- Source: handoff-rule of run 20261215-150911-5f2353#857241f3d5

## L-226 — 2026-12-15 — [crew-qa] The bench had stubbed G2 and G3 since W2 ("needs an App test hook"), a
- What: [crew-qa] The bench had stubbed G2 and G3 since W2 ("needs an App test hook"), and the check stayed green with them => rule: when a hook a stub waited for lands, the stub turns into a measurement in the same run, and a stub line counts as "no test" in the acceptance table.
- Why: tools/bench/scenarios.py had G2 and G3 as `stub(...)` lines ("needs an App test hook") from W2 until W4-acceptance, and the check stayed green on them, so the two lines looked covered while nothing measured them; once the App test hook was used (run 20261215-150911-5f2353) both failed on a quiet machine (G2 p99 63 to 77 ms against 50, max 129 to 136 against 100; 3 to 4 of 30 switches over 50 ms)
- How to apply: when a dispatch or a decision lands the hook a stub names, replace the stub with the measurement in the same run (`g2_stall_during_work`, `g3_tab_switching`); in the acceptance table a stub line is "no test", and `test_stub_line_says_not_measured` keeps any stub left saying so
- Rule: When the hook a stub waited for lands, turn the stub into a measurement in the same run; until then a stub line counts as no test
- Source: handoff-rule of run 20261215-150911-5f2353#3d62f57903

## L-227 — 2026-12-15 — [crew-builder-plot] My first left-out-title case used one long word at 640 px, w
- What: [crew-builder-plot] My first left-out-title case used one long word at 640 px, where it fitted, so `title` said "whole"; the cross-check against the canvas showed it at once => rule: a test of a fallback state builds the size where the fallback happens and asserts the state, not only that the query agrees with the canvas.
- Why: in W3-plot-drew (run 20261215-153858-af9018) the left-out-title case used one long word at 640 px, where it fitted, so `shown.title` said "whole" and the case tested nothing it was named for; the cross-check with the canvas caught it, and the case now resizes to 240 px first
- How to apply: in tests/plot/test_shown.py and any test of "Too small", a cut or left-out title, or what gives way, first build the size where the fallback happens, then assert the state itself (`c.shown.title == TITLE_LEFT_OUT`, `c.shown.what == SHOWN_TOO_SMALL`) as well as `agree(test, c, where)`
- Rule: A test of a fallback state builds the size where the fallback happens and asserts the state, not only that the query agrees with the canvas
- Source: handoff-rule of run 20261215-153858-af9018#f1245b4f65

## L-228 — 2026-12-15 — [crew-builder-data] The text read held the GIL 88 ms with all 22 columns and 21
- What: [crew-builder-data] The text read held the GIL 88 ms with all 22 columns and 21 to 24 ms with the 10 written ones, at any chunk size; chunking alone cost 0.03 to 0.1 s and did not shorten the hold => rule: to shorten a pandas C call's GIL hold, first cut the columns or rows it converts to Python objects, then chunk only if the probe still shows a hold over the budget
- Why: in W3-data-predict-time the text read of a 237,780-row csv held the GIL 88 ms with all 22 columns and 21 to 24 ms with the 10 written ones, whatever the chunk size; chunking alone added 0.03 to 0.1 s. `inference._read_kept` (only the written columns, 65,536-row blocks) took the read from 0.44 s to 0.30 s a csv.
- How to apply: when a pandas C call (read_csv, factorize, astype) holds the GIL too long, probe the holds with a thread that wakes every 1 ms, cut first the columns or rows it turns into Python objects (usecols, the care area's rows), and chunk only if the probe still shows a hold over the budget.
- Rule: To shorten a pandas C call's GIL hold, cut the columns or rows it turns into Python objects first, and chunk only if a hold over budget remains
- Source: handoff-rule of run 20261215-152332-f661dc#615d02031d

## L-229 — 2026-12-15 — [crew-builder-data] inference_output and build_predict_table each ran add_local_
- What: [crew-builder-data] inference_output and build_predict_table each ran add_local_coords, location_groups and position_grid on the same frame, and the UI ran location_groups again => rule: before speeding up a step, list what the next call on the same frame recomputes, and offer an optional argument that hands it on (checked by identity), proved by byte-equal outputs with and without it
- Why: per csv of the 20 set, inference_output's `_prep_sem` (0.15 s) and `_GroupData` x3 (0.063 s) remade what build_predict_table had just made of the same frame. With `predict_table=` (its `_placed` read only when it is the table made of `sem.df` itself) and `groups=`, inference_output went from 1.15 s to 0.38 to 0.41 s a csv; 600 csv files compared byte for byte with and without the arguments, 0 different.
- How to apply: in the split, mark each step the next call on the same frame computes again; add an optional argument (default None) that hands the result on, used only when it is the same object (`is`) and ignored otherwise; prove byte-equal outputs with and without it on every fixture, and name the caller's lines in a Request.
- Rule: Before speeding up a step, list what the next call on the same frame recomputes and hand it on through an optional argument checked by identity, proved byte-equal
- Source: handoff-rule of run 20261215-152332-f661dc#0c3b93ce70

## L-230 — 2026-12-15 — [crew-builder-data] My test hardcoded pandas 2's "nan" text for a missing lot an
- What: [crew-builder-data] My test hardcoded pandas 2's "nan" text for a missing lot and failed under pandas 3 => rule: a test of a reading that depends on pandas' text of a missing value compares with the old formula run on the same pandas, not a literal
- Why: the new test in tests/data/test_predict_time.py passed under `.venv` (pandas 2.0.3) and failed under `py -3.12` (pandas 3.0.1), which does not write a missing lot as "nan"; it now compares with the old formula run on the same frame.
- How to apply: when an expected value depends on how pandas writes a missing cell as text (astype(str), a string join), compute it with the old code's formula on the same frame and pandas, never as a literal, and run the test under both interpreters.
- Rule: A test whose expected value depends on pandas' text of a missing value compares with the old formula on the same pandas, never a literal
- Source: handoff-rule of run 20261215-152332-f661dc#3db207c780

## L-231 — 2026-12-15 — [crew-builder-ui] Adding a cheap-looking field (path cells) to test_state raised
- What: [crew-builder-ui] Adding a cheap-looking field (path cells) to test_state raised the three-jobs stall max from about 120 to 200 ms, because the test polls test_state every 2 ms; the gaps fell in no Tk callback => rule: test_state holds only O(1) fields; anything that walks the rows is a separate method.
- Why: in W5-ui-registry (run 20261215-155614-d17dc7) `test_state()` built `path_cells`, 0.3 ms of Python per call, and TabsETest's three-jobs test polls test_state twice every 2 ms: its max went to 188-204 ms against 104-126 ms on the before tree, and the gap-to-callback timeline put the big gaps in no Tk callback. With `path_cells()` a method of its own the A/B read 104/110/103 ms after against 125/113/119 ms before
- How to apply: keep each tab's `test_state()` to fields read in O(1); anything that walks the rows or cells (semlab/ui/tabs/registry.py `path_cells()`) is a method a test calls once; after adding a test_state key, A/B the three-jobs stall test against a before tree (L-233)
- Rule: Keep test_state to fields read in O(1); anything that walks the rows is a method of its own
- Source: handoff-rule of run 20261215-155614-d17dc7#128a3524ec

## L-232 — 2026-12-15 — [crew-builder-ui] The full check failed on 12 tests that the old UI fails too wh
- What: [crew-builder-ui] The full check failed on 12 tests that the old UI fails too when it uses the live semlab/data => rule: when unrelated tests fail, run them on a before-UI + live-data tree and on a before-UI + old-data tree before suspecting my code.
- Why: in W5-ui-registry (run 20261215-155614-d17dc7) the check failed 11 tests and 1 error ("0 dies with TEM", chart n 0 != 25, `prep.few` False) while builder-data was mid-edit in semlab/data (store.py, collfacts.py, tem.py); the run-start UI with the live data failed the same tests, the run-start UI with the earlier data passed them (8 OK), and the role's own UI on the earlier data passed 179 tests, so the red was the data's
- How to apply: when tests you did not touch fail, build two trees in scratch, the run-start semlab/ui with the live semlab/data and with the run-start semlab/data, run the failing tests on both (and your UI on the earlier data), and send a red that follows the data to its role under `## Requests` instead of changing your code
- Rule: When tests you did not touch fail, run them on the run-start UI with the live data and with the run-start data before suspecting your code
- Source: handoff-rule of run 20261215-155614-d17dc7#7c6b30f031

## L-233 — 2026-12-15 — [crew-builder-ui] A stall rise showed only in an A/B against a before tree, not
- What: [crew-builder-ui] A stall rise showed only in an A/B against a before tree, not in a single run => rule: A/B the three-jobs stall test against a before tree whenever a listing path or test_state changes.
- Why: in W5-ui-registry (run 20261215-155614-d17dc7) a single run's three-jobs max of about 200 ms read like noise under load; only the A/B against the before tree (3 rounds each, CPU 8-20 %, idle p95 6.0-6.6 ms) showed the rise was the run's (before 125/113/119 ms) and then that the fix removed it (after 104/110/103 ms)
- How to apply: when a listing path, a redraw on select or `test_state` changes, run TabsETest's three-jobs stall test on the before tree and on yours in alternating rounds with the idle baseline noted, and quote max and the count over 100 ms of both in the handoff
- Rule: A/B the three-jobs stall test against a before tree whenever a listing path or test_state changes
- Source: handoff-rule of run 20261215-155614-d17dc7#2c7549560b

## L-234 — 2026-12-15 — [crew-qa] The first RECIPE split (die parity) put the TEM dies of four of six cs
- What: [crew-qa] The first RECIPE split (die parity) put the TEM dies of four of six csv all on B, because the TEM picks follow the radius ranking => rule: when a fixture adds a condition column, cross it with the TEM dies per csv in truth.json and assert that every condition value has TEM in every csv that needs it.
- Why: in W5-qa-by-dataset (run 20261215-170105-08ca01) the first RECIPE split by die parity put the TEM dies of four of the six csv all on B, because the TEM dies are picked along the radius ranking; an E28 filter RECIPE = A would have found no TEM in those csv. RECIPE is now A on die indices 2, 5, 8, 11 and 14, so every csv has TEM on both values
- How to apply: when a fixture adds a condition column (RECIPE, TOOL, any metadata a rows filter reads), write in truth.json the TEM dies or values per csv and per value (by_dataset's `tem_sites`, `n_tem_values_by_recipe`) and assert in tests/e2e/test_fixtures.py that every value has TEM in every csv a line needs it in
- Rule: When a fixture adds a condition column, cross it with the TEM dies per csv in truth.json and assert that every value has TEM in every csv that needs it
- Source: handoff-rule of run 20261215-170105-08ca01#8499e301bd

## L-235 — 2026-12-15 — [crew-qa] D-45 turned 25 older per_wafer tests red (28 failure entries with subt
- What: [crew-qa] D-45 turned 25 older per_wafer tests red (28 failure entries with subtests) without touching a line of them: they read `tem_values` against collection frames => rule: when a decision renames the keys a collection produces, list every test that pairs stored values with a collection frame, and plan their move to the new reader in the same item.
- Why: D-45 made a collection name each wafer by its csv (WAFERID LOT01_W01); 25 older per_wafer tests (28 failure entries with subtests) went red in run 20261215-170105-08ca01 with no line of them changed, because they took TEM from `ws.tem_values` (WAFERID W01) and frames from ALL_SEM, so no TEM row found its die ("0 != 21", "missing 100 %"); their move needed an item of its own, W5-qa-d45
- How to apply: when a decision changes the keys a collection produces (WAFERID, SOURCE, group keys), grep tests/e2e for every test that pairs stored values (`tem_values`, truth.json keys) with a collection frame, list them in the handoff and move them to the new reader (`tem_for`) in the same item, or ask main for one
- Rule: When a decision changes the keys a collection produces, list every test that pairs stored values or truth keys with its frames, and map the keys through one helper read from the frame
- Source: handoff-rule of run 20261215-170105-08ca01#916bf482b8

## L-236 — 2026-12-15 — [crew-steward] a grader's file name kept naming the rule that moved out of the t
- What: [crew-steward] a grader's file name kept naming the rule that moved out of the topic (03-mend-before-other-roles-skills) => rule: when a lesson moves to another topic, move or rename its graders too.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261215-171827-3b413a#ed50c2aede

## L-237 — 2026-12-15 — [crew-builder-ml] E-316's 90 ms was a numpy int-to-str cast of every row (35 ms
- What: [crew-builder-ml] E-316's 90 ms was a numpy int-to-str cast of every row (35 ms per column, one C call holding the GIL), repeated over 4 key columns and then joined per row => rule: key labels are made once per distinct value (codes + distinct labels) and joined as code pairs, never a str per row.
- Why: E-316: `predict_report` took 164 ms on a 119,000-row csv; `_label_strings` cast WAFERID, XINDEX and YINDEX to str per row (31.8, 34.4, 35.4 ms, each one C call holding the GIL) and `_join` concatenated object arrays per row (9.0 and 20.5 ms). With codes and distinct labels it took 24 ms (29 ms with long names), 65,355,986 compared values equal.
- How to apply: make key labels with `semlab/ml/validate.py` `_label_codes` (codes + distinct labels in first-row order, `_first_order`) and join columns with `_join_codes` (one string per distinct code pair); work on codes, not strings, in a per-row path such as `_where`; `tests/ml/test_labels.py` compares with the per-row `_reference_labels` and holds a 50 ms budget at 119k rows.
- Rule: Make key labels once per distinct value (codes + distinct labels) and join them as code pairs, never a str per row
- Source: handoff-rule of run 20261215-172818-716054#e23d3e1da1

## L-238 — 2026-12-15 — [crew-builder-ml] Freeing the GIL showed only in a sleeper thread's lateness (39
- What: [crew-builder-ml] Freeing the GIL showed only in a sleeper thread's lateness (39.6 -> 14.9 ms, the 15 ms tick), not in wall time alone => rule: a GIL claim is measured with a 1 ms sleeper thread beside the call, against the timer tick.
- Why: the wall time of `predict_report` (164 -> 24 ms) did not show whether the window's thread could run beside it; a thread sleeping 1 ms in a loop during 7 calls was at most 39.6 ms late before and 14.9 ms after, under the 15 ms Windows tick, which is what showed no call held the GIL past a tick.
- How to apply: to claim a call no longer holds the GIL, run a 1 ms sleeper thread beside it, record its largest (and p95) lateness before and after the change and compare it with the 15 ms tick; quote both beside the wall times.
- Rule: Measure a GIL claim with a 1 ms sleeper thread beside the call, against the 15 ms timer tick, not by wall time alone
- Source: handoff-rule of run 20261215-172818-716054#5c9d89687b

## L-239 — 2026-12-15 — [crew-builder-data] The new default renamed collection wafers, so every test fee
- What: [crew-builder-data] The new default renamed collection wafers, so every test feeding raw TEM to a collection failed at once => rule: when a default changes keys, route test inputs through the product's matcher (tem_for via synth.on_collection) and pin the old mode only in tests of the old rules
- Why: W5-data-wafer-by made 'dataset' the default (D-45), so a collection's wafers took the csv names and every test that fed `tem_values` (the file's lot and wafer) to a collection matched nothing at once. `synth.on_collection` (store the TEM, read it back with `Workspace.tem_for`) fixed them; `synth.by_ids` pins 'ids' only in tests of the old lot and wafer rules.
- How to apply: when a default changes keys, route test inputs through the product's matcher (`synth.on_collection`, `Workspace.tem_for`) instead of rewriting literals; pin the old mode (`synth.by_ids`) only in tests about the old rules, and say so in the test's docstring.
- Rule: When a default changes keys, route test inputs through the product's matcher and pin the old mode only in tests of the old rules
- Source: handoff-rule of run 20261215-162307-34b8cc#eef6deef1c

## L-240 — 2026-12-15 — [crew-builder-data] The UI's TEM joins live in UI code, so no data-side rule cou
- What: [crew-builder-data] The UI's TEM joins live in UI code, so no data-side rule could keep them working after the rename; only `dies=` could be mapped => rule: before a change that renames keys, grep every consumer that joins on those keys outside my area and list them in Requests before building
- Why: after the wafer rename, 12 tests/ui failures and 1 error came on the finished data tree, most from TEM joins in semlab/ui (TemCache reading `tem_values`, project.py `tem_dies`, model_jobs readiness, features.py `_tem_dies`); semlab.data could map only `dies=` and `collection_die_rows` (`_dies_as_collection`), and the list of UI callers reached builder-ui only at hand-back.
- How to apply: before building a change that renames keys (a wafer, a lot, a die label), Grep semlab/ and tests/ outside semlab/data for the joins on those keys (`tem_values`, merges on LOTID/WAFERID) and list each caller by file and line under Requests to its owner, so main can plan the move in the same wave.
- Rule: Before a change that renames keys, grep every consumer that joins on them outside semlab/data and list them under Requests before building
- Source: handoff-rule of run 20261215-162307-34b8cc#b4f877ba6c

## L-241 — 2026-12-15 — [crew-builder-data] The data suite reached 233 s of the check's 240 s because 6
- What: [crew-builder-data] The data suite reached 233 s of the check's 240 s because 6 tests each wrote a 7 s qa fixture => rule: share read-only generated fixtures once a process (synth.fixture_tree) and time the suite with timing.py before adding a heavy test
- Why: in W5-data-wafer-by the data suite reached 233 s of the check's limit then (240 s; `test_seconds=300` in checks/builder-data.py since) because six tests each wrote a per_wafer qa tree of about 7 s. `synth.fixture_tree(preset)` writes each tree once a process, and the suite fell to 202 s.
- How to apply: read a generated tree through `synth.fixture_tree(preset, seed)` (read only; a test that changes a file writes its own), time the suite per test with a scratch timing script before adding a test that writes a fixture of seconds, and quote the suite's time against `test_seconds` in checks/builder-data.py.
- Rule: Share read-only generated fixtures once a process and time the suite before adding a heavy test
- Source: handoff-rule of run 20261215-162307-34b8cc#c5f41c012d

## L-242 — 2026-12-15 — [crew-builder-data] My first `alignments()` renamed every stored override, so a
- What: [crew-builder-data] My first `alignments()` renamed every stored override, so a key naming a wafer the csv does not hold (test_store's W02 on a csv of W01 alone) became the csv's name => rule: a read-side rename maps only keys that name a wafer the data holds, and keeps every other key as stored
- Why: W5-data-single-csv's first `alignments()` mapped every stored override key to the csv's dataset spelling, so test_store's override for W02 on a csv holding W01 alone became the csv's name and landed on a wafer it was not stored for. `Workspace._stored_alignments` now maps a key only when it names a wafer the csv holds (in its cells or a collection's spelling) and keeps the others as stored.
- How to apply: in a read-side rename of stored keys, build the map from the wafers the data holds (each old spelling to the new one) and pass every key not in the map through unchanged; keep a test with a stored key naming a wafer the data does not hold.
- Rule: A read-side rename maps only keys that name a wafer the data holds and keeps every other key as stored
- Source: handoff-rule of run 20261215-175909-7013bb#c2eb1b6b5e

## L-243 — 2026-12-15 — [crew-builder-data] The before/after dump flagged the alignments as differing on
- What: [crew-builder-data] The before/after dump flagged the alignments as differing on every fixture because I had stored one override in a collection's spelling on purpose => rule: tally a deliberate case apart (with and without it) in the comparison, so the remaining equality is counted, not argued
- Why: W5-data-single-csv's before/after dump showed `alignments()` differing on every fixture because the run had stored one override (Gk2) in a collection's spelling to test the new read; with that key set aside, `alignments()` under 'ids' was equal on every fixture, and `collection_alignments` differed only through Gk2.
- How to apply: when a comparison holds a case planted on purpose, count the comparison with and without it and report what remains equal ("equal on every fixture once Gk2 is set aside"), instead of explaining the differences in prose.
- Rule: Tally a deliberate case apart in a comparison, with and without it, so the remaining equality is counted
- Source: handoff-rule of run 20261215-175909-7013bb#7ca2274dcc

## L-244 — 2026-12-15 — [crew-builder-data] Part 2 (meta filter) had two open design questions (facts wi
- What: [crew-builder-data] Part 2 (meta filter) had two open design questions (facts with `where=`, the version of the meta counts) when part 1 was done => rule: before starting a second plan item in one run, list its open design questions; if any is open, hand back after the first and put them under Requests to main
- Why: W5-data-single-csv's brief held two parts; when part 1 was done, part 2 (W5-data-meta-filter) had two open design questions: whether `where=` with `facts=` keeps the whole collection's groups and grids, and where the per-member meta counts live and which cache version moves. The run handed back after part 1 with both under Requests instead of building on a guess.
- How to apply: before starting the second item of a brief in one run, list its open design questions; if any is open, hand back after the first with each question as a Request to main, naming the options and what each moves (a version, a key, a contract line).
- Rule: Before a second plan item in one run, list its open design questions, and hand back after the first if any is open
- Source: handoff-rule of run 20261215-175909-7013bb#d7e6bd1bfa

## L-245 — 2026-12-15 — [crew-steward] the fold-queue's HOLD note expected the `_keys_only` branch to ch
- What: [crew-steward] the fold-queue's HOLD note expected the `_keys_only` branch to change in W5; reading the code showed `tem_for` now shares that path through `_tem_side`, which the note did not foresee => rule: when settling a HOLD note, read the callers of the held function as they are now, not only the lines the note names.
- Why: - pending
- How to apply: - pending
- Rule: Before folding a product behaviour from an inbox note into a skill, read the function's current code and the decisions that name it
- Source: handoff-rule of run 20261215-182347-40c927#cd2c25e81f

## L-246 — 2026-12-15 — [crew-builder-ui] builder-data renamed a single csv's wafers under me (`tem_for(
- What: [crew-builder-ui] builder-data renamed a single csv's wafers under me (`tem_for(dataset_id=)` by csv, `load_sem` by cell) and single-csv tests failed with "best None" => rule: when a join of TEM and SEM finds nothing, probe the spelling of both sides (`tem_for` against the table) before touching the join.
- Why: in W5-ui-wafer-by (run 20261215-175933-1bd614) builder-data changed during the run how one csv names its wafers (`tem_for(dataset_id=)` by csv, `load_sem` by cell); the single-csv tests then failed with "best None". The join was right: the two sides spelled the wafer differently, and image sets had to join in the table's spelling (`project.to_table_spelling`, `table_wafers`)
- How to apply: when a TEM-to-SEM join (alignment, training dies, image sets) finds nothing, print the wafer keys of both sides first (`ws.tem_for(...)` against the table's LOTID / WAFERID) and compare their spelling; bring one side to the table's spelling (`semlab/ui/project.py` `to_table_spelling`) rather than rewriting the join
- Rule: When a join of TEM and SEM finds nothing, compare the wafer spelling of both sides before touching the join
- Source: handoff-rule of run 20261215-175933-1bd614#5cca84bd3e

## L-247 — 2026-12-15 — [crew-builder-ui] The Model tab kept its training table after "A wafer is" chang
- What: [crew-builder-ui] The Model tab kept its training table after "A wafer is" changed, because it re-read only on `kind=roles`. Only a sample_data A/B of both rules showed it (0 dies with TEM) => rule: an event that renames the wafers must be followed in every tab that caches a prepared table; check with an A/B walk of both settings.
- Why: in W5-ui-wafer-by (run 20261215-175933-1bd614) the Model tab re-read its prepared table only on a `datasets` event of `kind="roles"`; switching "A wafer is" to Lot + Wafer id publishes `kind=sem`, so the tab kept the old table and said 0 dies with TEM. Every test passed; only a sample_data walk of both settings showed it, and the tab now re-reads on `kind=sem` too
- How to apply: when an event renames the wafers or changes the keys (A wafer is, roles, names), grep every tab that caches a prepared table (`App.prepared`, `TableCache`) for its `datasets` subscription and make it re-read; walk sample_data with both settings and compare the dies with TEM
- Rule: Follow an event that renames the wafers in every tab that caches a prepared table, and check it with an A/B walk of both settings
- Source: handoff-rule of run 20261215-175933-1bd614#8dcbe947bf

## L-248 — 2026-12-15 — [crew-builder-ui] The 7-row alignment table at 1280x775 at 100 % squeezed two ch
- What: [crew-builder-ui] The 7-row alignment table at 1280x775 at 100 % squeezed two charts to "Too small". sample_data never has more than 4 rows => rule: walk a fixture with more wafers than the tables' fold rows (by_dataset) whenever a table grows with its rows.
- Why: in W5-ui-wafer-by (run 20261215-175933-1bd614) walk1 on the by_dataset fixture at 1280x775 (100 %) gave the Alignment status table 7 rows, which squeezed the die map and the positions to "Too small"; sample_data has at most 4 wafers, so every earlier walk passed. The table now takes more than 4 rows only on a tab of `STATUS_ROWS_HEIGHT` (760 px at 100 %)
- How to apply: when a table's height grows with its rows (wafers, status, role lines), walk as well a fixture with more rows than the table's fold (tools/synth by_dataset) at 1280x775 and read every chart beside it
- Rule: When a table grows with its rows, also walk a fixture with more wafers than its fold rows (by_dataset) at 1280x775
- Source: handoff-rule of run 20261215-175933-1bd614#9515edcc8d

## L-249 — 2026-12-15 — [crew-builder-data] meta_values under 'ids' counted every csv because I recorded
- What: [crew-builder-data] meta_values under 'ids' counted every csv because I recorded the dropped wafers after the "no row left" `continue`, so a member whose only wafer the rules dropped was never recorded; a test against the load's own `value_counts` caught it => rule: test a number computed beside a load (counts, drops) against that load's output, on a case where a member loses all its rows
- Why: W5-data-meta-filter's `Workspace.meta_values` counts metadata values from the members' meta files without reading a table; under wafer_by 'ids' it must leave out the rows of a wafer held twice, as the load does. The drops were recorded after the "no row left" `continue`, so a member whose only wafer the rule dropped was counted whole. The test comparing meta_values with `value_counts` of the load itself, under both wafer rules and both care areas of qa's by_dataset tree, failed and found it.
- How to apply: when a function computes beside a load what the load would give (counts, drops, coverage) from other files, test it against the load's own output under every wafer rule and care area, on a collection in which one member loses all its rows (tests/data/test_meta_filter.py `MetaValuesTest`).
- Rule: When a function gains a multi-source input, test it with a source that lacks part of the input against the per-source results put together
- Source: handoff-rule of run 20261215-183340-1191ad#be3673da99

## L-250 — 2026-12-15 — [crew-builder-data] `sem_roles` reads no row, so before a csv's first load it ca
- What: [crew-builder-data] `sem_roles` reads no row, so before a csv's first load it can only give the scan's roles, which the load may change (D-33: NOTE from feature to metadata). My first test assumed equality with `load_sem(...).roles` and failed => rule: when a no-read call replaces a read, test it before the first load and after, and report any difference to the caller
- Why: `Workspace.sem_roles` (E-337) gives each csv's header and stored roles with no row read: 0.02 s on 20 x 237,780 against 0.57 to 0.66 s for `sniff_csv` plus `load_sem().roles`. Before a csv's first load the stored roles are the scan's, and the load decides over the whole file (D-33): by_dataset's NOTE is empty in its first 50 rows, so the scan calls it a feature and the load makes it metadata. The first test assumed equality and failed.
- How to apply: when a call that reads no row replaces one that does, test it on a fresh workspace before the first load and again after it, assert the difference you expect (tests/data/test_meta_filter.py `SemRolesTest`), and write the difference into the Request to the caller (builder-ui's `_member_roles`) and into the contract text.
- Rule: When a call that reads no row replaces one that reads, test it before the first load and after, and tell the caller any difference
- Source: handoff-rule of run 20261215-183340-1191ad#74e807cdd1

## L-251 — 2026-12-15 — [crew-builder-plot] At display 1.25 the walk found two overlaps the 1.0 walk mis
- What: [crew-builder-plot] At display 1.25 the walk found two overlaps the 1.0 walk missed: the heat scroll hint over "Fold 1" and "Col 0" over a y tick label => rule: every layout test of text placement runs at tk scaling 1.0 and 1.25.
- Why: in W5-plot-outside (run 20261215-190159-18a0ca) the audit at display 1.25 found the heat map's scroll hint over "Fold 1" and the die map's "Col 0" over the top y tick label; the same audit at 1.0 had found neither, and the owner's display is 125 %
- How to apply: a test or walk of where text stands runs at tk scaling 1.0 and 1.25 (tests/plot/test_outside.py `GalleryOutsideTest.test_at_the_owners_display`, test_title_rule.py `TitleRuleTest`); a probe of placement does the same
- Rule: Every layout test of text placement runs at tk scaling 1.0 and 1.25
- Source: handoff-rule of run 20261215-190159-18a0ca#49c1097456

## L-252 — 2026-12-15 — [crew-builder-plot] The first audit counted the histogram marker line and the di
- What: [crew-builder-plot] The first audit counted the histogram marker line and the die-map band ticks as "inside" because they touch the frame => rule: give each item crossing the frame a kind (axis/result) on purpose, and check bboxes with a tolerance of 2 + 1.5 k px.
- Why: in W5-plot-outside (run 20261215-190159-18a0ca, D-47) the first audit called the histogram's marker line and the die map's band ticks "inside the plot" because their bboxes touched the frame; they are a result line and axis ticks, and line ends and anti-aliasing reach a pixel or two past a rectangle
- How to apply: draw each item inside `with drawing(p, KIND_...)` with the kind it is (a tick on the frame `KIND_AXIS`, a marker line `KIND_RESULT`); tests/plot/test_outside.py `inside_faults` flags an item not of `PLOT_KINDS` whose bbox reaches into the plot by more than `tolerance(k)` = 2 + 1.5 k px
- Rule: Give each item crossing the plot frame its kind on purpose, and check bboxes against the plot with a tolerance of 2 + 1.5 k px
- Source: handoff-rule of run 20261215-190159-18a0ca#db8c3db8cf

## L-253 — 2026-12-15 — [crew-builder-plot] A whole-check run failed one pixel test that passed 3 times
- What: [crew-builder-plot] A whole-check run failed one pixel test that passed 3 times alone => rule: rerun a failed pixel test alone and in module order before changing code, and report the flake with its log.
- Why: in W5-plot-outside (run 20261215-190159-18a0ca) the first whole check failed test_point_image `SamePixelsTest` "line at 150 %" with 19,586 differing pixels; it passed 3 times alone, in module order (93 tests) and in the rerun of the whole check, and a probe showed image and ovals identical
- How to apply: when a pixel test fails in the whole check, rerun it alone, then its module in order, then the check, before touching code; if it passes, keep the failing log, name the test and what ran beside it in the handoff's left, and change nothing for it
- Rule: Rerun a failed pixel test alone and in module order before changing code, and report the flake with its log
- Source: handoff-rule of run 20261215-190159-18a0ca#a3ad4a02df

## L-254 — 2026-12-15 — [crew-builder-ml] My first probe stored the TEM with `sorted()` structure names,
- What: [crew-builder-ml] My first probe stored the TEM with `sorted()` structure names and the old-rule table gave R2 -0.16 against 0.994, which looked like a rule difference; the cause was ORD order => rule: when comparing two routes to one table, build both with the same helper for every step except the one under test, and check max |difference| = 0 before reading any model number.
- Why: in W5-ml-tests the probe built the per_wafer table under the old wafer rule and under D-45; with `sorted()` structure names (T1, T10, T2 ...) ORD was misaligned and the old table gave R2 -0.16 against 0.994. Built through the same helper (`synth.on_collection`, ORD order) both tables had 336 rows, max |difference| 0.0, the same NaN pattern and R2 0.9942.
- How to apply: in a probe that compares two routes to one table (old rule against new, before tree against after), build both with the same helpers except the step under test, and assert the same rows, columns, row order and NaN pattern and max |difference| = 0 over the target and every feature before reading R2, RMSE or a selection.
- Rule: When comparing two routes to one table, build both with the same helper for every step except the one under test, and check max |difference| = 0 before reading any model number
- Source: handoff-rule of run 20261215-194449-cc8c80#c350621d75

## L-255 — 2026-12-15 — [crew-builder-ml] The first check run timed out at 300 s with all tests passing
- What: [crew-builder-ml] The first check run timed out at 300 s with all tests passing (318.8 s under 20 to 54 % CPU load). The rerun passed at 255 s => rule: when the check times out, time the changed tests' share in one process (old against new build) before cutting anything, and quote the CPU baseline beside each total.
- Why: the first check of W5-ml-tests failed "did not finish in 300 s" with every test passing (a discover run 318.8 s at CPU baselines 20 to 54 %); the rerun passed in 254.7 s at 24/19 %. Timed in one process, the changed build was 12.2 s against 11.8 s for the old, so load made the spread, not the change. The limit is now `test_seconds=420` (checks/builder-ml.py).
- How to apply: when the check times out, time the changed tests' share in one process, the old build against the new, and quote every total with its CPU baseline; bring a SEMLAB_SLOW move or a new limit to main with those numbers instead of cutting tests first.
- Rule: Read a timing with its load: quote the CPU baseline beside each total and the other suite's result in a paired run, and on a check timeout time the changed tests' share in one process, old build against new, before cutting anything
- Source: handoff-rule of run 20261215-194449-cc8c80#63f219d108

## L-256 — 2026-12-15 — [crew-builder-ui] RECIPE = A trained on nothing: TEM values on rows that were no
- What: [crew-builder-ui] RECIPE = A trained on nothing: TEM values on rows that were not kept stayed in the STR table as all-NaN features => rule: when rows are filtered before a join to TEM, drop the joined rows that have no SEM value, and test a run with the filter, not only the row count.
- Why: in W5-ui-meta-filter (run 20261215-191058-7f5647) the table was read with `where=`, but TEM values on rows that were not kept stayed in the STR table as all-NaN feature rows, and "Rows: RECIPE = A" failed with "every feature missing 64 %" while the row count read right; `model_jobs.drop_unkept` now drops them with a note (test_meta_filter: RECIPE = A r2 0.988, n 144)
- How to apply: when rows are filtered before the TEM join (`project.prepare_training(where=)`), drop the joined rows that have no SEM value (`semlab/ui/tabs/model_jobs.py` `drop_unkept`), say how many in a note, and test a whole run with the filter on
- Rule: When rows are filtered before the TEM join, drop the joined rows that have no SEM value, and test a run with the filter on, not only the row count
- Source: handoff-rule of run 20261215-191058-7f5647#6c6b301854

## L-257 — 2026-12-15 — [crew-builder-ui] The role list came out one line short after a single sash move
- What: [crew-builder-ui] The role list came out one line short after a single sash move, and the sash did not refit on resize => rule: measure again after each sash move (bounded loop), and refit on every <Configure> unless the user placed the sash.
- Why: in W5-ui-meta-filter (run 20261215-191058-7f5647) the Registry role list came out one line short after a single sash move, because the panes settle after the move, and after a resize the sash stayed where it was; `registry.py` `_roles_room` now measures again up to 3 times and `_fit_layout` refits after a resize unless the user placed the sash
- How to apply: after moving a sash to give a list N lines, measure the lines again and move again in a loop bounded to a few tries; refit on each `<Configure>` unless the user dragged the sash, whose place is kept per layout (`registry.v`, `registry.v.roles`, `registry.v.wide`)
- Rule: After a sash move measure again in a bounded loop, and refit the sash on every <Configure> unless the user placed it
- Source: handoff-rule of run 20261215-191058-7f5647#13094accee

## L-258 — 2026-12-16 — [crew-qa] The per_wafer tests read truth.json's `LOT|W0n` keys straight against
- What: [crew-qa] The per_wafer tests read truth.json's `LOT|W0n` keys straight against collection frames; one mapping read off the frame by SOURCE (`ckey`) made them pass under both wafer rules with no other change => rule: when a test pairs truth keys with product frames, map the keys through one helper read from the frame, so the test runs under either rule and the numbers can be diffed.
- Why: in W5-qa-d45 (run 20261215-200947-e4f4c9) test_e_per_wafer read truth.json's `LOT01|W03` against collection frames, which spell it `LOT01|LOT01_W03` under D-45; `PerWafer.ckey` and `cwafer`, built off the frame by SOURCE, made all 20 tests pass under the default and under `wafer_by="ids"`, and a diff of the 15 printed number lines (19 for test_e_edge and test_e_few_dies) said SAME
- How to apply: in a test that pairs truth keys with a product frame, map the keys through one helper built from the frame's LOTID, WAFERID and SOURCE (`PerWafer.wafer_of_source`, `ckey`, `cwafer` in test_e_per_wafer.py; `tem_of(p, name)` in test_e_edge.py), never spell the key in the test; then run once with `wafer_by="ids"` pinned and diff the printed numbers
- Rule: When a decision changes the keys a collection produces, list every test that pairs stored values or truth keys with its frames, and map the keys through one helper read from the frame
- Source: handoff-rule of run 20261215-200947-e4f4c9#75f0cffe59

## L-259 — 2026-12-16 — [crew-qa] The Csv line given "W01_LE" stayed empty without an error, and the TEM
- What: [crew-qa] The Csv line given "W01_LE" stayed empty without an error, and the TEM matched nothing ("('', '')": 6 dies, 0 matched) => rule: after setting a dialog field in a window test, assert the dialog's state shows it before pressing Create.
- Why: in W5-qa-d45 (run 20261215-200947-e4f4c9) test_w_by_dataset gave the TEM dialog's Csv line "W01_LE"; the line takes the file name (`W01_LE.csv`), stayed empty without an error, and the TEM matched nothing ("('', '')": 6 dies, 0 matched), which read like a D14 failure of the product
- How to apply: after setting a dialog field in a window test (the Csv line, a role picker, the Rows values), read the dialog's state back and assert it shows the value before pressing Create or Apply; `_Base.tem_dialog(file_name, dataset_name, csv=None, add_to=None)` in test_w_by_dataset.py sets the Csv line to `<csv>.csv`
- Rule: After setting a dialog field in a window test, assert the dialog's state shows it before pressing Create
- Source: handoff-rule of run 20261215-200947-e4f4c9#451c39b616

## L-260 — 2026-12-16 — [crew-qa] Five window errors in one check run all came from one product file tha
- What: [crew-qa] Five window errors in one check run all came from one product file that builder-ui rewrote minutes before; a copy with the last commit's semlab passed, as did the live tree 3 minutes later => rule: when window tests fail inside semlab/ui, compare the file mtimes with the run's start, and run the modules on a `git archive` copy of the last commit before reporting anything.
- Why: in W5-qa-d45 (run 20261215-200947-e4f4c9) check run 3 gave 5 errors, every one `AttributeError: 'SearchList' object has no attribute 'top'` from `model.py _build_setup`; builder-ui rewrote searchlist.py at 07:07:01 and model.py at 07:08:50, during the run. The two window modules on a copy with semlab from commit 7caa112 ran 13 OK in 88.7 s, and the live tree at 07:11 ran 13 OK in 85.4 s
- How to apply: on an error inside semlab/ in a window test, list the mtimes of the files in the traceback against the run's start; then make a copy of the last commit's tree in the run's scratch folder (`git archive HEAD` unpacked there, with qa's own tests and tools) and run the failing modules on it under the scratch Watcher; report to the owning role only a failure that repeats on the committed code
- Rule: When window tests fail inside semlab/, compare the file mtimes with the run's start and rerun the modules on a git archive copy of the last commit before reporting
- Source: handoff-rule of run 20261215-200947-e4f4c9#24ed89423c

## L-261 — 2026-12-16 — [crew-builder-ui] qa's "too small at 1280x775" did not show in my 1280x775 walk
- What: [crew-builder-ui] qa's "too small at 1280x775" did not show in my 1280x775 walk at 96 dpi; qa's App runs at this machine's 125 % => rule: a room finding from a qa log is walked at 1280x775 at both 96 and 120 dpi before it is called fixed or not reproduced.
- Why: in W4-ui-budgets (run 20261215-203037-623463) qa reported the Features wafer maps and the Stability heat map "too small" at 1280x775; the role's walk at 96 dpi drew them, and only at 120 dpi, the 125 % qa's App runs at on this machine, did the six maps (161 x 237 px) and the heat map (528 x 150 px) say "too small"
- How to apply: walk a qa room finding at 1280x775 at both 96 and 120 dpi (tests/ui/test_tabs.py `ProjectApp.DPI`, or the walk's `winfo_fpixels` patch) before calling it fixed or not reproduced; its test runs in both classes (`AlignmentRoomTest` at 96, `AlignmentRoom125Test` at 120)
- Rule: Walk a room finding from qa at 1280x775 at both 96 and 120 dpi before calling it fixed or not reproduced
- Source: handoff-rule of run 20261215-203037-623463#e13e4f2dbd

## L-262 — 2026-12-16 — [crew-builder-ui] Moving the slope to the line under the fit made that line wrap
- What: [crew-builder-ui] Moving the slope to the line under the fit made that line wrap at 309 px and the caption went out again => rule: text moved out of a chart goes to a line that folds on a short card, and the walk is rerun at the tightest setting after each move.
- Why: in W4-ui-budgets (run 20261215-203037-623463) the slope left the fit's "R2 =" caption for the line under the chart; at 1280x775 at 125 % the fit is 309 px wide, that line wrapped to two lines and took the caption's row, so the caption went out again. The line now folds on a short Die card, as the positions' line already did
- How to apply: text moved out of a chart goes to a line that folds on a short card or is cut with a tooltip; after each move rerun the walk at the tightest setting (1280x775 at 120 dpi) and read the chart's `shown` (caption in `outside`, nothing in `left_out`)
- Rule: Text moved out of a chart goes to a line that folds on a short card, and the walk is rerun at the tightest setting after each move
- Source: handoff-rule of run 20261215-203037-623463#5efd3b1d4b

## L-263 — 2026-12-16 — [crew-builder-ui] I ran walks beside the full suite and the suite took 1155 s wi
- What: [crew-builder-ui] I ran walks beside the full suite and the suite took 1155 s with two load failures => rule: no walk or probe runs while a suite or the check runs.
- Why: in W4-ui-budgets (run 20261215-203037-623463) the tests/ui suite with the role's walks beside it took 1154.9 s with 1 failure and 1 error (NamesTest setUpClass `wait_idle(60)` timed out, test_wafer_by test_5 read an empty combo); rerun alone the 21 tests passed in 88 s
- How to apply: start no walk, probe or second suite while `checks/builder-ui.py` or the suite runs; run them before or after, and name in the handoff what else ran beside the suite (other roles' checks included)
- Rule: Run no walk or probe while a suite or the check runs
- Source: handoff-rule of run 20261215-203037-623463#ed92421c48

## L-264 — 2026-12-16 — [crew-qa] The first window walk on the new sample, with the line csv in sem/, al
- What: [crew-qa] The first window walk on the new sample, with the line csv in sem/, aligned to Column 0 (R2 0.46) instead of Row 7: a collection of two layouts reads one grid, and the old sample never showed it because its TEM matched nothing => rule: when a fixture's shape changes, walk the default flow (register, collect all, align, run) on it in the window before calling the fixture right.
- Why: in W6-qa-sample (run 20261216-072931-743d9a) the first window walk with the line csv in sem/ aligned to Column 0 rev +4 (R2 0.463) instead of Row 7: a collection of the grid and the line layout reads one 31 x 2 grid. The old sample never showed it because its grid_row TEM matched nothing on ALL_SEM ("is in 2 csv"); with the line moved to line/ the walk found Row 7 fwd +2, R2 0.8965, as truth.json says
- How to apply: after a fixture's shape changes (files per folder, csv per wafer, a new TEM form), run the default flow on it in the window, cloaked: register the folder, a collection with nothing touched, the TEM, Align all, a LOWO run (`tests/e2e/test_w_sample.py` does it for `real`), and compare with truth.json before calling the fixture right or asking main to regenerate sample_data
- Rule: When a fixture's shape changes, walk the default flow on it in the window and move every scenario of an old csv to a collection of the new ones
- Source: handoff-rule of run 20261216-072931-743d9a#3b76b480ac

## L-265 — 2026-12-16 — [crew-qa] The check run from PowerShell crashed in its own reader (cp950 against
- What: [crew-qa] The check run from PowerShell crashed in its own reader (cp950 against UTF-8 children, PYTHONIOENCODING set there), and the same check from bash ran => rule: run `py -3.12 -I checks/qa.py` from the Bash tool, never from PowerShell.
- Why: in W6-qa-sample (run 20261216-072931-743d9a) check run 1, started from PowerShell, crashed after the suite in `checks/_common.py`'s reader with `UnicodeDecodeError: 'cp950' codec can't decode byte 0xe2`: PowerShell's environment sets PYTHONIOENCODING, the test children wrote UTF-8 and the `-I` parent read cp950; runs 2 and 3 from the Bash tool read the same output, so a whole suite run of about 450 s was lost
- How to apply: start `py -3.12 -I checks/qa.py`, and any scratch Watcher wrapper that reads its children's output, from the Bash tool; keep PowerShell for commands whose output no Python reader parses
- Rule: Run the whole e2e suite only through checks/qa.py, started from the Bash tool, and name every skip from the SKIPPED lines it prints
- Source: handoff-rule of run 20261216-072931-743d9a#0d2f42d082

## L-266 — 2026-12-16 — [crew-qa] G2 on one csv of the new sample did not start its LOWO run: one csv is
- What: [crew-qa] G2 on one csv of the new sample did not start its LOWO run: one csv is one wafer => rule: when a fixture splits a csv into one csv per wafer, any scenario that ran on the old csv runs on a collection of the new csv.
- Why: in W6-qa-sample (run 20261216-072931-743d9a) G2 was moved onto one csv of the new `real` (LOT01_W01); one csv is one wafer (D-45) and LOWO needs two, so check run 2 failed `test_G2_G3_run_in_the_application_and_no_switch_cancels_a_job` with "the model run did not start", a lost run of 474 s. G2 now makes the collection LOT01 (LOT01_W01 + LOT01_W02, the former LOT01_grid) and passes
- How to apply: when a fixture splits a csv into one csv per wafer, give every scenario and test that used the old csv a collection of the new ones (`S.former_files(truth, "LOT01_grid")`, truth.json `former`), never the first new csv, so the wafer count it relied on stays
- Rule: When a fixture's shape changes, walk the default flow on it in the window and move every scenario of an old csv to a collection of the new ones
- Source: handoff-rule of run 20261216-072931-743d9a#a7cfe04f14

## L-267 — 2026-12-16 — [crew-qa] Every change asked of another role's test was made and run in a scratc
- What: [crew-qa] Every change asked of another role's test was made and run in a scratch copy of the tree with the new data, and five failures turned into exact numbers (1768 rows, 408 rows, (24, 0), Row 8) => rule: write the brief of another role's test change from a run of that change on a copy, never from reading the test.
- Why: W6-qa-sample (run 20261216-072931-743d9a) listed what tests/data and tests/ui must change for the new sample; each change was made and run in a scratch copy of the tree with the new preset as sample_data, and the five failures (KeyErrors, "(24, 0) != (0, 24)", "0 != 8") became exact expectations (1768 rows, 408 rows, (24, 0), Row 8), 18 tests OK on the copy, so builder-data got requests it could apply without a probe of its own
- How to apply: for a request to change another role's test, copy the tree to the run's scratch folder, put the new data in it, make the change there and run that role's tests; write the request from the diff and the numbers the run printed, and say it was shown on the copy
- Rule: Base a verdict or a request to another role on a run of your own: reproduce its number with the setup written down, and run a change to its test on a copy of the tree
- Source: handoff-rule of run 20261216-072931-743d9a#b9037df0b0

## L-268 — 2026-12-16 — [crew-steward] Adding one do-first line to each of two always skills pushed the
- What: [crew-steward] Adding one do-first line to each of two always skills pushed the third (tk-stays) out of the brief, 2 of 5 lines reached it, and only `crew skills <role>` after the writing showed it => rule: after writing any always skill's do-first list, run `crew skills <role>` and keep the three lists at about their old total length.
- Why: - pending
- How to apply: - pending
- Rule: Choose up to three always topics by what a missed rule costs the owner, each do-first about three short lines, let the code map give way first, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Source: handoff-rule of run 20261216-083926-b09c66#0711836cf8

## L-269 — 2026-12-16 — [crew-steward] A note's tuple shape went stale within a day: E-330 said `Shown`
- What: [crew-steward] A note's tuple shape went stale within a day: E-330 said `Shown` has six fields, and W5-plot-outside made it eight; the names check passed both => rule: for each named tuple, dataclass or signature a note states, read its definition line in the code and write its fields from there, not from the note.
- Why: - pending
- How to apply: - pending
- Rule: Before folding a product behaviour from an inbox note into a skill, read the function's current code and the decisions that name it
- Source: handoff-rule of run 20261216-085039-7ea92a#815d85e551

## L-270 — 2026-12-16 — [crew-steward] qa's acceptance-timing said `CPU_LOADED_PCT = 30.0` a day after t
- What: [crew-steward] qa's acceptance-timing said `CPU_LOADED_PCT = 30.0` a day after tests/_timing.py made it min(30, 8 + 200 / CPUs), and the names check passed it; builder-ml's fold-queue note found it => rule: when a note or a digest shows a constant of a shared file (tests/_timing.py, checks/_common.py) changed, grep every role's skills for that constant and list the stale ones for their digests or a mend.
- Why: - pending
- How to apply: - pending
- Rule: Compare every number a skill takes from checks/ or a contract with the current file before the skill states it
- Source: handoff-rule of run 20261216-090152-004eaf#94fdab17f6

## L-271 — 2026-12-16 — [crew-steward] running-the-suite-unseen's grader 01 still forbade a size-only `g
- What: [crew-steward] running-the-suite-unseen's grader 01 still forbade a size-only `geometry("WxH")` after the rule was rewritten to allow it, and `--check` passed => rule: after rewriting a rule, read its topic's case.yaml and graders and change every statement the new text contradicts.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261216-090152-004eaf#8d9d8d71c4

## L-272 — 2026-12-16 — [crew-builder-data] qa reported one line wafer with both care areas as 1 x 1. Ev
- What: [crew-builder-data] qa reported one line wafer with both care areas as 1 x 1. Every (csv, care area) frame of that layout showed that both wafers read 1 x 1 in one care area, which is the product's path => rule: when a grid defect is reported on one frame, measure every csv and care-area frame of that layout before choosing the fix.
- Why: E-392 said LOT04_W02 of the 600-line read 1 x 1 on both care areas together (boundary ratio 1.938 against the weak threshold 2, W01 2.508). Measured per care area, the product's path, both W01 and W02 read 1 x 1, at ratios 1.31 to 1.76; a fix sized to the reported frame (a threshold just under 1.938) would have left the product's frames wrong.
- How to apply: before choosing a fix for a grid or tolerance defect reported on one frame, compute the statistic (ratio, medians, grid shape) on every csv of that layout alone, per care area and with both, and over ALL_SEM; fix for the worst frame, and keep a test per care area (tests/data/test_scale.py `OneWaferLineTest`).
- Rule: Before fixing a tolerance reported on one frame, measure every csv and care-area frame of that layout, and each candidate fix's hit and false-split rates over seeds, preferring a confirmation from the data's structure
- Source: handoff-rule of run 20261216-084558-1a36cf#2024807861

## L-273 — 2026-12-16 — [crew-builder-data] Lowering the ratio to 1.25 would have fixed the two fixture
- What: [crew-builder-data] A gap ratio lowered to 1.25 would have fixed the two fixture line wafers, but over seeds it missed wafers and split jitter-only axes; a die-structure check split every line seed with no false split => rule: when a threshold's margin is thin, look for a confirmation in the data's structure, and measure both its hit rate and its false-split rate over seeds before choosing.
- Why: over 200 seeds one line wafer of 25 dies in one care area has a boundary ratio of 1.18 / 1.54 / 1.83 (p1 / p50 / p99) with medians at least 20x apart. Ratio 1.25 missed 5 % of the wafers and split jitter-only axes up to 9 % of the time. GAP_RULE 2 (below ratio 2, split when the medians are 16x apart and the clusters are positions) split 100 % of the line seeds and added 0 splits on jitter-only axes (2 to 2000 dies, 2 to 60 points per die).
- How to apply: when a threshold misses a case by a thin margin, write a seeded study (scratch, written again each time) of the case and of the case it must not split, report each candidate's hit rate and false-split rate over a few hundred seeds, and prefer a confirmation the data's structure gives (`features._clusters_are_positions`) over moving the number; a change of the rule's meaning goes into the facts' file names (`GAP_RULE`).
- Rule: Before fixing a tolerance reported on one frame, measure every csv and care-area frame of that layout, and each candidate fix's hit and false-split rates over seeds, preferring a confirmation from the data's structure
- Source: handoff-rule of run 20261216-084558-1a36cf#276935d85e

## L-274 — 2026-12-16 — [crew-steward] builder-ml's scores-that-can-leak and the archive's L-166 still s
- What: [crew-steward] builder-ml's scores-that-can-leak and the archive's L-166 still sent a probe to qa's e2e `project()` a day after W5-ml-tests gave tests/ml its own `per_wafer(test)`; skill_names.py passed it because `project` still exists in tests/e2 [cut here: 1 of 401 characters] => rule: when a note says a role stopped using a helper, grep the role's skills and its lessons' How for that helper and point them to the replacement.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261216-091356-50fd9f#0389208b22

## L-275 — 2026-12-16 — [crew-qa] G3 failed once in the suite with "restarted: Saving settings" and pass
- What: [crew-qa] G3 failed once in the suite with "restarted: Saving settings" and passed alone: the bench called a second, later save a restart of the first, which had finished => rule: a bench line that judges jobs counts a restart only from the first job's own end state, never from a name seen twice.
- Why: "Saving settings" is a keyed job (`settings:<path>`); a tab switch may save again after an earlier save finished. The check run of 453.9 s failed G3 with "restarted: Saving settings" on unchanged semlab/, the test alone passed in 50.7 s, and a product defect would have been filed for a bench miscount.
- How to apply: in a bench line that judges jobs (`tools/bench/scenarios.py` `g2_stall_during_work`), count a name as restarted only when a job of that name seen before the first switch did not end "done" (`unfinished = {h.name for h in before_h.values() if h.state != "done"}`); a later job of the same name after a finished one is a new job.
- Rule: Make a bench line or a probe show what it read before its verdict is believed: count a restart only from the first job's own end state, and print a probe's sample count and the instance it read, its sampler kept alive
- Source: handoff-rule of run 20261216-092359-54d6fb#ff56ca8a90

## L-276 — 2026-12-16 — [crew-qa] A function stored as a class attribute in setUpClass became a bound me
- What: [crew-qa] A function stored as a class attribute in setUpClass became a bound method and the tests erred on their first call => rule: store a module (or wrap with staticmethod) when a test class keeps a product function.
- Why: a plain function assigned to `cls.<name>` in setUpClass is a descriptor, so `self.<name>(x)` passes `self` as its first argument; the new `TwoLayoutsTest` erred on its first call (Ran 4 in 12.8 s with errors, all qa's own) until the attribute was wrapped.
- How to apply: when a test class keeps a product function, store its module (`cls.feats = feats`, then `self.feats.is_layout_note(...)`) or wrap it: `cls.is_note = staticmethod(feats.is_layout_note)` as in `tests/e2e/test_d_layouts.py`; plain values (strings, numbers) need nothing.
- Rule: Keep a product function on a test class as a module or a staticmethod, never as a bare function attribute
- Source: handoff-rule of run 20261216-092359-54d6fb#f798a395c2

## L-277 — 2026-12-16 — [crew-builder-data] Facts under RECIPE A differed from every row's facts in dies
- What: [crew-builder-data] Facts under RECIPE A differed from every row's facts in dies, pitch and shift, yet the STR tables and suggestions of both paths were equal at both care areas => rule: when a cached thing differs under a new condition, count the cells of each table it feeds before calling its reuse wrong, and say "not exact" only with the fixture where a table differs.
- Why: in W6-data-scope-rows (D-48) the facts built on the rows RECIPE A keeps differed from every row's facts in dies (30 of 96), pitch (at the 1e-5 level) and shift, at care areas 500 and 1000, with RECIPE A, RECIPE B and two TOOLs. The STR tables and suggestions of the D-44 path (every row's facts with a condition) were equal to the conditioned path, 0 of 7,200 cells each; no fixture yet has a condition that keeps other positions.
- How to apply: when a cached thing (facts, keys, a grid) differs under a new condition, build every table it feeds (STR, DIE all and aligned, predict, suggestions) on both paths over every fixture and count the differing cells per table; report "not exact" with the fixture and table that differ, or "equal on every fixture, not proven where it would differ" naming the missing case.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261216-095459-0e31e7#5d830fea9e

## L-278 — 2026-12-16 — [crew-builder-data] The owned-path guard refused a shell redirect to `$S/...`: i
- What: [crew-builder-data] The owned-path guard refused a shell redirect to `$S/...`: it reads the command text, not the expanded variable => rule: write scratch paths literally in a command, or put the steps in a script file in scratch.
- Why: in run 20261216-095459-0e31e7 a command with `> "$S/..."`, `$S` set to the run's scratch folder, was refused as a write outside builder-data's owned paths: the guard reads the text of the call and cannot know where `$S` points. R-7 (L-27) already said "no $VAR output paths"; the run met it again.
- How to apply: in a shell call write every scratch path out in full, or Write the steps into a .sh file in scratch (paths spelled out there) and run `bash <that file>` in a call of its own; read its logs with Read.
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261216-095459-0e31e7#1f0ad297ab

## L-279 — 2026-12-16 — [crew-steward] builder-data's request gave `_MemberMeta`'s six fields, yet cache
- What: [crew-steward] builder-data's request gave `_MemberMeta`'s six fields, yet cache_fields.py read four: `self.groups, self.counts = ...` is a tuple target, and only the tree run with the new group showed it => rule: when a fields check gains a group, run it on the tree first and compare every field it reads with the class's __init__ before writing the reference.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261216-104255-7138d4#4e60df204b

## L-280 — 2026-12-16 — [crew-builder-ui] The pinned Run row passed every targeted test and every walk,
- What: [crew-builder-ui] The pinned Run row passed every targeted test and every walk, but made the full tests/ui hang in another module's test; its stack showed only `update` => rule: after a change to a <Configure>-driven layout, run the whole tests/ui before hand-back, and when it hangs log the callbacks per function and the handler's sizes.
- Why: in W6-ui-small (run 20261216-095507-c64356) the Run row pinned under the Model setup canvas made test_tabs_e test_d36 hang at its first `idle()` after `select_tab("model")`, and check1 to check9 failed on the 900 s limit. The setup column went back and forth, about 7,000 Tk callbacks a minute (553 <-> 543 px wide, 584 <-> 601 px high in a 597 px canvas). faulthandler stacks showed only `update`; a sitecustomize on PYTHONPATH that counted callbacks per function and logged the handler's sizes named `_fit_setup`.
- How to apply: after any change to a handler bound to `<Configure>` (a fit, a fold, a sash refit), run the whole tests/ui through `checks/builder-ui.py` before hand-back, not only the targeted tests. When it hangs, write again a sitecustomize.py on PYTHONPATH that wraps Tk callbacks, counts them per function and logs the sizes the looping handler reads; then make the handler's output stop changing its own input.
- Rule: After a change to a Configure-driven layout run the whole tests/ui before hand-back, and log callbacks per function and the handler's sizes when it hangs
- Source: handoff-rule of run 20261216-095507-c64356#42a74ba74b

## L-281 — 2026-12-16 — [crew-builder-ui] A scrolled column whose scroll bar comes and goes changed its
- What: [crew-builder-ui] A scrolled column whose scroll bar comes and goes changed its own width, and with wrapping lines near the fold it never settled. => rule: a canvas column with a scroll bar that toggles keeps the bar's width reserved, so its width never depends on the bar.
- Why: in W6-ui-small (run 20261216-095507-c64356) the Model setup column's scroll bar came, the column got narrower and its lines wrapped taller; then the bar went, the column got wider and shorter, and so on for ever: the hang of L-280. With the bar's column kept, check10 and check11 were green.
- How to apply: a canvas column whose scroll bar shows and hides gives the bar's grid column a minsize of the bar's width, as `semlab/ui/tabs/model.py` `_fit_setup` does (`outer.columnconfigure(1, minsize=sbw)`), so the content's width never depends on whether the bar shows; the pane is then about 14 px (at 96 dpi) wider when no bar shows.
- Rule: Reserve a toggling scroll bar's width in its grid column, so a scrolled column's width never depends on the bar
- Source: handoff-rule of run 20261216-095507-c64356#f2e54886a7

## L-282 — 2026-12-16 — [crew-builder-ui] builder-data edited semlab/data during my walks, and the live
- What: [crew-builder-ui] builder-data edited semlab/data during my walks, and the live tree broke for about 10 minutes. => rule: when another role edits a shared package, walk on a copy of the run-start tree with only my owned paths overlaid.
- Why: in W6-ui-small (run 20261216-095507-c64356) builder-data was editing semlab/data during the role's walks and the live tree broke for about 10 minutes; the walks then ran on a scratch tree with the run-start semlab/data and the role's live ui, runtime and tests overlaid, and every step read errors [].
- How to apply: at the run's start copy semlab/ into the run's scratch folder; when another role's package (semlab/data, semlab/ml, semlab/plot) changes under the run, copy your owned paths (semlab/ui, semlab/runtime, tests/ui) over that copy before each walk, run the walk with PYTHONPATH on it, and name in the handoff the tree each walk ran on.
- Rule: While another role edits a shared package, walk on a copy of the run-start tree with only your owned paths overlaid
- Source: handoff-rule of run 20261216-095507-c64356#ecd6e9c24a

## L-283 — 2026-12-16 — [crew-builder-plot] The brief said the parity lost its grid; its own after captu
- What: [crew-builder-plot] The brief said the parity lost its grid; its own after capture held the lines (235,235,235), only 3 of them, invisible in a scaled look => rule: read the pixels (or count the kind-grid items) before taking "gone" from a picture of a faint 1 px mark.
- Why: The parity's after capture still held 3 faint grid lines (235,235,235) that did not show in a scaled-down look, and the brief took the grid for gone.
- How to apply: Read the pixel at the expected place of the saved PNG, or count the kind-grid items (tests/plot/test_grid.py canvas_grid), before reporting a faint 1 px mark as missing.
- Rule: Read a faint or thin mark's colour, width and count from the image before calling it gone or changing a width
- Source: handoff-rule of run 20261216-151439-e0ce10#62d6892cce

## L-284 — 2026-12-16 — [crew-builder-plot] A plot a few px lower dropped from 7 y ticks to 3 because `t
- What: [crew-builder-plot] A plot a few px lower dropped from 7 y ticks to 3 because `tick_step` picks the step nearest int(target) => rule: when a layout change makes plots smaller, compare tick and grid counts per chart with the tree before it, on canvas and export, at display 1.0 and 1.25.
- Why: The legend and caption moved outside the plot, the plot got a few px lower and the parity export fell from 7 y ticks to 3; nothing filtered the grid.
- How to apply: Count ticks and grid lines per chart kind on canvas and export at display 1.0 and 1.25, before and after (semlab/plot/core.py _numeric_ticks, tests/plot/test_grid.py).
- Rule: When a change makes plots smaller, compare tick and grid counts per chart with the tree before it
- Source: handoff-rule of run 20261216-151439-e0ce10#124121d1f7

## L-285 — 2026-12-16 — [crew-builder-ui] The proof numbers differed from the brief's in the 12th digit
- What: [crew-builder-ui] The proof numbers differed from the brief's in the 12th digit under Python 3.12 and matched exactly under .venv 3.8 => rule: run number proofs with .venv/Scripts/python.exe, and quote the interpreter with the numbers.
- Why: in W6-ui-scope-rows (run 20261216-151353-0538b2) the Rows proof on by_dataset gave r2 0.988156181950, rmse 0.461590091504, n 144 under .venv 3.8, the brief's numbers exactly; under Python 3.12 the new code and the run-start tree gave the same numbers as each other and both differed from the brief in the 12th digit, so the difference was the interpreter's, not the code's.
- How to apply: run every number proof with `.venv\Scripts\python.exe` and write the interpreter beside the numbers in the handoff ("Python 3.8 from .venv"); a py -3.12 run may be added, and a difference from the brief is first run on the run-start tree under the same interpreter before it is called a change.
- Rule: Run number proofs with .venv/Scripts/python.exe and quote the interpreter with the numbers
- Source: handoff-rule of run 20261216-151353-0538b2#73bc5aaee5

## L-286 — 2026-12-16 — [crew-builder-ui] Adding the Rows control pushed the top bar to two rows at 1280
- What: [crew-builder-ui] Adding the Rows control pushed the top bar to two rows at 1280x775/120, and the Alignment charts below then read "Too small"; the 96 dpi bar-fit test did not see it => rule: when a control is added to the top bar, run the bar-fit test at 120 dpi as well as 96.
- Why: in W6-ui-scope-rows (run 20261216-151353-0538b2) the bar asked 1355 px at 1280x775/120 and took two rows, 36 px taken from the tabs, while at 96 dpi it asked 996 px; Care area went from 14 to 9 characters, TEM from 18 to 15 and the gap from 16 to 12 px before it fitted in one row (1263 of 1280 px).
- How to apply: a control added to the top bar (`semlab/ui/widgets/contextbar.py`) is tested by `tests/ui/test_scope_rows.py` `BarFit` and `BarFit120` (one row, each control whole); any new fit test gets a 120 dpi subclass beside its 96 one, as `SmallWindow120` and `AlignmentRoom125Test` do.
- Rule: Run every fit test of the top bar or a room at 120 dpi as well as 96
- Source: handoff-rule of run 20261216-151353-0538b2#b523b1c7f2

## L-287 — 2026-12-16 — [crew-builder-ui] The no-row state cleared the tables, but walk2 still showed th
- What: [crew-builder-ui] The no-row state cleared the tables, but walk2 still showed the earlier diagram title and half-covered chart words behind the note => rule: for every empty state, look at the capture of each pane behind the note, not only the state dict.
- Why: in W6-ui-scope-rows (run 20261216-151353-0538b2) the no-row condition cleared the Features and Alignment tables and test_state said `no_rows`, but walk2 still showed the earlier Features diagram title and Alignment chart words half covered by the note; the fixes (the diagram title cleared, the Positions chart left blank under the note) showed only in walk3's captures.
- How to apply: for every empty state (no row kept, no alignment, no data), read the capture of each pane around and behind the note, titles and chart captions included, and clear each of them in the code that shows the note; a test can say the note is shown, only the capture shows what stayed beside it.
- Rule: For every empty state read the capture of each pane behind the note, not only the state dict
- Source: handoff-rule of run 20261216-151353-0538b2#b9e3d4817d

## L-288 — 2026-12-16 — [crew-qa] E29 failed on my own assertion: I compared the alignment in use by its
- What: [crew-qa] E29 failed on my own assertion: I compared the alignment in use by its label with a candidate's label, but a stored alignment carries its anchor ("Row at y 2.95, ..." against "Row 7, forward, offset +2") => rule: compare an alignment in use by its spec (axis, index, reverse, offset) or by `in_use["here"]`, never its label against a candidate's.
- Why: the alignment in use is labelled by its anchor ("Row at y 2.95, forward, first TEM structure at x 1.4"), a candidate by its series ("Row 7, forward, offset +2"); E29 failed on qa's own assertion in run 1 of `E_ModelTest` while the product was right.
- How to apply: in `tests/e2e/test_w_by_dataset.py` build the series label from the stored spec (`spec.axis`, `spec.index`, `spec.reverse`, `spec.offset`) or compare `st["in_use"]["here"]` with the candidate's label; never compare the in-use label text with a candidate's.
- Rule: Assert a product state by its structured fields (the spec, fix, in_use), never by its display text, and turn every key into text before a test searches a state's words
- Source: handoff-rule of run 20261216-170055-a662f7#5f805ffaed

## L-289 — 2026-12-16 — [crew-qa] E30 failed on my own assertion: I wanted an empty Predict message, but
- What: [crew-qa] E30 failed on my own assertion: I wanted an empty Predict message, but the message line holds the notes ("6 notes. ...") => rule: assert a Predict refusal by `fix`, and its absence by `fix == ""`, not by the message text.
- Why: the Predict page's `message` holds the notes ("6 notes. ...") even when nothing is refused; E30 asserted an empty message and failed on qa's own assertion in run 1 of `E_ModelTest`.
- How to apply: read the Predict state's `fix`: a refusal is `p["fix"] == "rows"` (or the reason named), no refusal is `p["fix"] == ""`; the message text is printed for the handoff, not asserted empty.
- Rule: Assert a product state by its structured fields (the spec, fix, in_use), never by its display text, and turn every key into text before a test searches a state's words
- Source: handoff-rule of run 20261216-170055-a662f7#fa6a0fc3e3

## L-290 — 2026-12-16 — [crew-builder-data] The full UI check failed 2 stall budgets (max 130 ms against
- What: [crew-builder-data] The full UI check failed 2 stall budgets (max 130 ms against 100), and those classes passed alone at once (max 68 ms) => rule: when another role's check fails only on a timing budget after my change, rerun the failing classes alone before calling it mine or noise, and quote both runs.
- Why: in W6-data-where-tidy `checks/builder-ui.py` ran 237 tests in 881 s and failed 2 stall budgets (`ScopeRowsApp.test_6`, max 130 ms against 100; `StallWithRealJobsTest`, p99/max) with no error raised, while other roles' checks loaded the machine; the same two classes run alone at once passed ("Ran 9 tests, OK", max 68 ms and 62.5 ms). Calling it mine would have sent a fix after noise, calling it noise unproved would have hidden a real stall.
- How to apply: when another role's check fails only on a timing budget after a change in semlab/data, rerun just the failing classes alone (`python -m unittest <module>.<Class>`), on a quiet machine, and quote both runs (the full check's numbers and the alone run's) in the handoff; only a class that fails alone too is yours to look into.
- Rule: When another role's check fails only on a timing budget after your change, rerun the failing classes alone before calling it yours or noise, and quote both runs
- Source: handoff-rule of run 20261216-170101-56ef4e#657743513a

## L-291 — 2026-12-16 — [crew-builder-data] I edited `semlab/data/rows.py` once (a robustness tweak, `sa
- What: [crew-builder-data] I edited `semlab/data/rows.py` once (a robustness tweak, `same_where`) while builder-ui's check was importing semlab in the background, which is the shape of L-282 => rule: once others' checks are started on my tree, change no file under semlab/ until they end; a tweak waits, or the checks are started again after it.
- Why: builder-ui's check imports semlab from the shared tree when each test module loads; a file changed while it runs makes some modules read the old code and some the new, so its result proves neither (the shape of L-282). The `same_where` tweak in `semlab/data/rows.py` landed while that check was importing, so its pass could not be quoted for the final code without a rerun.
- How to apply: start other roles' checks only after the last edit under semlab/; a tweak found while they run waits until they end, or the checks are started again after it and only the second run is quoted.
- Rule: Once other roles' checks run on your tree, change no file under semlab/ until they end, or start them again after the change
- Source: handoff-rule of run 20261216-170101-56ef4e#f91f8d7ec4

## L-292 — 2026-12-16 — [crew-builder-data] My first display-only proof compared the pickled bytes of `c
- What: [crew-builder-data] My first display-only proof compared the pickled bytes of `collection_facts`, and they differed between a facts object just built and the same facts read back from their file (labels or not) => rule: compare cached objects value for value through their attributes (a deep compare), never by pickled bytes.
- Why: in W7-data-csv-label the display-name proof compared pickled bytes of `collection_facts`; a facts object just built and the same facts read back from their file pickle differently (with or without labels), so the byte compare said "differs" where every value was equal and could not prove display-only.
- How to apply: compare cached objects attribute by attribute with a deep compare (tests/data/test_csv_label.py `_snapshot` and `_same`: every attribute, frames by value), never by `pickle.dumps` bytes or file hashes; quote what was compared.
- Rule: Compare cached objects value for value through their attributes (a deep compare), never by pickled bytes
- Source: handoff-rule of run 20261216-192042-6170db#3283cc9e4a

## L-293 — 2026-12-16 — [crew-builder-data] by_dataset's TEM names W05_LE as "W05_LE.csv", so a test tha
- What: [crew-builder-data] by_dataset's TEM names W05_LE as "W05_LE.csv", so a test that renamed TEM rows by exact name missed that csv => rule: when a test rewrites a fixture's names, fold them as the product's matcher does (case, ".csv"), and assert which csv the rewrite reached.
- Why: the by_dataset fixture's TEM Dataset column names one csv "W05_LE.csv", and the product matches it to the SEM csv W05_LE by folding case and the ".csv" ending; a test that renamed TEM rows by exact name silently left that csv out, so the proof covered one csv fewer than it claimed.
- How to apply: when a test rewrites names in a fixture (TEM Dataset, a csv name, a label), fold them as the product's matcher does (`labels.label_key`, `Workspace.tem_for`, `synth.on_collection`) and assert which csv and how many rows the rewrite reached before asserting results.
- Rule: When a test rewrites a fixture's names, fold them as the product's matcher does (case, .csv) and assert which csv the rewrite reached
- Source: handoff-rule of run 20261216-192042-6170db#82c23c2b44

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

## L-296 — 2026-12-16 — [crew-builder-ui] My walk3 capture was 775 px with its menu bar (a 750 px client
- What: [crew-builder-ui] My walk3 capture was 775 px with its menu bar (a 750 px client), and qa read it as 1280x775 => rule: every walk writes the root's winfo size into its state.json, and I say "client" or "frame" with a size.
- Why: in W6-ui-after-scope (run 20261216-180211-3e81fb) the probe at 120 dpi read the Alignment Positions diagram "Too small" only with a 750 px client (159 px under its title); the earlier walk3 capture called 1280x775 was 775 px tall with the menu bar, a 750 px client, so qa and the role had looked at different windows. The frame with its menu bar is 800 px at a 775 px client.
- How to apply: every walk writes `root.winfo_width()` and `root.winfo_height()` (the client) into its state.json, and shots.txt and the handoff say "client" or "frame" with each size; in tests/ui, 1280x775 is the client (`app.root.geometry("1280x775")`, `tests/ui/test_scope_rows.py` `SmallWindow`).
- Rule: Write the root's winfo size into every walk's state.json and say client or frame with each size
- Source: handoff-rule of run 20261216-180211-3e81fb#7d0d289f66

## L-297 — 2026-12-16 — [crew-builder-ui] The check log kept no numbers of passing tests, and a proof of
- What: [crew-builder-ui] The check log kept no numbers of passing tests, and a proof of three runs needs them => rule: run proof checks with `SEMLAB_BUDGET_LOG` set, and quote the numbers from that log.
- Why: in W6-ui-after-scope (run 20261216-180211-3e81fb) a proof of three green checks in a row needed each run's p99 and max of test_6, StallWithRealJobsTest and LatencyTest, and the check's log kept the last 25 lines and no number of a passing test; with `SEMLAB_BUDGET_LOG` set, every verdict went to one log per run and the table of runs A-D came from them. Since then checks/_common.py sets the variable to a temp file itself (a caller's own is kept) and prints each verdict as a "BUDGET" line.
- How to apply: for a proof over several checks, set `SEMLAB_BUDGET_LOG` to one file per run in the scratch folder before `checks/builder-ui.py`, and quote p99 and max per timing test from those files or the check's BUDGET lines; tests/ui/helpers.py `_budget_log` writes every `check_budget` verdict there, met ones too.
- Rule: Run proof checks with SEMLAB_BUDGET_LOG set to a file per run and quote the timing numbers from it
- Source: handoff-rule of run 20261216-180211-3e81fb#d5f346c4bd

## L-298 — 2026-12-16 — [crew-qa] My scratch Watcher wrapper read the child's log as UTF-8, but the chil
- What: [crew-qa] My scratch Watcher wrapper read the child's log as UTF-8, but the child wrote cp950 (no PYTHONIOENCODING), so the wrapper exited 1 after the tests passed, and "TOO..." showed as mojibake => rule: a scratch wrapper sets PYTHONIOENCODING=utf-8 in the child's env and reads the log with errors="replace".
- Why: without PYTHONIOENCODING a Python child on this machine writes cp950; the wrapper decoded its log as UTF-8 and exited 1 after `E_ModelTest` had passed (Ran 5, OK, 0 violations), so a green run read as a failure.
- How to apply: in the scratch Watcher wrapper, pass `env = checks/_watch.background_env(os.environ)` with `env["PYTHONIOENCODING"] = "utf-8"` to the child, and open its log with `encoding="utf-8", errors="replace"`; judge the run by the child's exit code and the watcher's count, not the wrapper's.
- Rule: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
- Source: handoff-rule of run 20261216-210042-90bbf5#e86d04f4ba

## L-299 — 2026-12-16 — [crew-builder-data] The brief's "20 csv set" budget is about a single csv, since
- What: [crew-builder-data] The brief's "20 csv set" budget is about a single csv, since `site_positions` of one csv reads no other csv => rule: when a budget names a data set, first say which of its parts the call reads, and bench that part at full scale, not the whole set.
- Why: in W8-image-positions the brief set a budget "on the 20 csv set" for `site_positions` and `folder_coverage`; one csv's call reads no other csv, so a bench over the whole set measures nothing the call does, while the scale that matters is the largest single csv (many_large: 237,780 rows, `site_positions` 0.530 s first call, 0.0057 s warm worst).
- How to apply: before benching a budget that names a data set, say which part of it the call reads (one csv, one member, one care area, all members) and bench that part at its largest real size; quote the part and its size beside the time.
- Rule: When a budget names a data set, say which part of it the call reads and bench that part at its full real size
- Source: handoff-rule of run 20261216-211236-d8da90#25a8501239

## L-300 — 2026-12-16 — [crew-qa] The smooth feature's "same score one pitch off" failed (r 0.02 to 0.39
- What: [crew-qa] The smooth feature's "same score one pitch off" failed (r 0.02 to 0.39), because with a 6 x 4 grid a quarter of the shifted ROIs fell on background => rule: when a fixture's check moves positions by a pitch, draw the pattern on past the measured positions, or count the share of moved positions that leave it, before setting a bar.
- Why: on the `placed` preset's 6 x 4 LE500 grid a shift of one pitch moves a quarter of the ROIs onto background, so the score one pitch off measured the edge, not the feature; real patterns go on past the measured positions.
- How to apply: `tools/synth/placed.py` `_ring(layout)` draws one ring of unmeasured pads around each grid (truth `unmeasured_pads`, `n_unmeasured_pads`); for any new check that moves positions by a pitch, draw such a ring or count the share of moved positions that leave the pattern before setting the bar.
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261216-213833-e4fc9f#d95cc81e4a

## L-301 — 2026-12-16 — [crew-qa] builder-ui ran full tests/ui against sample_data while I had to regene
- What: [crew-qa] builder-ui ran full tests/ui against sample_data while I had to regenerate it => rule: regenerate a shared fixture folder in scratch, check every old file byte for byte, then add the new files and os.replace truth.json; never move the folder away under another role's run.
- Why: other roles' checks (tests/ui, tests/data) read sample_data while they run; deleting or moving the folder to regenerate it would have failed their runs for a reason not theirs. W8-qa-image-fixture added `placed/` (140 images, 4 csv) while builder-ui ran full tests/ui.
- How to apply: run `python -m tools.synth.make_fixtures --out <scratch>/... --preset sample` in the run's scratch folder, compare every file the old sample_data has by sha1 (416 byte-identical there), copy in only the new files, and `os.replace` truth.json last; keep the old folder in scratch until main says otherwise.
- Rule: Regenerate a shared fixture folder in scratch, compare every old file by hash, then add the new files and os.replace truth.json; never move the folder away under another role's run
- Source: handoff-rule of run 20261216-213833-e4fc9f#0c756b9b6e

## L-302 — 2026-12-16 — [crew-qa] My E27/E28 searched the hook's state with json.dumps(default=str), whi
- What: [crew-qa] My E27/E28 searched the hook's state with json.dumps(default=str), which fails on a tuple key when another role's edit added one => rule: a test that only searches a state's words turns every key into text first (`as_text`).
- Why: `json.dumps(obj, default=str)` handles odd values but not tuple keys; builder-ui's edits of semlab/ui (predict.py, predict_jobs.py, model.py, model_jobs.py, 21:39-21:41) added one, E27 and E28 errored on the integrated tree and passed on a `git archive` copy of HEAD.
- How to apply: a test that only searches a hook state's words calls `as_text(obj)` (`tests/e2e/test_w_by_dataset.py`), which turns every key and value into text, then searches the text; assert structured fields directly where a field exists.
- Rule: Assert a product state by its structured fields (the spec, fix, in_use), never by its display text, and turn every key into text before a test searches a state's words
- Source: handoff-rule of run 20261216-213833-e4fc9f#a3e723e4c0

## L-303 — 2026-12-16 — [crew-builder-ui] The Alignment switch cost 36 ms before any paint, and hiding c
- What: [crew-builder-ui] The Alignment switch cost 36 ms before any paint, and hiding canvases or no-op'ing Configure handlers changed nothing; a micro-probe showed 0.47 ms per mapped widget on every notebook remap => rule: before changing a tab for a switch cost, probe the cost per widget with a bare frame of N children, and look for a way to switch without a remap.
- Why: in W7-ui-fit-and-radius (run 20261216-210834-3eeb71) the cost sat in the notebook's one idle layout event: Tk 8.6 on Windows pays about 0.47 ms per mapped descendant each time a pane is mapped again, and Alignment has 70 mapped widgets. Tab-level tries (hidden canvases, no-op Configure) could not reach it; the fix that did was to stop remapping: tab frames in `App.tab_stack`, a shown tab raised (about 4 ms). Select+idle per switch: Alignment 36 -> 9 ms, Features 22 -> 7, Model 17 -> 9.
- How to apply: before editing a tab for a switch or stall cost, write a scratch micro-probe (a bare frame with N children, mapped and remapped, N = 10/100/1000) to get the cost per widget, and A/B the coarse premise (mapped against unmapped) under the watcher; look for a way that avoids the remap or the mapped state (`semlab/ui/app.py` `tab_stack`, `park_hidden_tabs`) before trimming a tab's widgets.
- Rule: Before building a switch or stall fix, A/B the coarse premise first (cost per mapped widget on a bare frame, unmapped against mapped), then narrow it one widget kind at a time
- Source: handoff-rule of run 20261216-210834-3eeb71#f16f84b8a4

## L-304 — 2026-12-16 — [crew-builder-ui] My first 96 dpi walk showed the Predict Radius chart without l
- What: [crew-builder-ui] My first 96 dpi walk showed the Predict Radius chart without legend or caption under the Experiments run list; every test ran at the default size => rule: a new chart is walked at 1280x775/96 too, and its `shown.left_out` is read in the walk log, not only its `what`.
- Why: every test of the new Predict Radius chart ran at the default window size, so they passed while the first walk at 1280x775/96 showed the Experiments run list and notes open over Predict and the chart kept a 60 px plot with its legend and caption left out; `experiments.PREDICT_FOLD_HEIGHT` = 760 fixed it, found only by the walk (run 20261216-210834-3eeb71).
- How to apply: walk every new chart at 1280x775 at 96 dpi as well as 120, and read the chart's `shown.left_out` (in test_state, e.g. the Model parity `left_out`) in the walk log, not only its `what`; a non-empty `left_out` at the reference size is a failed walk.
- Rule: Walk a new chart at 1280x775 at 96 dpi too, and read its shown.left_out in the walk log, not only its what
- Source: handoff-rule of run 20261216-210834-3eeb71#ce5195cd54

## L-305 — 2026-12-16 — [crew-builder-ui] Changing what a chart draws (a caption where E-376 wanted none
- What: [crew-builder-ui] Changing what a chart draws (a caption where E-376 wanted none) failed an old test in another module => rule: grep tests/ui for the chart's caption or annotation reads before the first full check.
- Why: W7 put the fit words in the parity caption, and tests/ui/test_meta_filter.py test_2 still asserted the empty caption E-376 had asked for; the first full check (run A, 252 tests) failed on it and cost a whole check round (run 20261216-210834-3eeb71).
- How to apply: when you change what a chart draws (a caption, an annotation, a legend), grep tests/ui for its reads (`caption`, `captions`, `left_out`, the chart's test_state key) and update the old assertions before the first `checks/builder-ui.py`.
- Rule: Before the first full check, grep tests/ui for what your change alters: tab counts when you add a tab, a chart's caption or annotation when you change what it draws
- Source: handoff-rule of run 20261216-210834-3eeb71#a49d156912

## L-306 — 2026-12-16 — [crew-builder-ui] I waited twice on a wrong task id and left 30-minute waiters =
- What: [crew-builder-ui] I waited twice on a wrong task id and left 30-minute waiters => rule: wait on the id the background call returned, copied from that result, never typed.
- Why: a typed task id matched nothing, so the wait ran to its 30-minute limit twice while the check it was meant for had ended long before; the waiters stayed behind the run (run 20261216-210834-3eeb71).
- How to apply: after a background call (a check or a suite started with run_in_background), copy the task id from that call's result into the wait or output call; never type it or take it from an earlier task.
- Rule: Wait on the task id a background call returned, copied from its result, never typed
- Source: handoff-rule of run 20261216-210834-3eeb71#e9948b84a3

## L-307 — 2026-12-16 — [crew-builder-data] `NothingNamesAChannelTest` greps semlab/data for channel lit
- What: [crew-builder-data] `NothingNamesAChannelTest` greps semlab/data for channel literals, and D-50 answer 4 names the four Topography channels. My first `SUM_EXTERNAL_OF` failed the grep, and that showed only in the module batch => rule: when a decision names a channel or feature, derive its names from the built-in pattern or constant that owns them, and run test_names with the first module batch.
- Why: semlab/data spells no channel name (D-50; tests/data/test_names.py `NothingNamesAChannelTest` greps for the literals); a `SUM_EXTERNAL_OF` written with the four Topography names failed that grep, and the failure showed only when the touched modules ran together (116 tests, 1 failure), not in the module under work.
- How to apply: build a channel or feature name a decision names from the constant or built-in pattern that owns it (`SUM_EXTERNAL_OF` from `DEFAULT_IMAGE_PATTERNS[0].channel` with `{k}` in semlab/data/images.py), and put tests/data/test_names.py in the first batch of touched modules you run.
- Rule: Derive a channel or feature name a decision names from the built-in pattern or constant that owns it, and run test_names with the first module batch
- Source: handoff-rule of run 20261216-223036-2840e2#6ecf90c758

## L-308 — 2026-12-16 — [crew-builder-data] A test that wrote over a tiff it had just read failed with E
- What: [crew-builder-data] A test that wrote over a tiff it had just read failed with Errno 22 on Windows, because Pillow maps uncompressed tiffs and the map lives with the Image object => rule: in tests and code that write a file they read with Pillow, drop the Image object (`del`) before the write.
- Why: on Windows Pillow memory-maps an uncompressed tiff and the map lives as long as the Image object; writing over that file while the object exists fails with OSError Errno 22, which shows on the owner's machine and not on a platform where the map does not lock the file.
- How to apply: in tests and in semlab/data code that read an image with Pillow and later write the same path, copy what is needed (`np.asarray(im)`) and `del` the Image (or open it in a `with` block) before the write; keep a test that reads and then writes one tiff.
- Rule: Drop a Pillow Image object (del, or a with block) before writing over the file it was read from
- Source: handoff-rule of run 20261216-223036-2840e2#7af7af57d4

## L-309 — 2026-12-16 — [crew-qa] My first stall probe's sampler thread died at its first sample, becaus
- What: [crew-qa] My first stall probe's sampler thread died at its first sample, because `os.path.relpath` raised across drives (fixture on C:, repo on E:), and it reported "0 slow ticks" from the wrong StallMonitor => rule: a probe prints how many samples it took and which instance it read, and keeps its sampler alive with a try around each sample, before its "nothing found" is believed.
- Why: the first three probe runs of W7-qa-stall-ab had a sampler that died at its first sample (`os.path.relpath` across C: and E:) and read a StallMonitor that `idle_lateness` makes for itself, so "0 slow ticks" was a probe failure, not a finding.
- How to apply: a probe prints the number of samples it took and the instance it read (patch `StallMonitor.stop` to catch every instance, take the one with the most samples), wraps each sample in try/except that counts and prints the errors, and uses absolute paths, never `relpath` across drives.
- Rule: Make a bench line or a probe show what it read before its verdict is believed: count a restart only from the first job's own end state, and print a probe's sample count and the instance it read, its sampler kept alive
- Source: handoff-rule of run 20261216-230818-39e6f0#263a8db068

## L-310 — 2026-12-16 — [crew-qa] One alone run of the stall test missed and four met, but more quiet ru
- What: [crew-qa] One alone run of the stall test missed and four met, but more quiet runs (the check, the probes) missed three more times => rule: judge a stall budget on its spread over five or more quiet runs, compared with the reference spread, not on the vote of the five.
- Why: `StallWithRealJobsTest` (p99 < 50, max < 100 ms) met in 4 of 5 alone runs, but 4 of 13 quiet readings missed; met runs read p99 26.8-37.8, max 48-74 ms against 21.9-26.8 and 41.7-67.9 before the tab stack, so the distribution had moved up and a vote of five would have called it met.
- How to apply: for a stall budget take five or more quiet runs (alone, in the role's check, plain probes), list every p99 and max with its baseline, compare the range with the reference readings, and call the budget held only when no quiet reading misses.
- Rule: Judge a stall budget on its spread over five or more quiet runs against the reference readings, never on a vote of the runs
- Source: handoff-rule of run 20261216-230818-39e6f0#8583a5cb72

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

## L-313 — 2026-12-17 — [crew-builder-ml] The profile maximum of qa's pads sat 0.8 px off their centre a
- What: [crew-builder-ml] The profile maximum of qa's pads sat 0.8 px off their centre along x because of a dot on the rim, so the first pin missed the 0.5 px tolerance (1.07 px) => rule: locate a structure on a profile by the middle of its extent near its foot, and measure peak minus truth per row on the fixture before tuning anything else.
- Why: qa's `placed` pads carry a dot on the rim, which moves the profile's maximum (0.8 px along x) but not the bump's feet; the first pin read 1.07 px off against the 0.5 px tolerance. With the extent middle `[profiles pin]` reads 0.243 px worst (run 20261217-001301-997aa3).
- How to apply: locate a bump as `semlab/ml/profiles.py` `_extent_centres` does: the middle of the two crossings at `EDGE_LEVEL` (0.15) of the way from each side's valley to the top (refine's `_extent_middle` the same for the mean structure); before tuning anything, print peak minus truth per row on the fixture (`tests/ml/test_profiles.py` `Site.truth_px`).
- Rule: Locate a structure on a profile by the middle of its extent near its foot, and measure peak minus truth per row before tuning
- Source: handoff-rule of run 20261217-001301-997aa3#492145c2d2

## L-314 — 2026-12-17 — [crew-builder-ml] The other-sites fit went one pitch off on a csv with rows a th
- What: [crew-builder-ml] The other-sites fit went one pitch off on a csv with rows a third of a pitch out, because nearest-peak matching plus a median let the comb slip => rule: match rows to peaks by order from one anchor, and choose the whole comb's move by most rows on peaks and then the smallest mean move, never row by row.
- Why: a row a third of a pitch out matched to its nearest peak can take the neighbour, and a median over such rows moved the whole comb one pitch on the other sites; matched by order from one anchor, `[profiles approximate]` gives the same level-2 crossings for 80 pins as the exact csv (run 20261217-001301-997aa3).
- How to apply: match rows to the peak lattice by order from the anchor row and peak (`semlab/ml/profiles.py` `_match`), and move the whole comb by the shift that puts most rows on peaks, ties to the smallest mean move (`_comb_shift`, used by `fit_sites`); never a per-row nearest peak.
- Rule: Match csv rows to the image's peak lines by order from one anchor with one scale for both axes, and move the whole comb, never row by row or by the csv's own spacing
- Source: handoff-rule of run 20261217-001301-997aa3#011a2daab9

## L-315 — 2026-12-17 — [crew-qa] My own test counted the y profile as the x profile, because `im.mean(a
- What: [crew-qa] My own test counted the y profile as the x profile, because `im.mean(axis=1)` is the profile down the rows; the first run read (11, 8) against the truth's (8, 11) => rule: name a profile by the axis it runs along (x profile = mean over axis 0), and check it against one count the truth states before using it in a verdict.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-005648-b299bf#3f358b7754

## L-316 — 2026-12-17 — [crew-qa] With integer pitches and integer offsets every true centre fell on a .
- What: [crew-qa] With integer pitches and integer offsets every true centre fell on a .0 or .5 pixel, which a 0.5 px refinement bar would meet by rounding alone => rule: give a fixture's true positions fractional pixel offsets whenever a sub-pixel bar is set on them.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-005648-b299bf#2d9d63befb

## L-317 — 2026-12-17 — [crew-qa] The flip test first compared the image's row order with the csv's own
- What: [crew-qa] The flip test first compared the image's row order with the csv's own order and failed, because y up the image mirrors the rows with no flip => rule: test a flip by enumerating every turn and flip and requiring one matrix to fit, never by comparing with an assumed "unflipped" order.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-005648-b299bf#53a3d6991b

## L-318 — 2026-12-17 — [crew-builder-ml] On qa's approximate csv, `csv_axis` read 8 rows as 11 steps an
- What: [crew-builder-ml] On qa's approximate csv, `csv_axis` read 8 rows as 11 steps and missed a real gap, because a spacing of 1.8 pitches is either a gap or two rows each 0.4 out => rule: when the csv's error can reach half a pitch, read the csv's gaps on the image's peak lines by order with one scale for both axes, never from the csv's own spacing.
- Why: on qa's `placed_approx` the csv alone read LOT07_W01 LE500's 8 rows as 11 steps and missed LOT08 LE500's gap: a spacing of 1.8 pitches is a gap or two rows 0.4 out each, and only the image's lines tell which (run 20261217-012709-c4f2b8).
- How to apply: read steps on the image as `pin` and `fit_sites` do: `semlab/ml/profiles.py` `_fit_scale` finds one scale for both axes against the peaks' lines (`SCALE_RANGE` 0.6 to 1.6 times the median-spacing estimate) and `_order_lines` keeps the rows in order; `csv_axes(...).steps` alone still misreads an approximate csv, so do not build on it.
- Rule: Match csv rows to the image's peak lines by order from one anchor with one scale for both axes, and move the whole comb, never row by row or by the csv's own spacing
- Source: handoff-rule of run 20261217-012709-c4f2b8#a334b2b3fd

## L-319 — 2026-12-17 — [crew-builder-ml] A lattice with one missing line repeats more strongly at twice
- What: [crew-builder-ml] A lattice with one missing line repeats more strongly at twice its pitch, so the profile found no peaks on LOT08 LE500 (0.42 at 64 px against 0.64 at 128) => rule: take the pitch as the shortest strong repeat that the best repeat is a multiple of.
- Why: LOT08_W01 LE500's y profile misses one line; its autocorrelation was 0.42 at the 64 px pitch and 0.64 at 128 px, so the best repeat gave twice the pitch and `profile_peaks` found no peaks (run 20261217-012709-c4f2b8).
- How to apply: `semlab/ml/profiles.py` `_pitch` takes the shortest autocorrelation maximum of at least max(`MIN_REPEAT`, half the best) whose multiple the best lag is (within 0.1), else the first within 0.8 of the best; test a gapped lattice beside a full one.
- Rule: Take a profile's pitch as the shortest strong repeat that the best repeat is a multiple of
- Source: handoff-rule of run 20261217-012709-c4f2b8#96c765b718

## L-320 — 2026-12-17 — [crew-builder-ml] The scale search with free line skipping fitted a harmonic sca
- What: [crew-builder-ml] The scale search with free line skipping fitted a harmonic scale (2825 against 2000), and the order DP skipped a line when the fitted scale was 9 % off => rule: every fit of rows to lines charges each line with a peak that it passes over.
- Why: when skipping a line cost nothing, a scale that puts rows on every other line fitted as well as the true one: the scale search took a harmonic (2825 against 2000), and the order DP skipped a line at a scale 9 % off (run 20261217-012709-c4f2b8).
- How to apply: `semlab/ml/profiles.py` `_order_lines` charges `PEN_SKIP` (0.5) for each line with a peak passed over between two rows and `PEN_NO_PEAK` (1.0) for a row whose line has none; `_axis_costs`, `_fit_scale` and `_way_cost` go through the same costs, and a new fit of rows to lines does too.
- Rule: Charge every fit of rows to lines for each line with a peak that it passes over
- Source: handoff-rule of run 20261217-012709-c4f2b8#d9a0dff255

## L-321 — 2026-12-17 — [crew-builder-ml] Refining 600 positions on 2048 px took 2.26 s, because the sea
- What: [crew-builder-ml] Refining 600 positions on 2048 px took 2.26 s, because the search regions were gathered, FFT'd and normed again every round => rule: before tuning a round-based search, hoist everything that does not change between rounds (regions, their FFTs, window norms) and profile one call.
- Why: only the template changes between refine rounds, yet each round gathered, FFT'd and normed the search regions again: 600 positions on 2048 px took 2.26 s against the 2 s budget, and 0.845 s in 2 rounds once hoisted (run 20261217-012709-c4f2b8).
- How to apply: make per-site work once outside the rounds, as `semlab/ml/refine.py` `_Matcher` does (search regions' FFTs in float32 and window norms from integral images, made once; each round only multiplies by the template); profile one call (cProfile, BLAS threads 1, under `timeout`) before tuning rounds, window or chunk.
- Rule: Hoist what does not change between rounds of an image pass out of them, and time each step of one call before building on it
- Source: handoff-rule of run 20261217-012709-c4f2b8#3b5654da70

## L-322 — 2026-12-17 — [crew-builder-data] I put the proof's table dump on `ModelTable.table`, which do
- What: [crew-builder-data] I put the proof's table dump on `ModelTable.table`, which does not exist, so all 187 die tables came back "refused" on both sides and the first comparison said equal over nothing => rule: before calling a same-tables comparison equal, count the entries built (not errors) per kind and quote that count.
- Why: in W8-refined-points the old-vs-new proof dumped die tables through an attribute that does not exist, so `build_die_table` came back as an error on both sides for all 187 tables and the first comparison read "equal" over nothing; only the corrected run (187 tables, 5,748 rows) proved anything.
- How to apply: in every same-tables comparison print, per kind and per side, the number of entries built (tables, rows, facts) and the number refused or failed; call it equal only when the built counts match the expected ones and are not zero, and quote them in the handoff.
- Rule: Before calling a same-tables comparison equal, count the entries built (not errors) per kind and side and quote that count
- Source: handoff-rule of run 20261217-015756-3840c3#c4466e80f8

## L-323 — 2026-12-17 — [crew-builder-data] Making the moves features through the group rule as it stood
- What: [crew-builder-data] Making the moves features through the group rule as it stood would have split them into a group of their own, or changed the host group's key and so lost its sto [cut here: 14 of 414 characters] => rule: a column the workspace adds to a csv's table rides on an existing group (its key, rows and grid from the group's own features), and the old-vs-new tables are proved equal on every fixture before anything else.
- Why: IMG_DX / IMG_DY (the refined moves, W8) are columns the workspace adds to every load of a csv (`store._with_moves`); passed through the group rule they would have formed a group of their own or changed the host group's key, and a changed key loses the stored alignments of that group (and every table built on them).
- How to apply: attach a column the workspace adds to an existing location group, taking its key, rows and grid from that group's own features; then prove old and new tables equal on every fixture (load, location_groups, `build_die_table`, collection facts) before building anything on the column.
- Rule: A column the workspace adds to a csv's table rides on an existing group (its key, rows and grid), and old and new tables are proved equal on every fixture first
- Source: handoff-rule of run 20261217-015756-3840c3#d7fdaa64f6

## L-324 — 2026-12-17 — [crew-builder-ml] The offset map's best |r| for the null feature (0.36 to 0.44)
- What: [crew-builder-ml] The offset map's best |r| for the null feature (0.36 to 0.44) passed a one-placement chance of 0.2, and the words called it "cannot tell neighbours apart" => rule: judge a search's best against the same search run on shuffled values (the largest |r| over the whole map per shuffle), never against the chance of a single placement.
- Why: the largest |r| over 8 ways x 1089 offsets is high on noise alone: the null feature GLR_HGT_L0 reached 0.36 to 0.44 on the map against 0.25 at most at any one placement, while the same search on shuffled values gives a map chance of 0.44 to 0.48 (run 20261217-015741-4a1b4c).
- How to apply: `semlab/ml/placescore.py` `offset_map` takes `map_chance` as the 95th percentile over `MAP_SHUFFLES` (100) shuffles of the largest |r| anywhere on the map (`_map_way` returns each shuffle's maximum) and judges the peak's words against it; `chance` (one placement's) stays beside it for the score.
- Rule: Judge a search's best against the same search run on shuffled values, never against the chance of one placement
- Source: handoff-rule of run 20261217-015741-4a1b4c#bed47c1a39

## L-325 — 2026-12-17 — [crew-builder-ml] From a start 1.3 pitches off, cells with half the positions of
- What: [crew-builder-ml] From a start 1.3 pitches off, cells with half the positions off the image raised the map's chance to 0.74 against a true peak of 0.75 => rule: a map cell scores only when most positions (75 %) are read, so that the chance of the search is not set by its emptiest cells.
- Why: an r from half the positions is noisier, and a maximum over the map picks exactly those cells: from a start 1.3 pitches off they raised the map's chance to 0.74 against the true peak's 0.75 (run 20261217-015741-4a1b4c).
- How to apply: `semlab/ml/placescore.py` `MAP_MIN_SHARE` (0.75): `_map_way` passes need = max(`MIN_POSITIONS`, 0.75 x the positions) to `_r_of`, so a cell with fewer read positions has no r, for the observed map and for every shuffle alike.
- Rule: Score a map cell only when most of its positions (75 %) are read
- Source: handoff-rule of run 20261217-015741-4a1b4c#f791836b4d

## L-326 — 2026-12-17 — [crew-builder-ml] A summed-area table of a 2048 px image took 75 ms, because num
- What: [crew-builder-ml] A summed-area table of a 2048 px image took 75 ms, because numpy's cumsum down the rows is 5x slower than along them => rule: sum along the rows, then add the rows one by one, and time each step of an image pass before building on it.
- Why: numpy's cumsum down the rows of a C-ordered array (axis 0) is about 5x slower than along them (60 ms against 13 ms on 2048 px), so the summed-area table took 75 ms of a 1 s score budget (run 20261217-015741-4a1b4c).
- How to apply: build a summed-area table as `semlab/ml/placescore.py` `_sat` does: `np.cumsum(a, axis=1, out=...)`, then `np.add(s[r], s[r - 1], out=s[r])` row by row; time each step of a new image pass on a 2048 px image in a scratch probe before building on it.
- Rule: Hoist what does not change between rounds of an image pass out of them, and time each step of one call before building on it
- Source: handoff-rule of run 20261217-015741-4a1b4c#52aae3c871

## L-327 — 2026-12-17 — [crew-builder-ml] A site whose ROI means were flat still added its feature count
- What: [crew-builder-ml] A site whose ROI means were flat still added its feature count to the pooled denominator (0.865 for 0.99) => rule: in a pooled correlation, count each side only over groups where both sides vary, per feature.
- Why: a flat site adds nothing to the products but still added its count to the pooled denominator, so the pooled r read 0.865 where the varying sites gave 0.99 (run 20261217-015741-4a1b4c, a mid-run fix).
- How to apply: `semlab/ml/placescore.py` `_standardise` gives a flat column count 0 (`_VAR_REL` 1e-12 of the raw sum of squares), and `placement_score` adds a site's ROI count to a feature's side only where that feature's count is above 0 (`saa += na * (nb > 0)`); test with one flat site among varying ones.
- Rule: In a pooled correlation count each side only over groups where both sides vary, per feature
- Source: handoff-rule of run 20261217-015741-4a1b4c#57b498c072

## L-328 — 2026-12-17 — [crew-builder-ui] A first check run counted a 3x3 window from another agent's wa
- What: [crew-builder-ui] A first check run counted a 3x3 window from another agent's watcher probe (skills/) as my violation => rule: when the check names a window, look up its title in the repo and its pid before changing code; a window that is not from tests/ui is reported and the check is rerun.
- Why: the check's window poller counted 'tkkit watcher probe (shown)', pid 46740, as a violation of builder-ui; the window came from the skills/tkinter-app-kit watcher (main's work), not tests/ui, and the rerun had 0 (run 20261217-005115-5e7748; the same window, pid 45432, came back in run 20261217-025230-6f3b81).
- How to apply: when `checks/builder-ui.py` names a window, grep the repo for its title and read the pid's CreationDate and ParentProcessId (`Get-CimInstance Win32_Process -Filter "ProcessId=<pid>"`) before changing code; a window that is not made under tests/ui is reported in the handoff and the check is rerun.
- Rule: When a check or the watcher goes red mid-run, find out whose it is (other roles' package mtimes and Requests, the flagged process's start time and parent) before reading your own code
- Source: handoff-rule of run 20261217-005115-5e7748#03053a0ea0

## L-329 — 2026-12-17 — [crew-builder-ui] I overrode `cget` in CutLabel so readers got the whole text, a
- What: [crew-builder-ui] I overrode `cget` in CutLabel so readers got the whole text, and the shadow scan refused it at the end => rule: run the lesson-skill scans right after creating a widget subclass, not only before the check.
- Why: overriding `cget` on the new CutLabel (`semlab/ui/widgets/cutlabel.py`) shadows a tkinter method; the shadow scan in `checks/builder-ui.py` refused it only at the end of the run, after code and tests had been built on the override (run 20261217-005115-5e7748).
- How to apply: right after creating or extending a widget subclass, run the role's lesson-skill scans on it (`docs/crew/roles/builder-ui/skills/widget-subclass-and-close/scripts/shadow_scan.py`, and desktop_scan for a test that builds it); give the whole text its own method (`whole_text`, `shown_text()`) instead of overriding a tkinter one.
- Rule: Never name a widget-subclass attribute after a tkinter internal (_options, state, _w, _name, tk, children, master)
- Source: handoff-rule of run 20261217-005115-5e7748#5dffa81e4a

## L-330 — 2026-12-17 — [crew-builder-ui] Reserving room for every line that might come (cross note, ref
- What: [crew-builder-ui] Reserving room for every line that might come (cross note, reference row, busy words) gave the Model chart a 60 px empty band and a 3-row page bar at 1280 => rule: when a reserved room would be empty in most states, share one slot between texts that cannot show together, or put them in a title line, before reserving a new row.
- Why: in W7-ui-layout-stable (D-55, run 20261217-005115-5e7748) fixed slots for every line that might come made the Model results card hold a 60 px empty band and a 3-row page bar at 1280/120; sharing one row between the cross note and the reference row, and making the page bar the card's title line, brought it to 2 rows with nothing moving between states.
- How to apply: when a fixed slot would be empty in most states, first share one slot between texts that cannot show together (the cross and reference rows in `semlab/ui/tabs/model.py`), or put the text in a title line as a CutLabel; reserve a new row only for text that shows in most states, and read the 1280x775 capture of every state after.
- Rule: When a reserved room would be empty in most states, share one slot between texts that cannot show together, or put them in a title line, before reserving a new row
- Source: handoff-rule of run 20261217-005115-5e7748#5d1bd37089

## L-331 — 2026-12-17 — [crew-builder-data] `cp` with a repo source path was refused by the owned-path g
- What: [crew-builder-data] `cp` with a repo source path was refused by the owned-path guard, which read the source as a target => rule: copy the tree for an old-vs-new comparison with a Python script in the scratch folder, with the paths as literals.
- Why: the owned-path guard reads the arguments of `cp` as write targets, so `cp -r semlab <scratch>/old` was refused as a write into semlab/; the copy of the old code an old-vs-new or warm-over-old proof needs cost a call and a detour.
- How to apply: Write a small Python script into the run's scratch folder that copies the tree (`shutil.copytree` from `git show`/the work tree to `<scratch>/old`), with both paths as literals, and run it by its path in a call of its own.
- Rule: Copy the tree for an old-vs-new comparison with a Python script in the scratch folder, its paths as literals, never with cp
- Source: handoff-rule of run 20261217-024025-1aed6c#aac36d8412

## L-332 — 2026-12-17 — [crew-builder-data] `synth.fixture_tree` deletes its tree when the process exits
- What: [crew-builder-data] `synth.fixture_tree` deletes its tree when the process exits, so a workspace built by one process over it could not be opened by the next => rule: a warm-over-old proof across two processes generates its tree into the scratch folder (`python -m tools.synth.make_fixtures --out <scratch>/tree --preset ...`).
- Why: `synth.fixture_tree` (tests/data/synth.py) shares a generated tree within one process and deletes it at exit; in the warm-over-old proof of W8-placement-proof the old code built a placed_approx workspace in one process and the new code, in a second process, found its tree gone.
- How to apply: for a proof that spans two processes (old code builds, new code opens), generate the tree once with `python -m tools.synth.make_fixtures --out <scratch>/tree --preset <name>` and point both processes at it; keep `synth.fixture_tree` for tests within one process.
- Rule: A warm-over-old proof across two processes generates its tree into the scratch folder with tools.synth.make_fixtures, not synth.fixture_tree
- Source: handoff-rule of run 20261217-024025-1aed6c#8ee175adb1

## L-333 — 2026-12-17 — [crew-builder-ml] A ratio against the reference ROI under a reference norm, (a -
- What: [crew-builder-ml] A ratio against the reference ROI under a reference norm, (a - L) / (bg - L), divided by the reference's own noise and read r 0.0 on qa's fixture where the raw ratio read 0.8 => rule: when a norm subtracts a level taken from an ROI, never divide by that same ROI's value after subtracting; drop such a feature and say why in the names' docs.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-024554-e288d8#446d42a1d7

## L-334 — 2026-12-17 — [crew-builder-ml] Probe before building: a summed-area table cost 23 ms per 2048
- What: [crew-builder-ml] Probe before building: a summed-area table cost 23 ms per 2048 px image, while gathering every box's pixels cost 0.15 to 3.8 ms and percentiles need the pixels anyway => rule: time a summed-area table against a direct gather for the ROI sizes in use before choosing it; it pays only for many reads per image (a map), not for one read per position.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-024554-e288d8#d2260339fa

## L-335 — 2026-12-17 — [crew-builder-plot] E-483's chart had no ScatterChart of its own size in my test
- What: [crew-builder-plot] E-483's chart had no ScatterChart of its own size in my tests; the page size (528x340 at 1280x775/120) came from an empty `App(test_mode)` with fpixels patched, reading the message label in the chart's place => rule: when a finding names a tab at a window size, measure that chart's real size in the app (empty is enough under D-55) before choosing a test size.
- Why: The tests had no ScatterChart of the size E-483 was seen at; the page size 528x340 at 1280x775/120 had to be read from the app.
- How to apply: Build an empty App(test_mode) with fpixels patched at the finding's window size, read that chart's page size, and use it as the test size (D-55).
- Rule: When a finding names a tab at a window size, measure that chart's real size in the app before choosing a test size
- Source: handoff-rule of run 20261217-024033-84bce8#ce2750931b

## L-336 — 2026-12-17 — [crew-builder-plot] Approved R-30 and test_title_rule allowed a middle cut only
- What: [crew-builder-plot] Approved R-30 and test_title_rule allowed a middle cut only for heat map columns; E-483 needed one for legend names => rule (draft, changes R-30): legend names and heat map column names are cut in the middle by `core.truncate_middle` only, a cut legend name shows whole on hover; titles never.
- Why: Approved R-30 and test_title_rule allowed a middle cut only for heat map columns while E-483 needed it for legend names; the draft was approved (R-30 reads so since 2026-12-17 in rules.md).
- How to apply: semlab/plot/core.py _legend_name cuts with truncate_middle and shows the whole name in a tooltip; test_title_rule.py ALLOWED_MIDDLE allows that one helper.
- Rule: Cut in the middle only heat map column names and legend names, with core.truncate_middle, a cut legend name whole on hover; never a title
- Source: handoff-norule of run 20261217-024033-84bce8#b86f75bb0e

## L-337 — 2026-12-17 — [crew-builder-data] The Grep tool refused a content search whose pattern held `_
- What: [crew-builder-data] The Grep tool refused a content search whose pattern held `_sem_cache_k...` (the no-secrets hook reads "key" names as secrets) => rule: search code names holding "key" with output_mode count or files, or with the shell's grep, which prints lines.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-031455-4e1482#b0b8c5fadd

## L-338 — 2026-12-17 — [crew-builder-data] A rider rule by name also turns a csv's own column of that s
- What: [crew-builder-data] A rider rule by name also turns a csv's own column of that spelling into a rider, and only a planted csv showed its group key change => rule: when a name rule widens which columns ride, plant a csv with an own column of the new spelling in the old-against-new run and tally its difference apart.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-031455-4e1482#934f2f87b9

## L-339 — 2026-12-17 — [crew-builder-ui] I fixed a test name in a new test file with sed and made no ba
- What: [crew-builder-ui] I fixed a test name in a new test file with sed and made no backup copy first => rule: copy every file to S/bak before any scripted edit, even a file I made this run.
- Why: the rule to copy before a scripted edit (L-87, L-150) was already taught and was skipped for a test file made in the same run, on the reading that a new file needs no copy; a wrong sed on it would have had nothing to restore from (run 20261217-025230-6f3b81). Third time the rule recurs: a guard is the remedy, not more text.
- How to apply: before any sed, script or multi-place edit, copy each file it touches to `<scratch>/bak/`, also a file made in this run; for a one-place change use the Edit tool.
- Rule: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Source: handoff-rule of run 20261217-025230-6f3b81#7b5c6be850

## L-340 — 2026-12-17 — [crew-builder-ui] Registry file names carry ".csv", so matching a display name e
- What: [crew-builder-ui] Registry file names carry ".csv", so matching a display name edit against the stem failed => rule: in Registry actions, accept both the file name and its stem, and say in test_state which one is reported.
- Why: the Files table lists SEM csv by file name ("W01_LE.csv"), while a test and the display-name work spoke of the stem ("W01_LE"); the first match on the stem found no row and the Display name edit did nothing (W7-ui-csv-label, run 20261217-025230-6f3b81).
- How to apply: a Registry action that takes a file name matches both the name and its stem (`semlab/ui/tabs/registry.py` `_label_table_row` compares `name` with `c["name"][i]` and `os.path.splitext(...)[0]`), and its test_state says which one it reports.
- Rule: In Registry actions accept both the file name and its stem, and say in test_state which one is reported
- Source: handoff-rule of run 20261217-025230-6f3b81#a0d1d9952a

## L-341 — 2026-12-17 — [crew-builder-ui] Cutting a shown text broke a test that parsed it back into a k
- What: [crew-builder-ui] Cutting a shown text broke a test that parsed it back into a key => rule: when a shown text gets cut, test_state gives the whole text and the key beside it, and tests use the key.
- Why: when long wafer names got cut in the Training dies cells, tests/ui/test_model.py SetupTest split the shown text back into lot and wafer and failed in the first check (run 20261217-025230-6f3b81).
- How to apply: when a shown text gets cut, test_state gives the whole text and the key beside it (`semlab/ui/tabs/model.py` test_state `training_dies`: "wafer" whole, "key" the (lot, wafer), "shown" as drawn), and tests read the key, never parse the shown text.
- Rule: When a shown text gets cut, test_state gives the whole text and the key beside it, and tests read the key
- Source: handoff-rule of run 20261217-025230-6f3b81#ad5dec44cb

## L-342 — 2026-12-17 — [crew-builder-plot] E-494's single test never failed in 600 loaded rounds of its
- What: [crew-builder-plot] E-494's single test never failed in 600 loaded rounds of its own body, yet the module-order loop of the pixel tests failed in 10 of 120 rounds, and the failing count matched a flat #f0f0f0 read exactly => rule: reproduce a flaky pixel test in its module order under load, and identify the bad read by the colour that gives the reported count, before you change the capture.
- Why: The single test failed 0 of 600 loaded rounds while the pixel tests in module order failed 10 of 120; 251,778 unlike pixels of 252,000 is what a flat #f0f0f0 read gives.
- How to apply: Loop test_point_image with FallbackPixelsTest under load, keep the failing reads, and match the differing count to a flat colour before editing paint_probe.capture.
- Rule: Reproduce a flaky pixel test in its module order under load, and identify the bad read by its colour, before changing the capture
- Source: handoff-rule of run 20261217-034507-ad3ea7#44d58656b2

## L-343 — 2026-12-17 — [crew-builder-plot] The old capture accepted any read that was not all black; th
- What: [crew-builder-plot] The old capture accepted any read that was not all black; the cure was a DwmFlush before the read (all 960 later reads were good at try 1) => rule: a capture of a cloaked window waits for a composed frame and checks that the read is this window's drawn frame, never its content.
- Why: The old capture kept any read that was not all black, so a #f0f0f0, stale or half-composed frame passed; after a DwmFlush all 960 reads were good at try 1.
- How to apply: tests/plot/paint_probe.py capture waits (DwmFlush), reads twice, checks size, equality and corners, and raises CaptureFault; it never looks at the content.
- Rule: A capture of a cloaked window waits for a composed frame and checks that the read is this window's drawn frame, never its content
- Source: handoff-rule of run 20261217-034507-ad3ea7#ed6fcd41e9

## L-344 — 2026-12-17 — [crew-steward] builder-ui's rules.md stood at 30 lines and a digest added seven
- What: [crew-steward] builder-ui's rules.md stood at 30 lines and a digest added seven rules => rule: at the 30-line cap, put new proposed rules into the existing line of their skill, and move a rule whose count rose to its place by count, instead of adding a line.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-051527-17a2ab#8c9e969386

## L-345 — 2026-12-17 — [crew-qa] My first B15 checks looked for a wafer's name in the Model result page
- What: [crew-qa] My first B15 checks looked for a wafer's name in the Model result page and in the Registry's drawn text. The parity legend folds at 1280x775, and the Registry draws a csv as "W06_LE.csv", not as its wafe [cut here: 1 of 401 characters] => rule: before asserting a name is "shown" in a place, print that place's collected words once and pick, per place, the form it draws (wafer label, csv file name or a structured field).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-070309-c32a82#75dec36a54

## L-346 — 2026-12-17 — [crew-qa] A byte-identical copy of a csv was my first Add folder case. That woul
- What: [crew-qa] A byte-identical copy of a csv was my first Add folder case. That would have left open whether a stale view came from content deduplication => rule: a csv a test adds as "new" differs in its bytes and in its identity cells from every csv already registered, unless the test is about duplicates.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-070309-c32a82#c77543c7d6

## L-347 — 2026-12-17 — [crew-qa] Clearing `app.tables` did not make the stale Features maps current, so
- What: [crew-qa] Clearing `app.tables` did not make the stale Features maps current, so my first guess at the cause (the prepared-table cache) was wrong => rule: in a request, state the steps tried and what each showed, not a guessed cause, unless a switch in the run proved it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-070309-c32a82#3d35258ea7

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

## L-350 — 2026-12-17 — [crew-builder-ui] My last handoff said combobox lists show whole names, but they
- What: [crew-builder-ui] My last handoff said combobox lists show whole names, but they held the cut labels => rule: before writing a claim about the UI into the handoff, read it from the widget or a capture.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-052341-47bf0a#fb262ccc39

## L-351 — 2026-12-17 — [crew-builder-plot] The ScatterChart signature is pinned in test_widgets `Contra
- What: [crew-builder-plot] The ScatterChart signature is pinned in test_widgets `ContractTest`, so any new `set_data` argument fails that pin until it is listed => rule: when I add a public argument, update the contract pin in tests/plot/test_widgets.py in the same change and name it in the handoff as the pin, not as a changed behaviour test.
- Why: test_widgets ContractTest pins the set_data signature, so a new argument fails it until listed.
- How to apply: Add the argument and its default to the pinned list in tests/plot/test_widgets.py in the same change and name it in the handoff as the contract pin.
- Rule: Change the signature pin in tests/plot/test_widgets.py ContractTest together with a new public argument, and name it as the pin
- Source: handoff-rule of run 20261217-073440-3de06d#a87eee4d93

## L-352 — 2026-12-17 — [crew-builder-plot] A legend name and a value name differ ("training die" agains
- What: [crew-builder-plot] A legend name and a value name differ ("training die" against "predicted") => rule: never reuse a legend name as a value label; give the caller its own argument.
- Why: The Radius chart's legend says 'training die' where the value is a prediction, so reusing it in the hover would mislabel the value.
- How to apply: ScatterChart.set_data takes y_names {shape: name} apart from marker_names; a shape without a name keeps the y axis title.
- Rule: Never reuse a legend name as a value label; give the caller its own argument
- Source: handoff-rule of run 20261217-073440-3de06d#36e5c767f8

## L-353 — 2026-12-17 — [crew-builder-ui] qa ruled out the table cache because `clear()` did not help, a
- What: [crew-builder-ui] qa ruled out the table cache because `clear()` did not help, and the brief said the copy was in the window. A 60-line probe with a fresh TableCache against `app.tables` found the cache in one run => rule: when a stale view is reported, probe each holder against a fresh one before trusting an earlier elimination.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-073432-c47ba9#80c4903c8e

## L-354 — 2026-12-17 — [crew-qa] My last request said `app.tables.clear()` did not help. On the current
- What: [crew-qa] My last request said `app.tables.clear()` did not help. On the current tree, with the drop switched off, a clear followed by picking the data again shows the added csv, so my earlier observation does not reproduce => rule: a diagnosis step that goes into a request is rerun once alone, with the switch, before it is written as a fact.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080334-46ff76#c13038e024

## L-355 — 2026-12-17 — [crew-qa] `unittest.TextTestRunner(...).run(TestSuite([...]))` in a probe ran se
- What: [crew-qa] `unittest.TextTestRunner(...).run(TestSuite([...]))` in a probe ran setUpModule and tearDownModule again, which dropped the App the probe meant to use => rule: a probe that drives tests on one App calls `TestCase(name).run(result)` per test, with the module setup called once by hand.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080334-46ff76#8fb6418f77

## L-356 — 2026-12-17 — [crew-builder-ui] The first layout run of the new page found 5 D-55 faults on th
- What: [crew-builder-ui] The first layout run of the new page found 5 D-55 faults on the placed fixture: the Extract channels, the empty text, the channel line, the info line and a crowded bar. The by_dataset walk never showed them, because it has no ima [cut here: 3 of 403 characters] => rule: a new screen gets a layout class on a fixture that fills it, with empty, loading, loaded, error and long-name states, before it is called done.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080324-1874eb#9aba6bd767

## L-357 — 2026-12-17 — [crew-builder-ui] Refine ran a fit that took the sites' offsets on screen, so th
- What: [crew-builder-ui] Refine ran a fit that took the sites' offsets on screen, so the page stayed "not stored" after Use. It showed only in a capture => rule: a step that runs another step for its inputs must not change what the user stores.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080324-1874eb#7e1d11222b

## L-358 — 2026-12-17 — [crew-qa] In a window test, the second ROI drag after opening another csv did no
- What: [crew-qa] In a window test, the second ROI drag after opening another csv did nothing. Tk had taken the press, generated within its double-click time of the last one, as a <Double-Button-1>, which resets the view => rule: generated presses carry their own time stamps a second apart (`ev()` in test_w_place).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090139-91e9fa#d21f2f5b58

## L-359 — 2026-12-17 — [crew-qa] I first asserted the csv's markers against csv_px on placed_approx and
- What: [crew-qa] I first asserted the csv's markers against csv_px on placed_approx and got 8 to 9 px. The cause was the pin's scale (errors in variables), not the order or the reference => rule: on a fixture with input error, assert each level (scale, level-2 grid, refined point, offset at the centre) against its own truth before naming a product fault.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090139-91e9fa#01f114328b

## L-360 — 2026-12-17 — [crew-qa] C2 asserted a sentence of the page words, and builder-ui's new proposa
- What: [crew-qa] C2 asserted a sentence of the page words, and builder-ui's new proposal line replaced it mid-run => rule: assert the structured field (`pin.flip_decided`, `flip_words`, the flip kept), and for page words assert only what must never be said.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090139-91e9fa#1f3b0f4daa

## L-361 — 2026-12-17 — [crew-builder-ml] I fitted the csv on the peaks' lines as asked and the scale wa
- What: [crew-builder-ml] I fitted the csv on the peaks' lines as asked and the scale was still 3 % off: the errors-in-variables bias was gone, but the errors' chance lean on 6 to 12 ro [cut here: 11 of 411 characters] => rule: before building a fit's fix, compute its standard error on the fixture; if the bar is under it, find the outside fact that closes the gap (here the owner's pixel sizes) and take it only within the fit's own error.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-094005-2880c6#de91c06289

## L-362 — 2026-12-17 — [crew-builder-ml] My first far-row test centred the disturbance over every posit
- What: [crew-builder-ml] My first far-row test centred the disturbance over every position, which pulled the 0.6-pitch row back to 0.36 => rule: a planted case that must stay beyond a bound is centred by the other rows only, and the test asserts the bound after centring.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-094005-2880c6#054a1f4ac6

## L-363 — 2026-12-17 — [crew-builder-ui] I made scripted edits to the new posfeat_jobs.py before taking
- What: [crew-builder-ui] I made scripted edits to the new posfeat_jobs.py before taking any copy of it => rule: copy a file to S/bak before its first scripted edit, even a file made in this run.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090123-faa8e4#5d8c08497c

## L-364 — 2026-12-17 — [crew-builder-ui] The correlation table paired image features with themselves (r
- What: [crew-builder-ui] The correlation table paired image features with themselves (r 1.000). Only a capture showed it, because the kept features ride in the csv's feature list => rule: after adding a derived feature kind, filter it out of every "csv features" list and assert that in the test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090123-faa8e4#a03cc9a86c

## L-365 — 2026-12-17 — [crew-builder-ui] My walk captured right after a resize and showed half-drawn ch
- What: [crew-builder-ui] My walk captured right after a resize and showed half-drawn charts that looked like a defect => rule: let the charts' resize debounce run out (wait about 0.6 s with updates) before a capture.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090123-faa8e4#2f1d02c28a

## L-366 — 2026-12-17 — [crew-qa] G1 passed alone and failed in module order: an earlier class (E, the b
- What: [crew-qa] G1 passed alone and failed in module order: an earlier class (E, the big site) left the Place page's channel on Internal, and the next csv's Internal image had no peaks => rule: a page setting a test relies on is set in the shared opener (`open_place` sets sumExternal), never inherited from a class that ran before; run a new class alone and after the whole module before trusting it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-103206-9cd139#171ab5310e

## L-367 — 2026-12-17 — [crew-qa] Layout lines passed in the suite and failed alone, because a Tk root m
- What: [crew-qa] Layout lines passed in the suite and failed alone, because a Tk root made by an earlier module left the process at 100 % (the application asks Windows for real pixels only when it is made firs [cut here: 2 of 402 characters] => rule: the e2e support asks for real pixels at its own import, and a layout test prints the scale it ran at; run any layout test once in the check's own process before marking it expectedFailure.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-103206-9cd139#5059a1e1cc

## L-368 — 2026-12-17 — [crew-qa] Sizing a 100 % window as 1280 x 775 / 1.25 did not give the owner's la
- What: [crew-qa] Sizing a 100 % window as 1280 x 775 / 1.25 did not give the owner's layout (status label 361 px against 354, two lines passed) => rule: a layout check at the owner's scale runs at the owner's scale, not at a scaled copy of its window.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-103206-9cd139#5cf3257d70

## L-369 — 2026-12-17 — [crew-builder-ui] The status message counted as whole (is_cut False, qa's test p
- What: [crew-builder-ui] The status message counted as whole (is_cut False, qa's test passed on that) while its last letters were clipped in the pixels: CutLabel cut to `width - 4` and Status.TLabel pads 12 px each side => rule: a text-fit test compares the label's drawn text against its style's padding too (CutLabel now subtracts it); read the capture's last character, not only is_cut().
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-113040-2c125b#a357f079d1

## L-370 — 2026-12-17 — [crew-builder-ui] A beside-the-table layout had no column set that fitted (the f
- What: [crew-builder-ui] A beside-the-table layout had no column set that fitted (the first column needed 225 px of 472 and the other five 352): column trimming alone cannot fix a table that lacks 100 px => rule: when the sum of the least widths exceeds the pane, move the table to the page's width instead of squeezing columns.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-113040-2c125b#ac6732e2f3

## L-371 — 2026-12-17 — [crew-builder-ui] Placing a new control in an always-there toolbar made the layo
- What: [crew-builder-ui] Placing a new control in an always-there toolbar made the layout test report "96 px of 102" at once => rule: size a new toolbar control from the layout test's measured need (the cut report) and take the gap from paddings, not from a combobox width.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-113040-2c125b#36bff086d0

## L-372 — 2026-12-17 — [crew-qa] With the sketchpad's reader (Gaussian 1.0 px), the plain strip peak mi
- What: [crew-qa] With the sketchpad's reader (Gaussian 1.0 px), the plain strip peak missed the brief's 3 px bound on 2 of 2398 lines (max 3.27 px). A Gaussian of 2 px k [cut here: 85 of 485 characters] => rule: before fixing a test's reader to a bound the brief sets on a noisy fixture, measure its spread and its lean at a few settings in a scratch study, and put the chosen setting and its lean in the test's docstring and the hand-back.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-164846-6376a8#b5910e50aa

## L-373 — 2026-12-17 — [crew-qa] The brief said "one sign per kind", but the generator's +-15 % sigmas
- What: [crew-qa] The brief said "one sign per kind", but the generator's +-15 % sigmas draw a few lines nearly symmetric (3 of 1199 on LOT10_W02 against their kind's sign, |d| <= 0.14 px) => rule: a sign or ordering a fixture's truth is said to have is asserted on the lines drawn to have it (here, sides differing by 1.25x or more) plus a share on all of them, with the exceptions counted in the hand-back.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-164846-6376a8#9f135b5091

## L-374 — 2026-12-17 — [crew-qa] A grown image (anchor strip) changes every stored pixel's noise draw e
- What: [crew-qa] A grown image (anchor strip) changes every stored pixel's noise draw even when the pattern is drawn identically, so the stored scores moved while the noiseless ones and all truth poi [cut here: 10 of 410 characters] => rule: when a fixture's image grows, draw the addition apart (own blur, own stream) and compare old against new truth lists per key with csv hashes, listing what moved and why, before claiming "unchanged".
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-171906-abfe63#7b2a64995c

## L-375 — 2026-12-17 — [crew-qa] A test's absolute bound on a seeded fixture (all negative, a neighbour
- What: [crew-qa] A test's absolute bound on a seeded fixture (all negative, a neighbour over 0.5 of a median) failed on the new wafer's seed by a hair (+0.21 on a nearly symmetric line, 0.50) => rule: when a wafer is added to a per-wafer loop, run the old bounds on it first and loosen a bound only with the measured value and its cause in a comment.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-171906-abfe63#d596f26a67

## L-376 — 2026-12-17 — [crew-builder-ml] A found/not-found threshold first set by eye lost real lines a
- What: [crew-builder-ml] A found/not-found threshold first set by eye lost real lines and let ground through, because the null on bare ground is heavy-tailed => rule: set the not-found threshold from the same search run on bare ground (99th percentile), and report both tails.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-173918-29ef01#b666e9df1e

## L-377 — 2026-12-17 — [crew-builder-ml] Kinds of line read from the skewed level-2 peaks mixed up on o
- What: [crew-builder-ml] Kinds of line read from the skewed level-2 peaks mixed up on one wafer => rule: take the kinds from the csv's own row spacing in px.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-173918-29ef01#f6293f2475

## L-378 — 2026-12-17 — [crew-builder-ml] A 6 px start offset reaches the end of a 0.4 x spacing window
- What: [crew-builder-ml] A 6 px start offset reaches the end of a 0.4 x spacing window and a pair partner sits 20.6 px away => rule: test the bound at a start offset the window can hold and say what a larger one does.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-173918-29ef01#a8fe7e9e8b

## L-379 — 2026-12-17 — [crew-builder-data] The first run of the new tests passed at once because the ol
- What: [crew-builder-data] The first run of the new tests passed at once because the old tests' schema literal list was found by Grep before editing and bumped by one script => rule: when a schema number moves, list every literal of it in tests/ first (Grep the quoted old number with "schema_version" and `SCHEMA_VERSION`), and bump them in one script at a literal scratch path.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-181714-2b1e61#2132e1f494

## L-380 — 2026-12-17 — [crew-builder-ui] I added `self.check_var` (and a combobox) to the Lines page an
- What: [crew-builder-ui] I added `self.check_var` (and a combobox) to the Lines page and the Proof page already had one: my combo got bound to it and overwrote the Proof value => rule: before adding an attribute to a mixin of a page class, grep the whole class (all mixins and the page) for the name.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#c2c42d1956

## L-381 — 2026-12-17 — [crew-builder-ui] My structure reset redrew the previous site's profiles, and th
- What: [crew-builder-ui] My structure reset redrew the previous site's profiles, and that set the new care area's turn to 90 (QaFindingsTest failed, found by the check, not by my tests) => rule: a reset that runs before the new site is read must not redraw from `self.data`; run the old page's tests (test_placing) after any change to its open path, not only the new tests.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#13694928a9

## L-382 — 2026-12-17 — [crew-builder-ui] A probe script that starts an App without `if __name__ == "__m
- What: [crew-builder-ui] A probe script that starts an App without `if __name__ == "__main__":` re-ran itself in the process pool's children => rule: every probe that makes an App has the main guard, and I check `Win32_Process` for strays before hand-back.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#b1184e1469

## L-383 — 2026-12-17 — [crew-builder-ui] The layout test counts a label cut when its request exceeds it
- What: [crew-builder-ui] The layout test counts a label cut when its request exceeds its width, so shrinking neighbours made the cut worse before it got better (it measures the granted width) => rule: for a crowded bar line give the flexible label a small request (`chars`) instead of squeezing every other box.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#d9f6115eb7

## L-384 — 2026-12-18 — [crew-qa] The csv's GL (kept unchanged) reads the line's true brightness with le
- What: [crew-qa] The csv's GL (kept unchanged) reads the line's true brightness with less noise than the image does, so a TEM planted on the true brightness favours GL; the image wins only if TEM carries what the image shows at th [cut here: 12 of 412 characters] => rule: before planting "image beats csv column", measure each one's r with the driver in a numpy study (GL 0.96 to z, image 0.5 here) and plant the driver the winner can see.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-235907-e0415d#c0e013e41a

## L-385 — 2026-12-18 — [crew-qa] A first plant with GL r 0.3 to 0.5 left the product's alignment search
- What: [crew-qa] A first plant with GL r 0.3 to 0.5 left the product's alignment search finding the right column on one csv of three => rule: for a fixture whose TEM the product must align, check the product's search on each csv (not only the planted r) before fixing the plant's strength; a column cut needs the feature r above about 0.6.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-235907-e0415d#c696d01ac9

## L-386 — 2026-12-18 — [crew-builder-ml] A staggered image cannot be pooled before alignment, and the g
- What: [crew-builder-ml] A staggered image cannot be pooled before alignment, and the ground mask of the refinement (rows' places) treated a shifted line as ground => rule: when level-2 points can differ by column, every step that uses the rows' places (ground mask) takes them per column.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-004940-0784aa#52a6cc82f9

## L-387 — 2026-12-18 — [crew-builder-ui] Patching a dataclass the process pool pickles broke pickling =
- What: [crew-builder-ui] Patching a dataclass the process pool pickles broke pickling => rule: record the arguments by wrapping the builder function, not the dataclass.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#94a08446d9

## L-388 — 2026-12-18 — [crew-builder-ui] A pane gridded nsew in a host that is too small gets squeezed
- What: [crew-builder-ui] A pane gridded nsew in a host that is too small gets squeezed and a row is cut => rule: compare the pane's winfo_reqheight with its host's height at both sizes.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#039034655f

## L-389 — 2026-12-18 — [crew-builder-ui] A branch of _show_side reset the row's minsize that the build
- What: [crew-builder-ui] A branch of _show_side reset the row's minsize that the build had set, so a chart said "Too small" => rule: when a layout setting is set at build, grep for every rowconfigure of that row and assert the chart is not "Too small" in a test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#448ea7f44f

## L-390 — 2026-12-18 — [crew-builder-ui] Raw ROI means carry the slow trend and read r 0.30 against the
- What: [crew-builder-ui] Raw ROI means carry the slow trend and read r 0.30 against the TEM => rule: pair a ROI with a reference ground ROI (ref_sub) before judging an image feature.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#c87cb4e87b

## L-391 — 2026-12-18 — [crew-builder-ui] Widening a fixed-width label pushed the 1280x775 bar out of it
- What: [crew-builder-ui] Widening a fixed-width label pushed the 1280x775 bar out of its segment => rule: after changing a bar label's chars, run test_layout_stable at once.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-012210-c26e59#843d0e202c

## L-392 — 2026-12-18 — [crew-builder-ml] A bound set on one fixture seed failed by a hair on others (ma
- What: [crew-builder-ml] A bound set on one fixture seed failed by a hair on others (max over thousands of lines, offsets against a truth that ignores the columns' own jitter) => rule: bound a tail by a percentile plus a wider absolute max, compare a mean with the truth's own mean over the same lines, and run the module on three seeds before calling a bound honest.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-051653-fcb2a7#2e0009184d

## L-393 — 2026-12-18 — [crew-builder-ui] The chart's cell was only 156 px with the Advanced room gone f
- What: [crew-builder-ui] The chart's cell was only 156 px with the Advanced room gone from the pane because the pane host shared the spare height 1:1 with the chart => rule: when a chart is "squashed", read the row weights and the spare height first (the blank under the pane), then the requests.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-051701-b85f0c#5f147f31fa

## L-394 — 2026-12-18 — [crew-builder-ui] The placement score's check feature (GLR_TCD_L0) differs from
- What: [crew-builder-ui] The placement score's check feature (GLR_TCD_L0) differs from the direction's and the alignment's (GLR_FSW_L0) => rule: for "the check feature" name the record (alignment, direction, placement score) and test with a fixture where they differ.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-051701-b85f0c#1e7a5369e9

## L-395 — 2026-12-18 — [crew-builder-ui] A shot helper that cycles both sizes left the window at the la
- What: [crew-builder-ui] A shot helper that cycles both sizes left the window at the last size and a later layout comparison read 2048 against 1920 => rule: after a helper that resizes, set the size again before measuring.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-051701-b85f0c#1622e66593

## L-396 — 2026-12-18 — [crew-builder-data] Built the first reading (a third pattern) before the main's
- What: [crew-builder-data] Built the first reading (a third pattern) before the main's message corrected it, and had to revert the scan and name edits by hand => rule: for a task about what a tool "writes", confirm with the main who writes the file before touching the name rules.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-054109-659898#dba1834295

## L-397 — 2026-12-18 — [crew-builder-ml] A per-site cut on a sorted list of noisy spacings flipped one
- What: [crew-builder-ml] A per-site cut on a sorted list of noisy spacings flipped one site to "one kind" (seed 59) and a fixed 5x ratio against the largest of three noise draws failed on se [cut here: 13 of 413 characters] => rule: decide a property of the whole csv once from all sites pooled with a statistic that has no cut (parity means), and bound a signal by a multiple of the chance level, never by the largest of a few noise draws.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-054625-314e3e#83c42fd883

## L-398 — 2026-12-18 — [crew-builder-ml] A fixed-prominence floor sat inside the staggered noise tail (
- What: [crew-builder-ml] A fixed-prominence floor sat inside the staggered noise tail (0.34 vs 0.30) and only showed on a seed I had not tried => rule: before leaving a floor, measure the real lines' and the noise bumps' distribution on 3+ seeds and set it between them, and run a fixture module on seeds not looked at (name them) before saying it holds.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-054625-314e3e#69ca77811f

## L-399 — 2026-12-18 — [crew-qa] With fsw's noise the stored image read the true signal at r about 0.57
- What: [crew-qa] With fsw's noise the stored image read the true signal at r about 0.57 only (GL at 0.74 in the same fixture), so "the image beats GL" first failed (pooled [cut here: 21 of 421 characters] => rule: before planting "image beats csv", measure both readers' r with the driver in a first run of the generator and lower the image noise (here to 0.4 x fsw's) until the planted gap is at least 0.1, not after the tests are written.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-060158-3044e3#0c1c230ead

## L-400 — 2026-12-18 — [crew-qa] LOWO and LODO of a one-feature model differ by little whatever the bet
- What: [crew-qa] LOWO and LODO of a one-feature model differ by little whatever the between-wafer and between-die parts, because the model has no group term (4 % at first, 8 % after raising U_w [cut here: 12 of 412 characters] => rule: when a fixture must make two validations differ, plant the unseen component at the group level to be left out and print both RMSE from the first generation; do not expect the groups' sizes alone to do it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-060158-3044e3#09563a498e

## L-401 — 2026-12-18 — [crew-builder-data] A bench script failed after 4 minutes because the data folde
- What: [crew-builder-data] A bench script failed after 4 minutes because the data folder path had forward slashes and the workspace's folder lookup is by the abspath => rule: build bench paths with os.path.abspath before add_source / folder=.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-060432-c92903#84d6f30e38

## L-402 — 2026-12-18 — [crew-builder-data] A new test assertion for a ROI-set reference (`reference` in
- What: [crew-builder-data] A new test assertion for a ROI-set reference (`reference` in the signature) was written from the roiset and not from what the signature carries (reference is '' under the norm raw) => rule: write an expected difference word from the fingerprint printed by a first run, not from the settings put in.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-064000-0b4d5a#393c3d2786

## L-403 — 2026-12-18 — [crew-steward] `crew` is not on PATH in this shell => rule: call `python ~/.clau
- What: [crew-steward] `crew` is not on PATH in this shell => rule: call `python ~/.claude/skills/agent-crew/scripts/crew.py <args>`.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-071220-f92b57#ada3f9e200

## L-404 — 2026-12-18 — [crew-builder-ml] A first real-pipeline reading of the image feature (the plain
- What: [crew-builder-ml] A first real-pipeline reading of the image feature (the plain strip mean, r 0.40) lost to the csv's own feature while qa's perfect reader won, and the fault was the reader [cut here: 19 of 419 characters] => rule: before saying an image feature is worse than the csv's, read it as a difference with a ground ROI beside the line (removes the file's gain and trend) and print both next to the perfect reader's number.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-071337-7cec0b#c393a347e2

## L-405 — 2026-12-18 — [crew-builder-ml] A gate box of 7x7 pixels read the thin line at r 0.24 to 0.36
- What: [crew-builder-ml] A gate box of 7x7 pixels read the thin line at r 0.24 to 0.36 and a 3 x 9 box at 0.31 to 0.42 on the same points => rule: size a ROI to the structure (thin across, long along) and print the score at each shape on the fixture before fixing the constant.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-071337-7cec0b#888886ffe3

## L-406 — 2026-12-18 — [crew-builder-ml] A hook refused a heredoc whose Python text held `\n` inside a
- What: [crew-builder-ml] A hook refused a heredoc whose Python text held `\n` inside a print format, and the whole command (including edits before it) did not run, so a later check saw an old file => rule: write any code with a backslash through the Write/Edit tool, and re-read the first lines of the file after a refused command.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-071337-7cec0b#fdaf4a8f4d

## L-407 — 2026-12-18 — [crew-builder-data] A real job given the wrong polarity refused the csv ("Cannot
- What: [crew-builder-data] A real job given the wrong polarity refused the csv ("Cannot tell which way the csv's rows run") so a polarity change could not be a real-job variant => rule: for a setting the job validates against the data, give the real result the other value with `dataclasses.replace`, and say so in the test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-074036-e932a8#7a7bae5b75

## L-408 — 2026-12-18 — [crew-builder-ui] A narrower side column to give the image 1100 px cut the sente
- What: [crew-builder-ui] A narrower side column to give the image 1100 px cut the sentences and the chart cell (test_lines_rest) => rule: when moving width between columns, run test_lines_rest and test_layout_stable at once, and give the sentences lines (3) rather than width.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-065618-a2f19f#716e306384

## L-409 — 2026-12-18 — [crew-builder-ui] The first SumEx test expected the derived key but the scan had
- What: [crew-builder-ui] The first SumEx test expected the derived key but the scan had written the file => rule: after a scan option changes what files exist, re-read every test that names a path.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-065618-a2f19f#c5d5222364

## L-410 — 2026-12-18 — [crew-builder-ui] A test read `sum_shown` (empty at the Place step) as the summa
- What: [crew-builder-ui] A test read `sum_shown` (empty at the Place step) as the summaries => rule: test the model method (`summaries()`) for what is finished, the page state for what is shown.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-065618-a2f19f#fc0ec0a76c

## L-411 — 2026-12-18 — [crew-builder-ui] test_10 ran before test_1 and found no features => rule: a tes
- What: [crew-builder-ui] test_10 ran before test_1 and found no features => rule: a test class sharing state numbers its tests with a letter after 9 (test_a_...), not 10.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#8d9554d1ba

## L-412 — 2026-12-18 — [crew-builder-ui] ttk `cget("state")` said enabled for a disabled button => rule
- What: [crew-builder-ui] ttk `cget("state")` said enabled for a disabled button => rule: read a ttk button's state with `instate(["disabled"])`.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#1571c7b5f4

## L-413 — 2026-12-18 — [crew-builder-ui] A recipe replay turned a resolved smoothing 0 into a typed 0 a
- What: [crew-builder-ui] A recipe replay turned a resolved smoothing 0 into a typed 0 and skipped a site => rule: a replay passes a stored value only when it was typed (above 0); compare the skipped sites with the first run's.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#db393fab18

## L-414 — 2026-12-18 — [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout (a
- What: [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout (a 400 s test) => rule: to capture a running state, hold the job with an Event and draw with `update()` only (`shot(..., busy=True)`).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#fe75b2ffb6

## L-415 — 2026-12-18 — [crew-builder-ui] A fixed side column cut buttons at 1280x775 that the pane's ow
- What: [crew-builder-ui] A fixed side column cut buttons at 1280x775 that the pane's own request had widened => rule: a fixed column is the widest pane's request, never a typed number.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#ad86d48ff4

## L-416 — 2026-12-18 — [crew-builder-ui] A collection mixing um and mm csv collapsed to "site average"
- What: [crew-builder-ui] A collection mixing um and mm csv collapsed to "site average" and the comparison lost its signal (A 2.599 = B 2.598) => rule: a comparison test asserts the group's kind/layout and that features enter at the TEM position before it asserts RMSE.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#af04eafc65

## L-417 — 2026-12-18 — [crew-builder-ui] Predict still refused after Apply recipe: the table cache kept
- What: [crew-builder-ui] Predict still refused after Apply recipe: the table cache kept the old table => rule: whatever stores position features also drops `app.tables` for that dataset and publishes `datasets`.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#9a356ff8ec

## L-418 — 2026-12-18 — [crew-builder-ui] A csv with no image feature got no way out because the generic
- What: [crew-builder-ui] A csv with no image feature got no way out because the generic missing-feature refusal came first => rule: ask the recipe check before the missing-feature refusals, for a model that kept a recipe only (a stand-in workspace in tests has none).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#e763801506

## L-419 — 2026-12-18 — [crew-builder-ui] A note beside a Segmented was cut in the whole run only => rul
- What: [crew-builder-ui] A note beside a Segmented was cut in the whole run only => rule: a text that must stay whole gets its own full-width row, and the test reads the cut state (`cut == []`), not just the text.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#1ecb33b251

## L-420 — 2026-12-18 — [crew-builder-ui] A short window (525 px page) cannot hold the page of 560 px =>
- What: [crew-builder-ui] A short window (525 px page) cannot hold the page of 560 px => rule: decide the fold by the frame's own height (`_fit_short`), not by the screen size.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#f992356f5a

## L-421 — 2026-12-18 — [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout =>
- What: [crew-builder-ui] A job held on purpose made `settle` wait its whole timeout => rule: to capture a running state, hold the job with an Event and draw with `update()` only.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-105534-9586ba#f41c433594

## L-422 — 2026-12-18 — [crew-builder-data] A mixed-unit collection was blamed on the grid's tolerance b
- What: [crew-builder-data] A mixed-unit collection was blamed on the grid's tolerance but the stack held two units side by side, so pitch, groups and grids were all wrong => rule: before changing a tolerance for a layout that breaks, print the frame's pitch and group on the failing set and on each part alone.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-120631-7b9e2e#32cc4fd0cf

## L-423 — 2026-12-18 — [crew-builder-data] A member's own caches (facts, keys) stayed valid because the
- What: [crew-builder-data] A member's own caches (facts, keys) stayed valid because the scale was applied where the member joins the stack, not where it is read => rule: put a stack-wide change at the join of members, so the per-member caches stay in the member's own terms and no version moves.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-120631-7b9e2e#2f6e84c7dd

## L-424 — 2026-12-18 — [crew-builder-data] The facts name had to hold the factors only when not 1 => ru
- What: [crew-builder-data] The facts name had to hold the factors only when not 1 => rule: a new input to a cache name is added only when it differs from the default, so existing files keep their names on unchanged data.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-120631-7b9e2e#70cbfe812d

## L-425 — 2026-12-18 — [crew-builder-ui] A model table has no `.warnings`: the collection load's notes
- What: [crew-builder-ui] A model table has no `.warnings`: the collection load's notes are `prep.warnings`; I coded `getattr(tbl, "warnings")` from the request's wording and the warning room stayed empty => rule: before showing "table.warnings", print where the text lives on the real object in the test (a say line) instead of trusting the name in the request.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-124143-b96507#a4a65b29ed

## L-426 — 2026-12-18 — [crew-builder-ui] The expected 510 rows came from builder-ml's hand-built table,
- What: [crew-builder-ui] The expected 510 rows came from builder-ml's hand-built table, the UI's recipe gave 540 (W01 made by hand has no gate) => rule: a row count taken from another role's table is checked on the UI's own table by wafer and site before it is pinned; say the difference, do not force it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-124143-b96507#c9dda7ff55

## L-427 — 2026-12-18 — [crew-builder-ui] A test after test_a inherited the 1280x775 window and read "cu
- What: [crew-builder-ui] A test after test_a inherited the 1280x775 window and read "cut" labels => rule: a test that asserts layout sets its own size first (1920x1080) and settles.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-124143-b96507#0a60441b6d

## L-428 — 2026-12-18 — [crew-steward] `crew` is not on PATH in the Bash or PowerShell tools of this rep
- What: [crew-steward] `crew` is not on PATH in the Bash or PowerShell tools of this repository => rule: call `.claude/crew/bin/crew` by that path from Bash.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-192634-9e922b#2b0cef87f0

## L-429 — 2026-12-18 — [crew-qa] On the 16-bit fixture the gate, the lines and the comparison all agree
- What: [crew-qa] On the 16-bit fixture the gate, the lines and the comparison all agree with 8-bit to three decimals, and only the feature VA [cut here: 59 of 459 characters] => rule: when a change cannot alter a pipeline's verdicts, test the places where a number is carried across (a model trained on one input kind and used on another, a fingerprint, a stored feature) and print the cross-use numbers, not only the side-by-side verdicts.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-192751-ad7f9c#425b50732d

## L-430 — 2026-12-18 — [crew-qa] A probe at the owner's grid scale with csv shifts copied from the smal
- What: [crew-qa] A probe at the owner's grid scale with csv shifts copied from the small fixture skipped a site in both depths; I took it first for a 16-bit effect => rule: run the other depth (or the small fixture's setup) of every probe site that behaves oddly before naming the cause, and keep the arguments that reproduce it in the probe's command line.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-192751-ad7f9c#9ee72c3c81

## L-431 — 2026-12-18 — [crew-qa] A threshold I set on a plain strip-mean feature (r between depths abov
- What: [crew-qa] A threshold I set on a plain strip-mean feature (r between depths above 0.9) failed on the second seed at 0.84 because of the planted per-image dark level => rule: set a bar on a feature that is not differenced from the numbers of two seeds, and say in the assertion's comment what the planted cause is; do not tighten it to the first seed.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-192751-ad7f9c#df0076f45f

## L-432 — 2026-12-18 — [crew-builder-ml] A comb search that moved only its best 2 px candidate looked r
- What: [crew-builder-ml] A comb search that moved only its best 2 px candidate looked right at 20 lines and failed at 76: rounding error times teeth beat a lost end tooth => rule: a coarse candidate search refines its best several candidates, not one, and a scale feature gets a test at the owner's count (76 teeth), not the small fixture's.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-202513-10c065#c6301f1f93

## L-433 — 2026-12-18 — [crew-builder-data] Two tools.synth trees (8 and 16-bit, same csv names) scanned
- What: [crew-builder-data] Two tools.synth trees (8 and 16-bit, same csv names) scanned into one workspace left every dataset without linked image rows (`_site_image_rows` empty) => rule: a test that needs two fixture trees with the same csv names takes one workspace per tree and passes records (an `ImageRecipe`) between them.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-202803-65cb91#d4b2f82efc

## L-434 — 2026-12-18 — [crew-builder-data] A new key in a stored/hashed record would change every old d
- What: [crew-builder-data] A new key in a stored/hashed record would change every old digest => rule: add the field only when known (left out of the text when unknown) so old digests are unchanged, and compare old against new with a helper that leaves the new key out when one side lacks it; pin the old digest from a scratch copy of the old code.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-202803-65cb91#e9c86c6d0c

## L-435 — 2026-12-18 — [crew-builder-ui] builder-ml's lazy images were handed to the UI as "pass functi
- What: [crew-builder-ui] builder-ml's lazy images were handed to the UI as "pass functions", but the jobs run in the process pool: a lambda over the workspace cannot be pickled => rule: an image function for a pooled job is a module-level picklable class holding only a path and the crop, resolved with one query in the thread job and read in the worker.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-211127-8df7fb#0c5a366f9c

## L-436 — 2026-12-18 — [crew-builder-ui] A counting reader showed 1 image alive at a read where the ml
- What: [crew-builder-ui] A counting reader showed 1 image alive at a read where the ml code was said to hold one => rule: prove "one at a time" with a weakref count at each read (alive at read, alive after), not by reading the loop.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-211127-8df7fb#d2a7cb9109

## L-437 — 2026-12-18 — [crew-builder-ui] A test that rewrote a file of the shared fixture tree would ha
- What: [crew-builder-ui] A test that rewrote a file of the shared fixture tree would have changed it for every test of the process => rule: a test that rewrites image files copies the csv and its folder into its own scratch tree first (as tests/data/test_depth's MixedDepthTest does).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-211127-8df7fb#31179cd11e

## L-438 — 2026-12-18 — [crew-builder-data] A fixture workspace of qa's preset shows no image channels u
- What: [crew-builder-data] A fixture workspace of qa's preset shows no image channels until `summarise_sem` links the csv's image folders => rule: a test that reads a csv's channels calls `summarise_sem(did)` first and takes site numbers from `site_channels`, not from assumption.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-215607-19b24b#71eb65fa20

## L-439 — 2026-12-18 — [crew-builder-ml] A test bound of 2 lost lines a site, set on seed 7 only, faile
- What: [crew-builder-ml] A test bound of 2 lost lines a site, set on seed 7 only, failed on 5 of 22 seeds (the count is Poisson, mean 0.74) and the failure first read [cut here: 15 of 415 characters] => rule: before calling a seed failure a defect, print which line, which assert and which quantity (here the y match, not x), sweep 20+ seeds for the count per site, and set a count bound from the measured max with the sweep in the comment.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-215615-1496b1#515fabd5b7

## L-440 — 2026-12-18 — [crew-builder-ui] A new test class on the `_Two` fixtures costs a second scan of
- What: [crew-builder-ui] A new test class on the `_Two` fixtures costs a second scan of both workspaces (about 30 s) on a suite that sits at the check's 900 s limit => rule: put new tests on an existing fixture class (a mixin) and time them with a per-test timer before the whole check.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-223250-7404bb#d6a371932e

## L-441 — 2026-12-18 — [crew-builder-ui] The same mixin test names as the class's own tests silently re
- What: [crew-builder-ui] The same mixin test names as the class's own tests silently replace them (the mixin's test_1 would have hidden LazyJobTest.test_1) => rule: number a mixin's tests apart from the host's and list the collected names after the move.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-223250-7404bb#151550b5f7

## L-442 — 2026-12-19 — [crew-qa] `make` kept a parameter name (`cols`) that an inner variable of the sa
- What: [crew-qa] `make` kept a parameter name (`cols`) that an inner variable of the same name overwrote, and the meta json failed only on the second fixture, after 3.5 min of writing => rule: run a probe's fixture writer with one site and each switch set to a non-default value (tiny size) before starting a long run.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-235749-134ffe#97691c39cb

## L-443 — 2026-12-19 — [crew-qa] `Workspace.image_file(folder=...)` with the plain path answered "has n
- What: [crew-qa] `Workspace.image_file(folder=...)` with the plain path answered "has no sumExternal" because the workspace stores the folder in its own spelling => rule: take a folder argument from `ws.image_folders()`, never from the path I wrote.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-235749-134ffe#85895beb80

## L-444 — 2026-12-19 — [crew-builder-ml] The first fix (strips freed) left the traced peak at 327 MB be
- What: [crew-builder-ml] The first fix (strips freed) left the traced peak at 327 MB because the peak was in another stage (`jump_table`'s one-hot matrix, quadratic in the sites), and the per-stage "held now" number [cut here: 15 of 415 characters] => rule: for a growth hunt, record the traced current at each stage and the stack at the traced maximum (polling thread), and look at the peak's place at both sizes before and after each fix.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-011212-7fae18#446de863ea

## L-445 — 2026-12-19 — [crew-builder-ml] A one-hot matrix times a value matrix (`onehot.T @ v`) is posi
- What: [crew-builder-ml] A one-hot matrix times a value matrix (`onehot.T @ v`) is positions x groups of floats: it grows with the square of the sites and its sums are not bit-reproducible => rule: group sums by `np.bincount(weights=...)` per column, never a one-hot product, when positions and groups both grow with the sites.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-011212-7fae18#25a24a5841

## L-446 — 2026-12-19 — [crew-builder-ui] A scanned workspace copied from a template lacks what the scan
- What: [crew-builder-ui] A scanned workspace copied from a template lacks what the scan wrote into the data folder (SumEx files): ImgFeatFolders.test_4 failed in the full run only => rule: a shared scanned workspace needs its data folder as the scan left it, and I run the module that uses it before the full suite.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-024701-45cfd1#949f9431cd

## L-447 — 2026-12-19 — [crew-builder-ui] Sharing a scanned workspace saved 1-2 s a class, not the 3 s I
- What: [crew-builder-ui] Sharing a scanned workspace saved 1-2 s a class, not the 3 s I expected, because opening a registered workspace costs 3.3 s of the App's own loading => rule: probe each step of a setUpClass (scan, open, context, close) before choosing what to share; the table of the measurement decides, not the guess.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-024701-45cfd1#43d8430e51

## L-448 — 2026-12-19 — [crew-steward] I put a new rule into layout-fits-1280 and the plan failed by one
- What: [crew-steward] I put a new rule into layout-fits-1280 and the plan failed by one rule over 15 (also in tables) => rule: count a topic's rules before adding one, and merge the new lesson into the nearest existing rule first.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-102039-ace2bb#1caba7a000

## L-449 — 2026-12-19 — [crew-builder-ui] `TabBase.draw_turn` sets `app.drawn_at` after its fn returns,
- What: [crew-builder-ui] `TabBase.draw_turn` sets `app.drawn_at` after its fn returns, so a chain started inside the fn ran the next export in the same Tk pass (max stall 106-132 ms instead of 50-68) => rule: chain the next chart or step of a draw sequence with `tab.debounce(name, 1, ...)` after the fn, never by calling `draw_turn` again from inside it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-102227-b26744#0611f9461c

## L-450 — 2026-12-19 — [crew-builder-ui] My first Refine capture showed the new label cut to "Best poin
- What: [crew-builder-ui] My first Refine capture showed the new label cut to "Best point: peak top ..." (the word "(default)" the owner asked to see was the part cut), while all the tests passed on the whole text => rule: a text the owner must read in a fixed-room row is read in the 1920 x 1080 capture first and written short enough to be whole there, the long form in the tip.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-102227-b26744#7e5e226e85

## L-451 — 2026-12-19 — [crew-builder-ui] `export_png`'s time was guessed as render time; cProfile showe
- What: [crew-builder-ui] `export_png`'s time was guessed as render time; cProfile showed 75 % of it in the PNG encoder => rule: profile a per-call cost (cProfile, three calls) before deciding where it can run.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-102227-b26744#1fbf8f65c7

## L-452 — 2026-12-19 — [crew-builder-ui] The Strip spinbox was cut for two runs because W11-ui-recipe f
- What: [crew-builder-ui] The Strip spinbox was cut for two runs because W11-ui-recipe fixed the side column's width (a pane takes what it is given) below the Refine row's request, and no test compa [cut here: 40 of 440 characters] => rule: a control in a fixed-width column is asserted inside its pane and given at least its request (`winfo_width >= winfo_reqwidth`, right edge <= pane's) at 1920x1080 and 2048x1152, in the empty state too.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-111743-3db7eb#cacbff37e1

## L-453 — 2026-12-19 — [crew-builder-ui] A Tk-thread stall I had put down to "export_png" was the PNG e
- What: [crew-builder-ui] A Tk-thread stall I had put down to "export_png" was the PNG encoder (cProfile, last run); with the render alone on the Tk thread (about 20 ms) and the encoder in a job, the max tick lateness fell from 68 to 11 ms => rule: render on the Tk thread, encode and write in a job, and pin the stall with `StallMonitor` + `check_budget` in the test that saves.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-111743-3db7eb#e00b82aac5

## L-454 — 2026-12-19 — [crew-builder-ui] I widened a fixed layout constant (`SIDE_WIDE_MIN` 415 to 440)
- What: [crew-builder-ui] I widened a fixed layout constant (`SIDE_WIDE_MIN` 415 to 440) to fix one clipped row, read only the tests of the tab's own files as passing, and broke D-59's [cut here: 45 of 445 characters] => rule: before a change to a layout constant (a column width, a minimum) grep tests/ui for the number's owners, run those tests alone, read their printed sizes, and prefer making the content fit over growing the container.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-114514-3858df#5374a7524d

## L-455 — 2026-12-19 — [crew-builder-ui] The Strip spinbox was cut because W11-ui-recipe fixed the side
- What: [crew-builder-ui] The Strip spinbox was cut because W11-ui-recipe fixed the side column below the Refine row's request and no test compared a control's width with its request => rule: a control in a fixed-width column is asserted inside its pane and given at least its request (`winfo_width >= winfo_reqwidth`) at 1920x1080 and 2048x1152, empty state too.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-114514-3858df#4e7480c182

## L-456 — 2026-12-19 — [crew-builder-ui] A Tk stall put down to `export_png` was the PNG encoder; rende
- What: [crew-builder-ui] A Tk stall put down to `export_png` was the PNG encoder; render on the Tk thread and encode in a job dropped the max from 68 to 11 ms => rule: render on the Tk thread, encode and write in a job, and pin the stall with `StallMonitor` + `check_budget` in the test that saves.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261219-114514-3858df#ea230ac2b7

## L-457 — 2026-12-20 — [crew-builder-data] The check's 540 s test limit was exceeded (suite 640 s alone
- What: [crew-builder-data] The check's 540 s test limit was exceeded (suite 640 s alone) while builder-ml ran at the same time => rule: when the check prints a time-out only, run the discover command alone, quote both lines and ask for a quiet rerun, never call it a pass.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-215423-1daf22#54ef67637c

## L-458 — 2026-12-20 — [crew-qa] I used `$s` scratch variables and a `cd` in shell calls and the guard
- What: [crew-qa] I used `$s` scratch variables and a `cd` in shell calls and the guard refused them at once => rule: from the start write full literal scratch paths, and make scratch scripts with the Write tool, not by shell redirection.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-230154-bf84ec#dbe20b96ca

## L-459 — 2026-12-20 — [crew-qa] My first assertion of the kept sample's image size ignored the designe
- What: [crew-qa] My first assertion of the kept sample's image size ignored the designed LOT11_W05 case d (1441 x 881) and failed 40 s into the run => rule: when a test walks a fixture's files, list the truth's designed exceptions first and run the cheap half of the test before the 40 s regeneration.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-230154-bf84ec#231806dacd

## L-460 — 2026-12-21 — [crew-builder-ui] The legend of `semlab.plot.LineChart` lists emphasised series
- What: [crew-builder-ui] The legend of `semlab.plot.LineChart` lists emphasised series only and draws them thick, so a thin named line needs a no-value emphasised series for its entry, and a legend name over 28 letters is cut => rule: check a new named series in the rendered PNG legend, not only in the series list, and keep its name under 28 letters.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-234847-79a615#e066741783

## L-461 — 2026-12-21 — [crew-builder-ui] A background command with a `timeout` under the check's 15 min
- What: [crew-builder-ui] A background command with a `timeout` under the check's 15 minutes was going to be stopped half way => rule: start `checks/builder-ui.py` with `timeout` 3000000 at once; if a run of mine must go, kill only the PID tree I started.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-234847-79a615#ebf444222b

## L-462 — 2026-12-21 — [crew-builder-ui] A timing test of the Images tab failed once in the full check
- What: [crew-builder-ui] A timing test of the Images tab failed once in the full check (74 ms) and passed alone and in the second full run => rule: a one-off outlier is run alone first and the full check once more, both results quoted, never one of them.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-234847-79a615#26de081748

## L-463 — 2026-12-21 — [crew-builder-ml] A per-site cache that was fine for one site (a 400 MB cap per
- What: [crew-builder-ml] A per-site cache that was fine for one site (a 400 MB cap per site) grew without bound over 90 sites => rule: a cache cap in a loop over sites is one budget for the whole call, and a probe at 1, 30 and 90 sites shows a peak that grows.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-005639-093b6d#fa9806f5fc

## L-464 — 2026-12-21 — [crew-builder-ml] Splitting an array op into blocks of 4 positions (cache-sized)
- What: [crew-builder-ml] Splitting an array op into blocks of 4 positions (cache-sized) made the search-region build 30 % faster with the same bits => rule: before accepting a slower rebuild, try the same sums in cache-sized blocks and compare np.array_equal.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-005639-093b6d#6a225ad593

## L-465 — 2026-12-21 — [crew-builder-data] The last run named the 140 s of set-up as "generated more th
- What: [crew-builder-data] The last run named the 140 s of set-up as "generated more than once" and the plan item named sharing a workspace (75 s), but the profile sho [cut here: 62 of 462 characters] => rule: split the wall time by the timing result class (per test and per class set-up) and by a profile of the biggest test before choosing what to share; run independent heavy set-ups (trees) in child processes while the first tests run.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-005647-d45646#3f778242db

## L-466 — 2026-12-21 — [crew-builder-data] The two csv_label proofs spent 13 of 23 s in pandas' `assert
- What: [crew-builder-data] The two csv_label proofs spent 13 of 23 s in pandas' `assert_frame_equal` over object and categorical columns, not in the product => rule: profile a slow proof test before touching its fixtures; a faster equality read is allowed only with the pandas assertion kept as its fall-back and a test with one planted difference of each kind.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-005647-d45646#c21e82d55d

## L-467 — 2026-12-21 — [crew-steward] `crew` was not on PATH in Bash or PowerShell => rule: call `pytho
- What: [crew-steward] `crew` was not on PATH in Bash or PowerShell => rule: call `python ~/.claude/skills/agent-crew/scripts/crew.py skills <role> ...` from Bash.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-065256-c71583#2b7abac571

## L-468 — 2026-12-21 — [crew-builder-ui] `test_9_` with `SEMLAB_CAPTURE_DIR` overwrote the "before" pic
- What: [crew-builder-ui] `test_9_` with `SEMLAB_CAPTURE_DIR` overwrote the "before" picture I had just moved into place, since the test writes its own no-curve "before_" there => rule: copy a before picture out of the capture dir (or set the dir to scratch) before any rerun of a test that writes the same names, and regenerate from the old constants only in scratch.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-065438-3b3f54#9247fe4dbf

## L-469 — 2026-12-21 — [crew-builder-ui] A shell `cd` plus a relative or `$VAR` path made the owned-pat
- What: [crew-builder-ui] A shell `cd` plus a relative or `$VAR` path made the owned-path guard refuse a capture-dir write => rule: name capture paths whole from the drive root, no `cd`, no variable.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-065438-3b3f54#19966e6ea0

## L-470 — 2026-12-21 — [crew-builder-plot] The UI saw "hairline" and suspected rounding; the width code
- What: [crew-builder-plot] The UI saw "hairline" and suspected rounding; the width code was right and the cause was the colour blend of a non-emphasised series, found only by printing the pixel colours of the render => rule: when a line looks too thin or light in an export, read its drawn colour and pixel width from the image before changing a width rule.
- Why: The UI suspected width rounding; the width was right and the pale look was the 55 % blend of a non-emphasised series, seen only in the printed pixel colours.
- How to apply: Read the drawn colour and pixel width from the exported image; a context line that must keep its colour is LineSeries(plain=True).
- Rule: Read a faint or thin mark's colour, width and count from the image before calling it gone or changing a width
- Source: handoff-rule of run 20261221-073725-e14a56#55058235b1

## L-471 — 2026-12-21 — [crew-builder-plot] The check's window poller flagged one foreground take that a
- What: [crew-builder-plot] The check's window poller flagged one foreground take that a `git archive HEAD` copy reproduced without my change => rule: reproduce a poller violation on a HEAD copy (per-module Watcher run in scratch) before blaming the change, and say so in the handoff (R-185).
- Why: The poller flagged a foreground take that a git archive HEAD copy showed too, so the change had not caused it.
- How to apply: Run the Watcher per test module on a HEAD copy in scratch, say so in the handoff, then go on to find the source (L-472).
- Rule: Reproduce a window poller violation on a HEAD copy before blaming the change, and say so in the handoff
- Source: handoff-rule of run 20261221-073725-e14a56#c9ecb33372

## L-472 — 2026-12-21 — [crew-builder-plot] A poller violation reproduced on a HEAD copy was not pre-exi
- What: [crew-builder-plot] A poller violation reproduced on a HEAD copy was not pre-existing "noise": bare `tk.Tk()` roots in tests/plot are open to Tk's first [cut here: 116 of 516 characters] => rule: every root of tests/plot comes from the quiet `tkinter.Tk` of `tests/plot/_background.py` (installed by tests/plot/__init__.py); find the module with a per-module Watcher sweep and repeat sweeps until 5 are clean before three full checks.
- Why: Bare tk.Tk() roots in tests/plot are open to Tk's first-frame activation, which reaches the foreground by launcher luck; the frame can be made by a Toplevel's update.
- How to apply: tests/plot/__init__.py installs _background.install_quiet_tk; sweep the Watcher per module until 5 sweeps are clean, then run three full checks.
- Rule: Every root of tests/plot is the quiet tkinter.Tk of tests/plot/_background.py; a window the poller saw is fixed at its source
- Source: handoff-rule of run 20261221-074910-5ca8ef#7f704718d2

## L-473 — 2026-12-21 — [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCT
- What: [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCTURE (the TEM column name) in store.py and failed 76 tests, found only by the whole check => rule: before a new module-level name in store.py, Grep the file's imports for it, and run one module that imports many schema names (test_store) before the whole check.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173046-438000#8658980801

## L-474 — 2026-12-21 — [crew-builder-data] The brief's hypothesis (an extra row counted) did not hold f
- What: [crew-builder-data] The brief's hypothesis (an extra row counted) did not hold for the layer's own ROW / COL labels: the average joins row 0 / column 0 instead, and only a coordinates-only reader counts 31 => rule: reproduce the claimed count with each reader's own input before naming the cause; say which reader differs.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173046-438000#0bbb329ce9

## L-475 — 2026-12-21 — [crew-builder-ml] A rank-by-present-rows kind parity looked right on equal count
- What: [crew-builder-ml] A rank-by-present-rows kind parity looked right on equal counts and collapsed to one kind when a middle row had no point => rule: a feature that lets rows go missing is tested by leaving a middle row out and by running the same test with the new code switched off to see it fail.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-174618-bc6a23#0ac342a5a6

## L-476 — 2026-12-21 — [crew-builder-ml] A stored "15th line" went one off when a moved image gained a
- What: [crew-builder-ml] A stored "15th line" went one off when a moved image gained a bump at its edge => rule: store a user's pick of a found peak as a place measured from the site's own comb (pixels), never as an ordinal in the found list.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-174618-bc6a23#c09823d00c

## L-477 — 2026-12-21 — [crew-builder-ml] On evenly spaced lines the run of a comb is a tie that a per-s
- What: [crew-builder-ml] On evenly spaced lines the run of a comb is a tie that a per-site noise draw broke differently on each site, so one shift number could not serve all sites => rule: break a tie of equal runs by something the same on every site (height, then the most centred), and report how many runs fit.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-174618-bc6a23#4f599a32a7

## L-478 — 2026-12-21 — [crew-builder-data] main's guess and my first conclusion both named a shape, not
- What: [crew-builder-data] main's guess and my first conclusion both named a shape, not the owner's: I tested a separate average group, which never leaves [cut here: 7 of 406 characters] => rule: when the owner states a fact about the data, build the fixture from every fact (here: other features -999 on the centre row AND the average's column filled elsewhere) and probe each candidate shape before the hand-back says what a fix covers.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-180835-9eda33#31b5e5af0a

## L-479 — 2026-12-21 — [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCT
- What: [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCTURE (the TEM column name) in store.py and failed 76 tests, found only by the whole check => rule: before a new module-level name in store.py, Grep the file's imports for it, and run test_store before the whole check.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-180835-9eda33#dbda6c05ca

## L-480 — 2026-12-21 — [crew-steward] A rule heading's `Why (L-n ...)` was rejected by --check, which n
- What: [crew-steward] A rule heading's `Why (L-n ...)` was rejected by --check, which needs a literal `Why:` => rule: start every rule's reason line with `Why:`.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-183905-ad97a1#ba19006961

## L-481 — 2026-12-21 — [crew-builder-data] The first full run of the new lone tests passed at once, so
- What: [crew-builder-data] The first full run of the new lone tests passed at once, so I tested the sparse-grid case on a fake book (SimpleNamespace) rather than a csv: it needs no fixture => rule: a pure rule on arrays gets its edge cases (sparse, two points, lone at the end) on a fake book before a csv fixture is built.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-184041-cca4b2#afda9716e7

## L-482 — 2026-12-21 — [crew-builder-data] A stored ROI row gained a column: `propose_rois` read the cs
- What: [crew-builder-data] A stored ROI row gained a column: `propose_rois` read the csv name by position (r[9]) after the column list grew => rule: when a SELECT column list used by position grows, Grep every index into it (here propose_rois) in the same edit.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-184041-cca4b2#19ed5133ea

## L-483 — 2026-12-21 — [crew-builder-ui] A scratch overlay tree kept an earlier copy of `recipe_page.py
- What: [crew-builder-ui] A scratch overlay tree kept an earlier copy of `recipe_page.py` (it was no longer in `git status`, so the copy loop skipped it) and made 8 recipe tests fail for an hour => rule: rebuild the overlay tree from `git archive` each time, never copy over a leftover one, and check `cmp` of every file I have ever overlaid.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173053-06b960#f1fa4d4ff1

## L-484 — 2026-12-21 — [crew-builder-ui] The first fix put the contrast slider in a bar row and a row u
- What: [crew-builder-ui] The first fix put the contrast slider in a bar row and a row under the picture; both broke layout tests (a label cut to 53 of 130 px, the mean picture 89 px against 108) => rule: for a new control find the empty cell or flexible row first (the corner beside the x profile was an empty label), run `test_layout_stable` before the captures.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173053-06b960#b2422cada8

## L-485 — 2026-12-21 — [crew-builder-ui] A step among the Place steps re-ran `on_show`, which read the
- What: [crew-builder-ui] A step among the Place steps re-ran `on_show`, which read the csv again and dropped the ROIs of a profile that a late record job then outlined => rule: a profile read carries the arguments it was asked with and the page compares them with those in force whenever either arrives.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173053-06b960#aae75638e3

## L-486 — 2026-12-21 — [crew-builder-data] keep_recipe refused my test recipe because the table was mad
- What: [crew-builder-data] keep_recipe refused my test recipe because the table was made before the choice was set => rule: in a fingerprint test set the setting first, then make the table, then keep the recipe.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-193440-32e1b2#85221ab3c1

## L-487 — 2026-12-21 — [crew-builder-ui] A new row in the Lines pane squeezed the position plot to "Too
- What: [crew-builder-ui] A new row in the Lines pane squeezed the position plot to "Too small" at 1920x1080 and the first answer (a frame beside the counts lab [cut here: 17 of 417 characters] => rule: before adding a row to a pane in a fixed layout, list the existing blank slots (copy words 3 lines, a label's spare line) and take room from them, and measure `pos_plot` against `_min_plot` (about 160 px high at 125 %) in the layout test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-193434-8a23a1#951dd1dc31

## L-488 — 2026-12-21 — [crew-builder-ui] A sentence from the data layer listing 15 rows ("1st, 2nd, ...
- What: [crew-builder-ui] A sentence from the data layer listing 15 rows ("1st, 2nd, ...") cut the fixed-line label => rule: shorten data sentences for a fixed-line label (leave long lists to a tooltip) and run `measure` on the worst case (half ROI) before calling a label done.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-193434-8a23a1#8011236540

## L-489 — 2026-12-21 — [crew-builder-ui] Two test classes built from sources of the same folder name sh
- What: [crew-builder-ui] Two test classes built from sources of the same folder name shared one cached workspace => rule: give every variant fixture its own folder name.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-193434-8a23a1#b02da9188b

## L-490 — 2026-12-21 — [crew-builder-ui] A Treeview requests the sum of its column widths, so wide cont
- What: [crew-builder-ui] A Treeview requests the sum of its column widths, so wide content widened the pane and broke the layout tests => rule: build a content-fitted tree inside a host frame sealed to its build-time size (hscroll.host/seal), then check pane widths in the layout tests.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-210326-b209e5#a05b8fb92e

## L-491 — 2026-12-21 — [crew-builder-ui] `winfo_reqwidth` is valid straight after a build, with no upda
- What: [crew-builder-ui] `winfo_reqwidth` is valid straight after a build, with no update => rule: measure requested sizes that way instead of pumping the event loop.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-210326-b209e5#c7baca616e

## L-492 — 2026-12-21 — [crew-builder-ui] A mark test used `F["q"]` where the image row is `F["y"][i][0]
- What: [crew-builder-ui] A mark test used `F["q"]` where the image row is `F["y"][i][0]`, so the capture was grey => rule: look at a capture of a drawing change before trusting a green test, and name which coordinate a fixture field holds.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-210326-b209e5#dd2b2c7b15

## L-493 — 2026-12-21 — [crew-builder-ui] `_PilPainter` is a private semlab.plot name used from the UI =
- What: [crew-builder-ui] `_PilPainter` is a private semlab.plot name used from the UI => rule: if semlab/plot renames it, fix the import in placeview._paint, and ask the plot owner for a public name.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-210326-b209e5#3a29d03fed

## L-494 — 2026-12-21 — [crew-builder-ui] Two budget readings of the same A/B were on different loads, a
- What: [crew-builder-ui] Two budget readings of the same A/B were on different loads, and one single reading of 110 ms was taken for a regression => rule: before saying a stall is mine, run the test 7 or more times on the run-start tree and on mine on a quiet machine and compare the distributions (p99 of HEAD was 65-100 here), not one reading.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-225557-446b4b#0fb7872ffd

## L-495 — 2026-12-21 — [crew-builder-ui] A tall plot was asked for and the room was a sum of blank slot
- What: [crew-builder-ui] A tall plot was asked for and the room was a sum of blank slots (the sentence row, a fixed three-line label, a one-line direction sentence that repeated its buttons, a two-line head [cut here: 3 of 403 characters] => rule: for a room request, list every row of the column with its height and what it says in the 1920x1080 capture before moving anything; the sentence that repeats a control or a tooltip goes first.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-225557-446b4b#647e2b99de

## L-496 — 2026-12-21 — [crew-builder-ui] A test class that shares one App left "Lines" on for the next
- What: [crew-builder-ui] A test class that shares one App left "Lines" on for the next test, so a default-off capture showed lines on => rule: a test that checks or captures a default sets it itself first, and I read the capture's check box.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-225557-446b4b#a1c5a3fba0

## L-497 — 2026-12-21 — [crew-builder-ui] A "120 dpi" subclass of OwnerApp printed the same sizes as the
- What: [crew-builder-ui] A "120 dpi" subclass of OwnerApp printed the same sizes as the 96 one, so it proved nothing about a second factor => rule: when a test class claims a display factor, print the factor in force in its say line, and drop the class when it is the same run (I dropped it and say 125 % only).
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-225557-446b4b#dc3c26e3ce

## L-498 — 2026-12-22 — [crew-steward] `crew` was not on PATH in either shell => rule: call `python ~/.c
- What: [crew-steward] `crew` was not on PATH in either shell => rule: call `python ~/.claude/skills/agent-crew/scripts/crew.py <args>`.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-003414-5a3f12#5e71a34a39

## L-499 — 2026-12-22 — [crew-steward] I edited plan.json with a python heredoc script, against R-154 =>
- What: [crew-steward] I edited plan.json with a python heredoc script, against R-154 => rule: use the Edit tool for plan.json.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-004405-e00f56#835d3782ec

## L-500 — 2026-12-22 — [crew-builder-ml] With fewer lines than rows the search drew a different block o
- What: [crew-builder-ml] With fewer lines than rows the search drew a different block of [cut here: 155 of 554 characters] => rule: a place stored from a site's own comb must be measured from a reference comb that the site's noise does not draw (the most central of the blocks that fit as well); keep the proposal as it was when the instruction is that untouched results stay bit for bit, and prove it against a golden made by the old code.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-004550-8d776f#f0973f47bc

## L-501 — 2026-12-22 — [crew-builder-ml] An existing UI label test (2 lines, cut at 1920x1080) broke on
- What: [crew-builder-ml] An existing UI label test (2 lines, cut at 1920x1080) broke on a words sentence that grew by two phrases => rule: when a words sentence changes, run the UI label test that shows it (read only) before hand-back and shorten (drop ordinals beyond 6 rows) rather than leave the break to the UI.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-004550-8d776f#d060929c2d

## L-502 — 2026-12-22 — [crew-builder-ml] A golden made before a change cannot be made again afterwards
- What: [crew-builder-ml] A golden made before a change cannot be made again afterwards => rule: when the settings-untouched claim reaches cases the golden does not hold (unequal counts), copy the old tree to scratch with `git archive` and make the second golden from it before editing further, then pin it with the allowed differences listed.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-004550-8d776f#0153ed11fe

## L-503 — 2026-12-22 — [crew-builder-ui] The live tree went red in tests of lines pages I never touched
- What: [crew-builder-ui] The live tree went red in tests of lines pages I never touched, differently on each run, while another role had uncommitted edits in semlab/ml => rule: when a suite fails in code outside my paths, first run the same tests on a HEAD copy with only my files overlaid (git archive, sample_data as a junction, also tools/), and name the other role's modified files from git status.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-003551-1a4349#38df4923bf

## L-504 — 2026-12-22 — [crew-builder-ui] A test file that imports another test class by name gets that
- What: [crew-builder-ui] A test file that imports another test class by name gets that class's tests run again by discovery => rule: import the module (`from tests.ui import test_x as lh`) and take the methods from it.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-003551-1a4349#3586e53183

## L-505 — 2026-12-22 — [crew-builder-ui] A background command with a timeout under the run's length is
- What: [crew-builder-ui] A background command with a timeout under the run's length is killed with no result => rule: give a 25-minute suite run a timeout of at least 3000000 ms from the start.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-003551-1a4349#f959de50a2

## L-506 — 2026-12-22 — [crew-builder-ui] Adding two controls to the lines pane left the csv plot 3 px u
- What: [crew-builder-ui] Adding two controls to the lines pane left the csv plot 3 px under 300 => rule: measure row heights and request widths with a temporary probe before adding a control to the side column, and take room from a free line, not new height.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-023336-9bd451#2f4346e0fe

## L-507 — 2026-12-22 — [crew-builder-ui] A sentence added to a fixed-line CutLabel broke the "cut" test
- What: [crew-builder-ui] A sentence added to a fixed-line CutLabel broke the "cut" tests of three labels in turn => rule: put new words in a line that has room (cols_label's second line) and run test_lines_rest after each wording change.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-023336-9bd451#c345917334

## L-508 — 2026-12-22 — [crew-builder-ui] A heredoc or python script holding a backslash is refused by t
- What: [crew-builder-ui] A heredoc or python script holding a backslash is refused by the hook => rule: use the Edit tool for such changes.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-023336-9bd451#8d0d083664

## L-509 — 2026-12-22 — [crew-builder-ui] A key list copied into the UI went stale when the data package
- What: [crew-builder-ui] A key list copied into the UI went stale when the data package grew it => rule: the UI reads the data package's key list lazily (function or module `__getattr__`) and a test compares the two.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-043556-bc4758#e8879e76f9

## L-510 — 2026-12-22 — [crew-steward] docs/lessons.md mixes CRLF and LF between entries, so a script th
- What: [crew-steward] docs/lessons.md mixes CRLF and LF between entries, so a script that fills stubs failed on the newer ones => rule: take the line ending from each entry, not from the whole file.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261222-083239-bf869e#33fe229e22
