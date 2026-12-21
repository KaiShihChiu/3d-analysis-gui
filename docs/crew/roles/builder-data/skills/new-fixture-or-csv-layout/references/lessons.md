# Lessons behind lessons-builder-data-new-fixture-or-csv-layout

## L-42 — 2026-12-14 — [crew-builder-data] With no name map the renamed SEM csv was sniffed as a TEM ta
- What: [crew-builder-data] With no name map the renamed SEM csv was sniffed as a TEM table (DIE_X/DIE_Y read as the die pair), against acceptance B9's "other csv" => rule: run every new fixture through sniff_csv before relying on its class
- Why: sniffing guesses a csv's kind from its header and first rows; a renamed SEM csv had a DIE_X/DIE_Y pair that read as TEM's die columns, so every test built on "this is a SEM file" would have tested the wrong path (acceptance B9 wants "other csv")
- How to apply: for each new case in tests/data/synth.py (or a qa fixture), assert `sniff_csv(path).kind` first; the guard for wide tables whose dies repeat is `_dies_repeat` in `semlab/data/semcsv.py`; a fixture with fewer than 4 preview rows or one row per die still sniffs as TEM
- Rule: Run every new fixture or csv layout through sniff_csv and assert its class before relying on it
- Source: handoff-rule of run 20261214-215515-c3e7dd#354be5faab

## L-81 — 2026-12-15 — [crew-builder-data] A fixture with exact positions and two blocks (a second site
- What: [crew-builder-data] A fixture with exact positions and two blocks (a second site 30 units away, spacing 5) made the gap rule take the spacing for jitter, and a 4-die fixture with one extra site biased the pitch fit => rule: give a new position fixture a small seeded jitter and either enough dies or die-relative positions, and check its grid shape (rows x cols) before asserting values
- Why: exact positions in two blocks (a second site 30 units away, spacing 5) made the gap rule take the spacing for jitter, and a 4-die fixture with one extra site biased add_local_coords' pitch fit (test_enters) (run 20261215-001934-75986c)
- How to apply: give a new position fixture a small seeded jitter and either enough dies (as `synth.Real`) or die-relative positions, and assert the grid shape (rows x cols of `position_grid`) before asserting values
- Rule: Give a new position fixture a small seeded jitter and enough dies or die-relative positions, and assert its grid shape first
- Source: handoff-rule of run 20261215-001934-75986c#c7916da299

## L-241 — 2026-12-15 — [crew-builder-data] The data suite reached 233 s of the check's 240 s because 6
- What: [crew-builder-data] The data suite reached 233 s of the check's 240 s because 6 tests each wrote a 7 s qa fixture => rule: share read-only generated fixtures once a process (synth.fixture_tree) and time the suite with timing.py before adding a heavy test
- Why: in W5-data-wafer-by the data suite reached 233 s of the check's limit then (240 s; `test_seconds=300` in checks/builder-data.py since) because six tests each wrote a per_wafer qa tree of about 7 s. `synth.fixture_tree(preset)` writes each tree once a process, and the suite fell to 202 s.
- How to apply: read a generated tree through `synth.fixture_tree(preset, seed)` (read only; a test that changes a file writes its own), time the suite per test with a scratch timing script before adding a test that writes a fixture of seconds, and quote the suite's time against `test_seconds` in checks/builder-data.py.
- Rule: Share read-only generated fixtures once a process and time the suite before adding a heavy test
- Source: handoff-rule of run 20261215-162307-34b8cc#c5f41c012d

## L-407 — 2026-12-18 — [crew-builder-data] A real job given the wrong polarity refused the csv ("Cannot
- What: [crew-builder-data] A real job given the wrong polarity refused the csv ("Cannot tell which way the csv's rows run") so a polarity change could not be a real-job variant => rule: for a setting the job validates against the data, give the real result the other value with `dataclasses.replace`, and say so in the test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-074036-e932a8#7a7bae5b75

## L-433 — 2026-12-18 — [crew-builder-data] Two tools.synth trees (8 and 16-bit, same csv names) scanned
- What: [crew-builder-data] Two tools.synth trees (8 and 16-bit, same csv names) scanned into one workspace left every dataset without linked image rows (`_site_image_rows` empty) => rule: a test that needs two fixture trees with the same csv names takes one workspace per tree and passes records (an `ImageRecipe`) between them.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-202803-65cb91#d4b2f82efc

## L-438 — 2026-12-18 — [crew-builder-data] A fixture workspace of qa's preset shows no image channels u
- What: [crew-builder-data] A fixture workspace of qa's preset shows no image channels until `summarise_sem` links the csv's image folders => rule: a test that reads a csv's channels calls `summarise_sem(did)` first and takes site numbers from `site_channels`, not from assumption.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-215607-19b24b#71eb65fa20

## L-478 — 2026-12-21 — [crew-builder-data] main's guess and my first conclusion both named a shape, not
- What: [crew-builder-data] main's guess and my first conclusion both named a shape, not the owner's: I tested a separate average group, which never leaves [cut here: 7 of 406 characters] => rule: when the owner states a fact about the data, build the fixture from every fact (here: other features -999 on the centre row AND the average's column filled elsewhere) and probe each candidate shape before the hand-back says what a fix covers.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-180835-9eda33#31b5e5af0a
