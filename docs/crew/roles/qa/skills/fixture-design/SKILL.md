---
name: lessons-qa-fixture-design
description: Use when you design, change or regenerate a synthetic fixture, a TEM profile, a preset or truth.json, or set a recovery bar on them.
---

# fixture-design

A fixture is the ground truth every role tests against. If it is ambiguous by design, if an effect added to it changes what a bar measures, or if it holds only the tidy columns a sampled guess reads right, the acceptance tests pass or fail for reasons that have nothing to do with the product.

## Do first

- Before calling a fixture right, score it in the independent numpy check (`tools/synth/verify.py`) over every series kind the contract lists: rows, 2-cell columns, every offset and both directions.
- For every designed profile and every TEM length, compute the noiseless worst wrong-window r2 and keep it well under the true one; record it in truth.json.
- When an effect is added that only some features carry, rerun every recovery bar with and without those features and update bars and truth.json together.
- Give the fixture the columns a sampled or first-rows guess would misread, with the role each should get in truth.json.
- Quote the numbers in the handoff; regenerate `sample_data/` with `--preset real` (seed 7) when the generator changes.

## Rules

### Score every series kind and every TEM length of a designed fixture in the numpy check before calling it right

Run the independent check over everything the contract lists, not only the main case, and choose profiles by their noiseless worst wrong window, so ambiguity is designed out rather than discovered by the builders.

Why: 2-cell columns of an "independent" row first scored a pooled R2 of 0.73, which would have broken D2; tem_short's reversed window had a noiseless r2 of 0.95 (margin 0.07); random grid profiles reached about 0.57 against a wrong window.

Example: `tools/synth/verify.py` `candidates(cells, tem, min_pairs=3, only=None)` covers rows, 2-cell columns, offsets and directions; `tools/synth/generate.py` `grid_profile(seed)` keeps the best of `PROFILE_DRAWS = 24` draws by `noiseless_worst(profile, _grid_windows())` and writes `worst_wrong_noiseless` to truth.json (0.47 on the grid, 0.14 on the line); `per_wafer.profiles(seed)` does the same over its own windows, and `many_large` reuses `grid_profile(seed)`.

Lessons: L-17, L-18, L-41

### When a fixture adds an effect only some features carry, recheck every recovery bar with those features

List the features that carry each effect and rerun the recoveries the acceptance lines assert, with and without them; a bar set before the effect measures a different fixture after it.

Why: the die-wide offset d ~ N(0, 0.6) went into GLR_HGT_L0 (+0.5d) and TEM (+0.75d) only, so the grid_row RidgeCV R2 on FSW and BSW alone fell to 0.879 below its old bar.

Example: after a change to `_wafer` or `_real` in `tools/synth/generate.py`, recompute E2/E8-E12 and D6-D10 numbers in a scratch study with `tools/synth/levels.py` `tables` / `four_cells`, then set the bars in tests/e2e and the values in truth.json in the same run.

Lessons: L-39

### Give a fixture the columns a sampled or first-rows guess would misread, with their roles in truth.json

Real csv carry columns that look like one thing in their first rows and another further down. Put them in the fixture on purpose, record in truth.json the role each should get, and let the acceptance line assert those roles over the whole file.

Why: only per_wafer's NOTE column (text on a few rows, empty in its first 50) showed that the loader decided roles from a 50-row sample: NOTE became an all-NaN feature and the inference output dropped the file's text (E21, D-28). D-33's whole-file roles came from that fixture.

Example: `tools/synth/per_wafer.py` `META = ["RECIPE", "NOTE"]`; the `per_wafer_edge` variant adds `EDGE_COLUMNS` LAYER_CODE (codes `0500`/`0510`/`0520`), STAMP (a timestamp) and OPERATOR (numbers on the first `OPERATOR_NUMERIC = 600` rows, then words), and 5 ERR cells in `ERR_FEATURE`; truth key `edge` holds the roles E22 asserts.

Lessons: L-97

## Before hand-back

- The handoff quotes, per TEM file, the true r2 and the noiseless worst wrong window, and the recovery bars rechecked.
- truth.json holds `worst_wrong_noiseless` for every designed profile and the expected role of every awkward column.
- `sample_data/` regenerated with the `real` preset if the generator changed (about 8 s, 278 files).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
