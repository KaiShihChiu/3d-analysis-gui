---
name: lessons-qa-fixture-design
description: Use when you design, change, reshape or regenerate a synthetic fixture, a TEM profile, a preset or truth.json, or set a recovery bar on them.
---

# fixture-design

A fixture is the ground truth every role tests against. If it is ambiguous by design, if an effect or a condition column added to it changes what a bar measures, if it holds only the tidy columns a sampled guess reads right, or if its shape changes and nobody walks the flow on it, the acceptance tests pass or fail for reasons that have nothing to do with the product.

## Do first

- Before calling a fixture right, score it in the independent numpy check (`tools/synth/verify.py`) over every series kind the contract lists: rows, 2-cell columns, every offset and both directions.
- For every designed profile and every TEM length, compute the noiseless worst wrong-window r2 and keep it well under the true one; record it in truth.json.
- An added effect or condition column: rerun the recovery bars with the features that carry it, and cross the column with the TEM dies per csv.
- Give the fixture the columns a sampled or first-rows guess would misread, with the role each should get in truth.json.
- A changed shape: walk the default flow in the window (`test_w_sample.py`), and give every scenario of an old csv a collection of the new ones.
- A check that moves positions by a pitch: draw the pattern on past them, or count the share that leave it; regenerate sample_data in scratch and merge by hash.

## Rules

### Score every series kind, every TEM length and every moved position of a designed fixture in the numpy check before setting a bar or calling it right

Run the independent check over everything the contract lists, not only the main case, and choose profiles by their noiseless worst wrong window, so ambiguity is designed out rather than discovered by the builders. When a check moves positions (one pitch off, a turn, a flip), count the share of moved positions that leave the drawn pattern, or draw the pattern on past the measured positions, before the bar is set.

Why: 2-cell columns of an "independent" row first scored a pooled R2 of 0.73, which would have broken D2; tem_short's reversed window had a noiseless r2 of 0.95 (margin 0.07); random grid profiles reached about 0.57 against a wrong window. In `placed`, the smooth feature's "same score one pitch off" read r 0.02 to 0.39, because on a 6 x 4 grid a quarter of the shifted ROIs fell on background: the bar measured the grid's edge.

Example: `tools/synth/verify.py` `candidates(cells, tem, min_pairs=3, only=None)` covers rows, 2-cell columns, offsets and directions; `tools/synth/generate.py` `grid_profile(seed)` keeps the best of `PROFILE_DRAWS = 24` draws by `noiseless_worst(profile, _grid_windows())` and writes `worst_wrong_noiseless` to truth.json (0.47 on the grid, 0.14 on the line); `per_wafer.profiles(seed)` does the same over its own windows, and `many_large` reuses `grid_profile(seed)`. `tools/synth/placed.py` `_ring(layout)` draws one ring of unmeasured pads around each grid (truth `unmeasured_pads`).

Lessons: L-17, L-18, L-41, L-300

### Regenerate a shared fixture folder in scratch, compare every old file by hash, then add the new files and os.replace truth.json

sample_data is read by other roles' checks while they run. Never delete or move it away to regenerate it: build the new preset in the run's scratch folder, compare every file the old folder has by hash (they must be byte-identical unless the change is meant), copy in only the new files, and `os.replace` truth.json last. Keep the old folder in scratch until main says otherwise.

Why: in W8-qa-image-fixture builder-ui ran full tests/ui against sample_data while qa had to add `placed/`; a moved folder would have failed builder-ui's run for a reason not its own.

Example: `python -m tools.synth.make_fixtures --out <scratch>/sample_new --preset sample`, sha1 of the 416 old files equal, `placed/` (4 csv, 140 images) copied in, truth.json replaced by `os.replace`.

Lessons: L-301

### When a fixture adds an effect or a condition column, recheck every recovery bar with the features that carry it and cross the column with the TEM dies per csv

List the features that carry each effect and rerun the recoveries the acceptance lines assert, with and without them; a bar set before the effect measures a different fixture after it. A condition column (RECIPE, TOOL, any metadata a rows filter reads) is crossed with the TEM: write in truth.json the TEM dies or values per csv and per value, and assert in `tests/e2e/test_fixtures.py` that every value has TEM in every csv a line needs it in.

