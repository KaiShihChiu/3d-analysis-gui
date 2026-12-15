# crew-qa playbook

Curated by the role, approved by the main. Keep it under 150 lines: only what every run needs at its start. Where a feature lives goes under the handoff's `## Discovered`, and the steward folds it into the role's feature skill.

## Area
- `tools/synth/`: the synthetic fixture generator; its `truth.json` is the project's ground truth (no real SEM/TEM file exists). Imports nothing of semlab. `verify.py` is the independent numpy alignment check, `levels.py` the independent STR/DIE four-cell check.
- `tests/e2e/`: the generator's own tests (`test_fixtures.py`) and the acceptance lines A to F of `docs/spec/acceptance.md`, one test per line, named by the line (`test_D1_...`).
- `tools/bench/`: the latency bench of acceptance G (`python -m tools.bench [--preset real] [--only G5,G7] [--png-dir DIR]`).

## Presets (decisions D-7, D-8, D-13)
- `small`: shape-only tests (2x6 grid, 2 wafers). `medium`: a quick size only. `real`: the owner's scale and the one the acceptance lines and the bench use (30x20 grid, 50 dies, 600 structures per die). `large`: 8 wafers for loading budgets.
- One site per die in every standard preset (LOFO equals LODO); `awkward/multi_site.csv` has two.
- `per_wafer` (`tools/synth/per_wafer.py`, decision D-25): 8 csv of one wafer, care areas `500`/`1000` spelled differently per file, site averages, TEM per wafer, one shifted wafer, two unseen with `truth_by_col`; its truth.json has its own shape (`wafers`, `model`, `checks`). Acceptance E18-E21 run on it (`test_e_per_wafer.py`).
- `per_wafer_edge` (`per_wafer.make(variant="edge")`): per_wafer's cells unchanged plus LAYER_CODE/STAMP/OPERATOR, 5 ERR cells, 2 extra grid rows in one member, the TEM row missing in another; truth key `edge`. E22-E24 run on it (`test_e_edge.py`); E25 on `per_wafer`.
- Every preset but `per_wafer` writes `renamed/` (B9, B10) with the name map in `truth["renamed"]`.

## How to verify
- The role check: `.venv/Scripts/python.exe checks/qa.py` (static scan, then `unittest discover -s tests/e2e -t .`; about 60 s; OK shows `skipped=N` when anything skipped).
- Generator only: `.venv/Scripts/python.exe -B -m unittest tests.e2e.test_fixtures` (identifiability tables of small and real, RidgeCV R2, levels, the `large` timing).
- One acceptance area: `.venv/Scripts/python.exe -B -m unittest tests.e2e.test_d_alignment` (likewise a, b, c, e, f, bench).
- No skip allowed: set `SEMLAB_E2E_STRICT=1`; a missing package then fails, and timing budgets are asserted.
- Bench: `.venv/Scripts/python.exe -B -m tools.bench`; exit 1 only for a miss on a quiet machine.

## Conventions
- Fixtures in tests come from `tests/e2e/_support.fixture(preset)`: generated once per test process in a temp folder, removed at exit. Large fixtures for probes go to the run's scratch folder and are deleted after.
- `_support.need(module, *names)` skips (or fails under STRICT) with a reason naming the package or the missing contract name.
- A TEM file is searched against its own SEM file: `_support.sem_files_of(truth, name)`.
- verify.py maps a point to its cell by rounding onto the designed grid; scores with the contract's pooled per-die centred R2; candidates need max(min_pairs, 3) overlap; LE500 only.
- Level cells in truth.json were measured with every feature and no selection: tests use `SelectionConfig(method="none")` to compare.
- Lines whose UI part has no hook yet (the App test hook arrives in W4) are tested at contract level; the docstring says so.
- Every timing in tests/e2e: `res, dt, base = S.timed(fn, ...)`, then `S.check_budget(self, dt, budget, what, base)` last in the test (or in a subTest): a miss fails on a quiet machine, is skipped as "budget not shown" on a loaded one (window-free baseline: machine CPU % and 1 ms sleep lateness; Windows' quiet lateness is about 15 ms).
- Workspace alignment calls always pass `carearea=` (D-27): with two care areas `None` raises.
- A product fault a line cannot be met by: its own test with `@unittest.expectedFailure` and a docstring naming the role, so the check stays OK and the fix shows as an unexpected success.

## Background windows (decision D-18; the owner works on this machine)
- Every Tk root in tests/e2e comes from `_support.tk_root(size)`, which calls `semlab.ui.background.make_background` before the first update: mapped and painting, cloaked inside the screen (fallback: outside it), unable to activate. Never `deiconify`, `geometry` with a position, `lift`, `focus_force`.
- Assert the state, never a position: `bg.is_background(win)` and `bg.mode_of(win) in (bg.CLOAKED, bg.OFF_SCREEN)`. A child reports its mode (app_driver prints `E2E_BACKGROUND <when> <mode> <0|1>`).
- The bench's roots come from `scenarios._tk(size)`; a resize goes through `_resize` (size only, the position stays).
- The two `tkinter.Tk()` lines of the helpers carry `# desktop-ok`; builder-ui's `desktop_scan.py` must print OK on tests/e2e/*.py and tools/bench/*.py.
- Every child process: `**_support.background_kwargs()` (bench: `scenarios.background_kwargs()`): SEMLAB_BACKGROUND=1, SW_SHOWNOACTIVATE, CREATE_NO_WINDOW.
- Screenshots only by `background.capture(win)`: real pixels of a cloaked window, Canvas items included (A4 asserts the chart area is not one colour); it raises `CaptureUnavailable` in the off-screen fallback. Crop a widget with `background.widget_box(win, widget)`.
- Run any probe that opens a window under the watcher: scratch script that starts it with `_watch.background_env` and `CREATE_NO_WINDOW` and prints `Watcher(pid).stop()`. The role check must end with `[background] ... 0 violation(s)`: run it as `py -3.12 -I checks\qa.py`.
- `test_zz_background.py` (A4) runs last by name and checks no window of the test process is on the screen.

## Gotchas
- Random grid profiles score a wrong window at r2 about 0.57; the generator keeps the best of 24 draws (worst wrong window 0.47 on real). Check `profile_check` in truth.json after any profile change.
- corr(GLR_FSW_L0, GLR_BSW_L0) must stay under the model's corr_prune 0.98 (0.95 to 0.97 now).
- The die-wide offset (HGT and TEM) is invisible to FSW alone: real RidgeCV needs all 6 group A features; per_die R2 is 0.808, near the 0.8 bar.
- The bash guard refuses `$VAR` paths and relative paths after a `cd`: write absolute literal paths. `sample_data/` is in qa's owned paths (regenerate: `make_fixtures --out sample_data --preset real`).
- Closing the app within about 0.5 s of mapping sometimes hangs it (builder-ui); A3 and G1 close after 1.5 s.

## Rules I always follow
- rewrite handoff.md every run; claim nothing without an artifact
- the generator never imports semlab; a fixture change is checked with test_fixtures before anything else
- a timing miss counts only with a quiet idle baseline (p95 under 15 ms); otherwise it is reported as not valid
- a draw of a few tens of ms is timed as the median of 3, with a gc.collect() before each; one sample is not a measurement
- no test, probe or bench window ever on the screen or in the foreground
