# W6-qa-sample: the sample data is one csv per wafer

For qa. Plan item `W6-qa-sample`, after `W5-qa-d45`.
Owner, 2026-12-16 (requirements.md section 2): "regenerate sample_data as one csv, one wafer".
Decision D-45 (one csv is always one wafer). Inbox E-134 and E-329 (the older requests to
regenerate `sample_data`, which also gains `renamed/`).

## Why

`sample_data` (preset `real`) holds two grid csv, each with wafers W01 and W02. The owner's data
is never of that shape, so the first thing a user opens shows wafers named `LOT01_grid:W01`, a TEM
file that matches 0 of 24 dies under the default, and a line that asks them to assign TEM. The
sample must show the product on the owner's shape.

## What is asked

1. Preset `real` writes **one csv per wafer**: the csv's name is the wafer's name (say
   `LOT01_W01.csv`, `LOT01_W02.csv`, `LOT02_W01.csv`...; choose names a user would have), the csv
   holds one LOTID / WAFERID, and the TEM of the sample finds its csv without the user's help: a
   TEM file with a DATASET column, and one TEM file per csv for the "Assign to csv..." way. Keep
   what the sample has beside that: the care areas, the location groups, the awkward csv, the
   images, `renamed/`, `truth.json` (with the new names and counts).
2. The shape of before does not vanish: D-45 must still handle a csv of several wafers
   (`name:id`). Keep it as one small file under `awkward/` (or a preset of its own), and say in
   `truth.json` what it is.
3. List **every test of every role that reads `sample_data`** and what each expects of the old
   shape (`grep -rn sample_data tests tools checks`: tests/data test_anchor, test_facts_grid,
   test_output_rowcol, test_single_csv, test_wafer_by; tests/ui test_images; tests/e2e). Change
   your own (tests/e2e, tools/). For the others write, test by test, what must change and the new
   names and numbers it can take from `truth.json`: that list is the brief of builder-data's and
   builder-ui's follow-up, so it has to be exact. Put it under Requests.
4. Do **not** overwrite `sample_data` itself: generate into a folder of your scratch and prove the
   preset there. Main regenerates `sample_data` when the other roles' tests are ready, so nobody's
   check fails in between.
5. Acceptance E27 says what the window shows on `sample_data`: rewrite it for the new shape (TEM
   matched for every die with TEM, no assignment asked), and prove it by a walk on your generated
   folder, captures at both sizes.

## Done when

- The preset generates in the time of before (say it), `truth.json` carries the per-csv wafers,
  and a window walk on it shows: collections with one wafer per csv, TEM matched without a
  question, an alignment found, a LOWO run. Quote the numbers.
- `checks/qa.py` green. Tests in the background: no visible window, no take of the foreground.
