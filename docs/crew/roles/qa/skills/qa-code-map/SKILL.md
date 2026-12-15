---
name: lessons-qa-qa-code-map
description: Where each fixture, scenario and helper lives in tools/synth, tools/bench and tests/e2e, from the role's own Discovered notes. Use when you need to know which module holds it, before you search for it.
---

# qa-code-map

qa's tools generate the fixtures every role tests on, check them independently, drive the acceptance suite and run the bench. This map says where things are, so a run does not search the tree each time. A run that moves a feature says so under `## Discovered`.

## Do first

- Fixtures: `tools/synth/generate.py` (`PRESETS`, `make_fixtures`), checked by `tools/synth/verify.py` and `tools/synth/levels.py`; CLI `python -m tools.synth.make_fixtures --out sample_data --preset real`.
- Bench: `tools/bench/scenarios.py` (G1-G7, `idle_baseline`, `judge`, `_tk`, `_timed_draw`); `tools/bench/app_driver.py` starts the App.
- Acceptance: `tests/e2e/test_a_limits.py` .. `test_f_images.py`, `test_fixtures.py`, `test_bench.py`, `test_zz_background.py` (A4, runs last).
- Helpers: `tests/e2e/_support.py` (`fixture`, `need`, `tk_root`, `background_kwargs`, `sem_frame`, `tem_values`, `search`, `model_table`).
- Check: `checks/qa.py`, its watcher `checks/_watch.py` (`Watcher`, `background_env`).

## Rules

### Look up the fixture generator and its checks here

- `tools/synth/generate.py`: `PRESETS` (small, medium, real, large); geometries `small_geometry`, `grid_geometry`, `line_geometry`; `_wafer` (SEM rows and TEM truth per wafer, die offset, sites); `TemWriter` (the TEM files), `_tem_rows`, `_write_sem`; profiles `grid_profile` (best of `PROFILE_DRAWS`), `line_profile`, `noiseless_worst`, `_grid_windows`, `small_profile_check`; `_small_like`, `_real`, `_large`, `_images`, `_multi_site`; `make_fixtures(out, preset, seed)`.
- `tools/synth/verify.py`: the independent numpy alignment check, `group_a_cells(sem, feature, carearea, layout)`, `read_tem`, `candidates(..., only=)`, `check_tem`, `spec_r2`, `true_pairs`.
- `tools/synth/levels.py`: `tables`, `four_cells` (the independent STR/DIE check).
- `tools/synth/images.py` (`image_name`, `write_site_images`), `tools/synth/awkward.py` (`write_awkward`): images and the awkward cases.

Why: builders and qa both read truth.json; a fixture changed without its check in verify.py or levels.py breaks the independence the acceptance tests rely on.

Example: a new TEM case is written in `_real` with its expected spec in truth.json and checked by `check_tem` before any e2e line uses it.

### Look up the bench here

- `tools/bench/scenarios.py`: `SCENARIOS` G1 startup, G2 stall during work, G3 tab switching, G4 drawing, G5 alignment per real TEM file, G6 supersede, G7 `g7_scale`; `idle_baseline`, `judge`, `within`, `stub`, `need`; `_tk(size)` (background root), `_resize`, `background_kwargs`, `CREATE_NO_WINDOW`, `_timed_draw` (median of 3), `_drawn`.
- `tools/bench/__main__.py`: CLI (`--preset real` by default, `--png-dir`).
- `tools/bench/app_driver.py`: starts `python -m semlab` with a Tk hook that records the mapping, prints `E2E_AT x,y`, and closes through WM_DELETE_WINDOW (A3, G1).

Why: every bench root and child must go through `_tk` and `background_kwargs`; a new scenario that builds its own root shows a window.

Example: a G8 scenario takes `root = _tk("900x640")`, draws through `_timed_draw`, and reports with `within(...)`.

### Look up the acceptance suite and its helpers here

- `tests/e2e/_support.py`: line-buffered stdout, `STRICT` (SEMLAB_E2E_STRICT turns skips into failures), `fixture(preset, seed)`, `need(module, *names)`, `tk_root(size)`, `background_kwargs(env)`, `sem_files_of`, `sem_frame(..., files=)`, `tem_values`, `search`, `group_alignments`, `model_table(..., files=)`.
- `tests/e2e/test_d_alignment.py` `ProjectReuseTest` (D6-D10); `tests/e2e/test_e_model.py` `LevelTest` (E8-E12); `tests/e2e/test_zz_background.py` (A4: Watcher on the own pid, `background.capture`).
- Facts: `semlab.ui.background.capture` of an off-screen window shows Tk widgets but not Canvas items (a chart's area comes back one colour) until W3-ui-cloak; truth.json holds `project`, `inherits`, `inherited_r2`, `own_best` per SEM file.

Why: the e2e lines check the contract through these helpers; a new line written without them drifts from the others.

Example: a new D-line builds its frame with `sem_frame(data, root, truth, files=sem_files_of(truth, "grid_row"))` and its search with `search(...)`.

## Before hand-back

- If a run moved or added a feature named here, list it under the handoff's `## Discovered`, so the steward updates this map.

## References

- `references/lessons.md`: a marker only; this skill cites no lesson (D-62).
