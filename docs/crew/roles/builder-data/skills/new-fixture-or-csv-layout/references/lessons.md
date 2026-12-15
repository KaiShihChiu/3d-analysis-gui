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