Why: the die-wide offset d ~ N(0, 0.6) went into GLR_HGT_L0 (+0.5d) and TEM (+0.75d) only, so the grid_row RidgeCV R2 on FSW and BSW alone fell to 0.879 below its old bar. by_dataset's first RECIPE split by die parity put the TEM dies of four of six csv all on B, because the TEM dies follow the radius ranking; an E28 filter RECIPE = A would have found no TEM there.

Example: after a change to `_wafer` or `_real` in `tools/synth/generate.py`, recompute E2/E8-E12 and D6-D10 numbers in a scratch study with `tools/synth/levels.py` `tables` / `four_cells`, then set the bars in tests/e2e and the values in truth.json in the same run. by_dataset's RECIPE is A on die indices 2, 5, 8, 11 and 14, so every csv has TEM on both values (truth `tem_sites`, `n_tem_values_by_recipe`; `ByDatasetFixtureTest`).

Lessons: L-39, L-234

### Give a fixture the columns a sampled or first-rows guess would misread, with their roles in truth.json

Real csv carry columns that look like one thing in their first rows and another further down. Put them in the fixture on purpose, record in truth.json the role each should get, and let the acceptance line assert those roles over the whole file.

Why: only per_wafer's NOTE column (text on a few rows, empty in its first 50) showed that the loader decided roles from a 50-row sample: NOTE became an all-NaN feature and the inference output dropped the file's text (E21, D-28). D-33's whole-file roles came from that fixture.

Example: `tools/synth/per_wafer.py` `META = ["RECIPE", "NOTE"]`; the `per_wafer_edge` variant adds `EDGE_COLUMNS` LAYER_CODE (codes `0500`/`0510`/`0520`), STAMP (a timestamp) and OPERATOR (numbers on the first `OPERATOR_NUMERIC = 600` rows, then words), and 5 ERR cells in `ERR_FEATURE`; truth key `edge` holds the roles E22 asserts.

When a sub-pixel bar is set on true positions (a 0.5 px refinement bar, say), give those positions fractional pixel offsets: with integer pitches and integer offsets every true centre falls on a .0 or .5 pixel, and rounding alone would meet the bar.

Why (L-316): the image fixture's integer pitches and offsets put every true centre on .0 or .5, so a 0.5 px bar would have passed with no refinement at all.

Lessons: L-97, L-316

### Name a profile by the axis it runs along, test a flip by enumerating every turn and flip, and assert each level of a fixture with input error against its own truth

Before a test's count or profile goes into a verdict, check it against one number the truth states. `im.mean(axis=1)` is the profile down the rows, so the x profile is the mean over axis 0. A flip is tested by enumerating every turn and flip and requiring one matrix to fit, never by comparing with an assumed "unflipped" order: with y up the image, the rows are mirrored with no flip at all. On a fixture with input error (errors in variables on the pin's scale), assert each level (scale, level-2 grid, refined point, offset at the centre) against its own truth before naming a product fault.

Why: qa's own profile test read (11, 8) against the truth's (8, 11); the first flip test failed on the row order of the csv; the csv's markers asserted against csv_px on `placed_approx` gave 8 to 9 px, and the cause was the pin's scale, not the order or the reference. Each time the fault was qa's, found by checking against the truth first.

