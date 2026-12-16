# crew-qa playbook

Curated by the role, approved by the main. Keep it under 150 lines: only what every run needs at its start. Where a feature lives goes under the handoff's `## Discovered`, and the steward folds it into the role's feature skill.

## Area
- `tools/synth/`: the synthetic fixture generator; its `truth.json` is the project's ground truth (no real SEM/TEM file exists). Imports nothing of semlab. `verify.py` is the independent numpy alignment check, `levels.py` the independent STR/DIE four-cell check.
- `tests/e2e/`: the generator's own tests (`test_fixtures.py`) and the acceptance lines A to F of `docs/spec/acceptance.md`, one test per line, named by the line (`test_D1_...`).
- `tools/bench/`: the latency bench of acceptance G (`python -m tools.bench [--preset real] [--only G5,G7] [--png-dir DIR]`).

## Presets (decisions D-7, D-8, D-13)
- `small`: shape-only tests (2x6 grid, 2 wafers). `medium`: a quick size only. `real` (= sample_data without `placed/`): the owner's scale and the one the acceptance lines and the bench use (30x20 grid, 25 dies, 600 structures per die). `large`: 8 wafers for loading budgets.
- `real` is one csv per wafer (W6, D-45): `sem/LOT01_W01..LOT02_W02, LOT03_W01` (grid; LOT03 rows 2..29), `line/LOT04_W01, W02` (the 1x600 layout, its own folder: mixed with the grid in one collection nothing aligns). Values equal the csv of before; `truth["former"]` maps `LOT01_grid` etc. to the new csv (with pooled inheritance numbers), `truth["csv"]` per csv (lot, wafer, TEM dies per file), `truth["collection"]` the sem/ collection. TEM: the 11 of before (lot and wafer, each pair in one csv) plus `tem/grid_row_by_csv.csv` (Dataset column, no lot or wafer; 4 csv x 12 dies) and `tem/per_csv/<csv>_tem.csv` (die and T only). Tests: `S.former_files(truth, "LOT01_grid")`, `S.sem_files_of` returns a list.
- The shape of before is `awkward/two_wafers.csv` of every preset (LOT08 W01+W02, small geometry, 3432 rows) with `awkward/two_wafers_tem.csv` (24 dies); truth `awkward.two_wafers` (`wafer_names` two_wafers:W01/W02).
- One site per die in every standard preset (LOFO equals LODO); `awkward/multi_site.csv` has two.
- `per_wafer` (`tools/synth/per_wafer.py`, decision D-25): 8 csv of one wafer, care areas `500`/`1000` spelled differently per file, site averages, TEM per wafer, one shifted wafer, two unseen with `truth_by_col`; its truth.json has its own shape (`wafers`, `model`, `checks`). Acceptance E18-E21 run on it (`test_e_per_wafer.py`).
- `per_wafer_edge` (`per_wafer.make(variant="edge")`): per_wafer's cells unchanged plus LAYER_CODE/STAMP/OPERATOR, 5 ERR cells, 2 extra grid rows in one member, the TEM row missing in another; truth key `edge`. E22-E24 run on it (`test_e_edge.py`); E25 on `per_wafer`.
- `by_dataset` (`tools/synth/by_dataset.py`, D-41 to D-46): 6 csv `W01_LE`..`W06_LE` all saying LOT01/W01 on the same 16 dies (per_wafer's `_wafer`), TEM on 6,5,4,4,3,3 dies written three ways (`tem/with_dataset.csv` with `Dataset` and unknown `W07_LE`; `tem/per_csv/<csv>_tem.csv`; `tem/lot_wafer.csv`), RECIPE A/B per die, TOOL per csv, `dup/a|b/SAME.csv`; 13 MB, 3 s. D14, E27, E28 run on it (`test_e_by_dataset.py`).
- Every preset but `per_wafer` and `by_dataset` writes `renamed/` (B9, B10) with the name map in `truth["renamed"]`, and `renamed/images/<LOT>/<WAFER>/S<site>_TOPO<k>.tif`, `S<site>_INT.tif` (B11, D-37: byte copies of the first standard image folder) in `truth["renamed"]["images"]`.
- `placed` (`tools/synth/placed.py`, D-50 part D, D-51): images that match their csv. `placed/csv/LOT05_W01` (um, 1 nm/px, FEI tag, 16-bit, 224 px), `LOT05_W02` (mm, 0.5 nm, no tag, 8-bit, 448), `LOT06_W01` (um, 0.5 nm, turn 90 + flip x, Zeiss tag on odd sites), `LOT06_W02` (mm, 1 nm, ImageJ tag; the other shape: every site under both care areas, for the refusal); the others have LE500 sites 1-4 and LE1000 sites 101-104 (one care area per site number). Images in `placed/images/<LOT>/<WAFER>/`, a ring of unmeasured pads around each grid. Truth key `placed`: per csv and care area the placement (`matrix`, `offset_px`, site shifts), the pixels of every position, the scale candidates, per file gain/offset/levels/tag, `scores` (the planted r right and wrong), `owner_table`. Tests: `test_placed_fixture.py`.
- `sample` = `real` byte for byte plus `placed/`: what sample_data is (`--preset sample`). Tests use `real` or `placed`, never `sample`.
- `tools/synth/many_large.make(out)` (not a preset; E26's large case): 20 csv of 237,780 rows (31 MB, 622 MB in all), TEM on 3-5 dies each; written to a temp folder by the SEMLAB_SLOW test only.

## How to verify
- The role check: `.venv/Scripts/python.exe checks/qa.py` (static scan, then `unittest discover -s tests/e2e -t .`; about 60 s; OK shows `skipped=N` when anything skipped).
- Generator only: `.venv/Scripts/python.exe -B -m unittest tests.e2e.test_fixtures` (identifiability tables of small and real, RidgeCV R2, levels, the `large` timing).
- One acceptance area: `.venv/Scripts/python.exe -B -m unittest tests.e2e.test_d_alignment` (likewise a, b, c, e, f, bench).
- No skip allowed: set `SEMLAB_E2E_STRICT=1`; a missing package then fails, and timing budgets are asserted.
- Slow lines (E26 large case, about 80 s, loads the machine a minute): `SEMLAB_SLOW=1 ... -m unittest tests.e2e.test_e_few_dies.LargeFewDiesTest`, once, on a quiet machine; the check skips it and names the skip.
- A memory peak is measured in a child process of its own (peak working set), never in the test process.
- Bench: `.venv/Scripts/python.exe -B -m tools.bench`; exit 1 only for a miss on a quiet machine. G2/G3 run one App at the owner's scale (about 35 s); G8 has no scenario yet.
- `test_w_sample.py`: E27's sample walk on `real` (whole folder registered, collection of sem/, two TEM ways, Align all, LOWO); with SEMLAB_E2E_CAPTURES it saves each step at 1280x775 and 2048x1152.
- Lines in the window: `tests/e2e/test_w_*.py` drive `App(test_mode=True)`; `SEMLAB_E2E_CAPTURES=<dir>` saves the pixels of each step for main. `test_w_by_dataset.py` (one App per module, classes B, D, E, Z run in name order) holds B13, B14, D13, D14, E27, E28 to E31 (D-48: the top bar's Rows, `app.scope`; each test sets every row back) and D15 (the `kind:` tag walk of every chart shown).
- Numbers of a test moved to a new rule: run it again under the old rule (a scratch runner that pins `wafer_by="ids"` after `scan_source`) and diff the printed numbers.

## Conventions
- Fixtures in tests come from `tests/e2e/_support.fixture(preset)`: generated once per test process in a temp folder, removed at exit. Large fixtures for probes go to the run's scratch folder and are deleted after.
- `_support.need(module, *names)` skips (or fails under STRICT) with a reason naming the package or the missing contract name.
- A TEM file is searched against its own SEM file: `_support.sem_files_of(truth, name)`.
- verify.py maps a point to its cell by rounding onto the designed grid; scores with the contract's pooled per-die centred R2; candidates need max(min_pairs, 3) overlap; LE500 only.
- Level cells in truth.json were measured with every feature and no selection: tests use `SelectionConfig(method="none")` to compare.
- Lines whose UI part has no hook yet (the App test hook arrives in W4) are tested at contract level; the docstring says so.
- Every timing in tests/e2e: `res, dt, base = S.timed(fn, ...)`, then `S.check_budget(self, dt, budget, what, base)` last in the test (or in a subTest): a miss fails on a quiet machine, is skipped as "budget not shown" on a loaded one (window-free baseline: machine CPU % and 1 ms sleep lateness; Windows' quiet lateness is about 15 ms).
- Workspace alignment calls always pass `carearea=` (D-27): with two care areas `None` raises.
- A collection's wafer is its csv by default (D-45): its WAFERID is the csv name, so TEM for a collection comes from `ws.tem_for(tid, collection_id=...)`, never `ws.tem_values` (the stored lot/wafer cells). truth.json's `LOT|W0n` keys go through `PerWafer.ckey` / `cwafer` (read off the frame by SOURCE); one csv alone is `ws.load_sem_dataset(id, carearea=)`; a `_pred.csv` keeps the file's own LOTID/WAFERID; `real`/sample_data cases that mean the old shape set `wafer_by="ids"`.
- A call a role is still building: `S.need_call(owner, name, *params)` skips on its absence only; once it exists a wrong answer fails.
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
- The bash guard refuses `$VAR` paths and relative paths after a `cd`: write absolute literal paths. `sample_data/` is in qa's owned paths (regenerate: `make_fixtures --out sample_data --preset sample`), but other roles' tests read it, some while qa works: generate in scratch, check every old file byte for byte, then add the new files and `os.replace` truth.json; keep the old tree in scratch.
- Closing the app within about 0.5 s of mapping sometimes hangs it (builder-ui); A3 and G1 close after 1.5 s.
- A probe script that makes an App needs `if __name__ == "__main__":`: the process pool spawns workers that re-run an unguarded script (each opened its own App).

## Rules I always follow
- rewrite handoff.md every run; claim nothing without an artifact
- the generator never imports semlab; a fixture change is checked with test_fixtures before anything else
- a timing miss counts only with a quiet idle baseline (p95 under 15 ms); otherwise it is reported as not valid
- a draw of a few tens of ms is timed as the median of 3, with a gc.collect() before each; one sample is not a measurement
- no test, probe or bench window ever on the screen or in the foreground
