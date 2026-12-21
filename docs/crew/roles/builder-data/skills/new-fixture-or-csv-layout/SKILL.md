---
name: lessons-builder-data-new-fixture-or-csv-layout
description: "Use when you add a fixture, a csv layout or a heavy test over a generated tree: open it before the first assert, since a fixture that sniffs as another kind tests the wrong path and one written per test overruns the check."
---

# new-fixture-or-csv-layout

The scan guesses a csv's kind (sem_csv, tem_csv, other_csv) from its header and first rows. A new fixture is easy to assume into a kind; if the sniffer reads it otherwise, every test built on it exercises the wrong path.

## Do first

- For each new fixture or layout, assert `sniff_csv(path).kind` first, with and without a `NameMap`.
- Check the shapes the sniffer is weak on: fewer than 4 preview rows, one row per die, a DIE_X/DIE_Y pair.
- Build fixtures from `tests/data/synth.py` helpers (`Real`, `renamed_sem`, `renamed_name_map`, `project_csvs`) rather than new writers.
- When qa ships the same case under tools/synth, sniff qa's file too; note in the handoff whether it was run.
- A position fixture gets seeded jitter and enough dies (or die-relative positions); assert its grid shape first.
- A tools.synth tree comes from `synth.fixture_tree(preset)` (once a process, read only); time the suite before a heavy test.

## Rules

### Run every new fixture or csv layout through sniff_csv and assert its kind before building on it

Make the kind the first assert of the new fixture's test. If the sniffer disagrees with the acceptance criterion, fix the sniffer's guard (and say so as a departure), not the fixture.

Why: with no name map, the renamed SEM csv was sniffed as a TEM table, its DIE_X/DIE_Y read as the die pair, against acceptance B9's "other csv". Tests written on the assumption that it was SEM would have passed on the wrong path.

Example: `semlab/data/semcsv.py` `_dies_repeat` makes a wide table whose die keys repeat (fewer distinct dies than half the preview rows, at least 4 rows) `other_csv`; tests/data/test_names.py asserts the kind of `renamed_sem(...)` with and without `renamed_name_map()`.

Lessons: L-42

### Give a new position fixture a small seeded jitter and enough dies or die-relative positions, and assert its grid shape first

Exact positions and few dies are not what the owner's files look like, and the gap rule and the pitch fit read them differently. Add a small seeded jitter, use enough dies (as `synth.Real`, grid 30 x 20) or write die-relative positions, and assert the grid shape (rows x cols of `position_grid`) before asserting any value.

Why: exact positions in two blocks (a second site 30 units away, spacing 5) made the gap rule take the spacing for jitter, and a 4-die fixture with one extra site biased `add_local_coords`' pitch fit, so the values asserted were of a grid the fixture did not mean.

Example: tests/data/test_enters.py writes the owner's site-average shape with die-relative positions (`write_csv(path, coincide)`) after the 4-die fit went wrong.

Lessons: L-81

### Share read-only generated fixtures once a process and time the suite before adding a heavy test

Read a tools.synth tree through `synth.fixture_tree(preset, seed)`: it writes each (preset, seed) once a test process and removes it at exit, and gives a copy of the truth. Treat the tree as read only; a test that changes a file writes a tree of its own. Before adding a test that writes a fixture of seconds, time the suite per test (a timing script in scratch, written again each run) and quote the total against `test_seconds` in checks/builder-data.py.

Why: in W5-data-wafer-by the data suite reached 233 s, close to the check's limit then (240 s; `test_seconds=420` now), because six tests each wrote a per_wafer qa tree of about 7 s. With `fixture_tree` and one test on care area 1000 for the flow, the suite ran 202 s for 310 tests; W6 brought it to 294 s of a 300 s limit on a loaded machine before the limit moved, and 264 s for 336 tests after D-48.

Example: tests/data/test_single_csv.py `ByDatasetPresetTest`, test_meta_filter.py and test_scope_rows.py read `synth.fixture_tree("by_dataset")`; tests/data/test_wafer_by.py reads the per_wafer trees the same way. sample_data is one csv per wafer since W6 (qa's); a test that needs one csv of two wafers copies `awkward/two_wafers.csv` into a folder of its own (test_single_csv `SeveralWafersTest`).

Lessons: L-241

### For a setting the job validates against the data, give the real result the other value with dataclasses.replace, and say so in the test

A real job refuses a setting the data contradicts, so such a setting cannot be a real-job variant. Take the real result and give it the other value with `dataclasses.replace`, and say in the test that this is what it does.

Why: a real job given the wrong polarity refused the csv ("Cannot tell which way the csv's rows run"), so a polarity change could not be a real-job variant. The archive holds only the What of L-407 so far.

Example: run 20261218-074036-e932a8: the polarity variant is the real result with `dataclasses.replace(result, ...)`, not a second job run.

Lessons: L-407

### Two fixture trees with the same csv names get one workspace each; link a csv's images before reading its channels

A test that needs two tree fixtures with the same csv names (an 8-bit and a 16-bit tools.synth tree) takes one workspace per tree and passes records (an `ImageRecipe`) between them. A test that reads a csv's channels calls `summarise_sem(did)` first and takes site numbers from `site_channels`, not from assumption.

Why: (L-433, L-438 are stubs) two trees scanned into one workspace left every dataset without linked image rows (`_site_image_rows` empty); a fixture workspace of qa's preset shows no image channels until `summarise_sem` links the csv's image folders.

Example: run 20261218-202803-65cb91 (two trees) and run 20261218-215607-19b24b (channels) each hit it.

Lessons: L-433, L-438

### When the owner states a fact about the data, build the fixture from every fact and probe each candidate shape

Build the fixture from every stated fact (here: other features -999 on the centre row AND the average's column filled elsewhere), and probe each candidate shape before the hand-back says what a fix covers.

Why: (L-478 is a stub) the main's guess and the first conclusion both named a shape that was not the owner's; a separate average group was tested and never left the data as stated.

Example: run 20261221-180835-9eda33 rebuilt the fixture from both facts of the owner's data.

Lessons: L-478

## Before hand-back

- Each new position fixture asserts its grid shape before its values.
- A test that reads a tools.synth tree takes it from `synth.fixture_tree`; the suite's time is quoted against `test_seconds`.
- Each new fixture has a kind assert; the handoff says whether qa's version of the case (tools/synth) was sniffed too.
- `py -3.12 -I checks/builder-data.py` is OK, and tests/data under `.venv` too.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- The data-code-map skill lists where sniffing, name maps and the fixtures live.