Example: x profile = `im.mean(axis=0)`, compared with the one count `truth.json` states for the fixture before any verdict; a flip test tries every turn and flip against the markers and asks that one fits (`tests/e2e/test_w_place.py` reads the stored `Placement` turn and flip against truth's `turn_deg` and `flip`, as in C1).

Lessons: L-315, L-317, L-359

### When a fixture's shape changes, walk the default flow on it in the window and give every scenario of an old csv a collection of the new ones

A change of shape (files per folder, csv per wafer, a new TEM form) changes what the product reads with no choice touched. Before calling the fixture right or asking main to regenerate sample_data, walk the default flow on it in the window, cloaked: register the folder, a collection with nothing touched, the TEM, Align all, a LOWO run, and compare with truth.json. Every bench scenario and test that used an old csv gets a collection of its new csv, never the first new csv, so the wafer count it relied on stays.

Why: in W6-qa-sample the first walk with the line csv in sem/ aligned to Column 0 rev +4 (R2 0.463) instead of Row 7: a collection of two layouts reads one 31 x 2 grid; the old sample never showed it because its TEM matched nothing on ALL_SEM. With the line moved to `line/` the walk found Row 7 fwd +2, R2 0.8965, as truth says. G2 moved to one new csv (LOT01_W01) could not start its LOWO run (one csv is one wafer, D-45), a lost check run of 474 s.

Example: `real` (`generate.py` `REAL_CSV`) writes `sem/LOT01_W01` ... `LOT03_W01` and `line/LOT04_W01`, `LOT04_W02`; `tests/e2e/test_w_sample.py` walks it; G2 makes the collection LOT01 of `LOT01_W01` + `LOT01_W02`, and tests reach the csv of a former file through `S.former_files(truth, "LOT01_grid")` (truth key `former`). The shape of before stays in `awkward/two_wafers.csv` (truth `awkward.two_wafers`).

Lessons: L-264, L-266

### When a fixture's image grows, draw the addition apart and compare old and new truth per key with csv hashes before claiming unchanged

Draw the added part (an anchor strip, say) with its own blur and its own random stream, so the old pixels keep their noise. Then compare the old and new truth lists per key and the csv hashes, list what moved and why, and only then write "unchanged".

Why: a grown image changes every stored pixel's noise draw even when the pattern is drawn identically, so the stored scores moved while the noiseless ones and all truth points stayed. (A stub: the Why is read from its What.)

Example: after the anchor strip was added, qa listed the truth keys that moved against the old truth.json and the csv sha1s, with the cause, instead of saying the fixture was unchanged.

Lessons: L-374

### Before planting a winner (image beats csv, a feature the product must align), measure each reader's r with the driver in the first generation and the product's search on every csv, then set the plant's strength

When a test says "the image beats the csv column", measure each reader's r with the planted driver in a numpy study in the first run of the generator, and lower the image noise until the planted gap is at least 0.1, not after the tests are written. When the product must align the plant's TEM, run its search on each csv (not only the planted r) before fixing the strength; a column cut needs the feature r above about 0.6.

Why: the csv's GL (kept unchanged) reads the line's true brightness with less noise than the image, so a TEM planted on the true brightness favours GL (GL 0.96 to z, image 0.5): the winner must be planted on what it can see. With fsw's noise the image read the signal at r about 0.57 against GL 0.74, so "the image beats GL" first failed; the image noise went to 0.4 x fsw's. A first plant with GL r 0.3 to 0.5 left the alignment search finding the right column on one csv of three. (Stubs: the Why is read from their What.)

Example: the generator's first run prints GL r and image r against the planted driver for each csv; the plant's strength is set from those numbers, then truth.json and the bars follow.

Lessons: L-384, L-385, L-399

### To make two validations differ, plant the unseen component at the group level left out and print both RMSE from the first generation

LOWO and LODO of a one-feature model differ by little whatever the between-wafer and between-die parts, because the model has no group term. Plant the unseen component at the level of the group that is left out, and do not expect the groups' sizes alone to do it.

Why: the difference was 4 % at first and 8 % after raising U_w, still small, because nothing in the model carries a group term. (A stub: the Why is read from its What.)

Example: the generator prints LOWO and LODO RMSE side by side in its first run, and the planted component is moved until the gap the line asserts shows.

Lessons: L-400

## Before hand-back

- The handoff quotes, per TEM file, the true r2 and the noiseless worst wrong window, and the recovery bars rechecked.
- truth.json holds `worst_wrong_noiseless` for every designed profile, the expected role of every awkward column, and the TEM per csv and per condition value.
- A changed shape was walked in the window (the test or the walk's log named), and every scenario of an old csv runs on a collection.
- If the generator changed, sample_data (preset `sample`: `real` plus `placed/`, 560 files, about 100 MB, 13.3 s) is regenerated in scratch and merged by hash as the rule above says, never deleted under another role's run.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
