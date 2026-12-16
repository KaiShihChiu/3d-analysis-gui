# W6-data-sample: tests/data on the new sample, and two layout findings

For builder-data. Plan item `W6-data-sample`, after qa's `W6-qa-sample`.
Owner, 2026-12-16: `sample_data` is one csv per wafer (requirements.md section 2; D-45).

## State when you start

- qa's W6-qa-sample is integrated: preset `real` writes one csv per wafer (`sem/LOT01_W01`,
  `LOT01_W02`, `LOT02_W01`, `LOT02_W02`, `LOT03_W01`; the line layout in `line/LOT04_W01`,
  `LOT04_W02`), new TEM files (`tem/grid_row_by_csv.csv` with a Dataset column,
  `tem/per_csv/<csv>_tem.csv`), the several-wafers case as `awkward/two_wafers.csv` with
  `awkward/two_wafers_tem.csv`, and `truth.json` with the per-csv wafers and `former` (old csv
  name to new csv).
- **Main regenerated `sample_data` with that preset just before dispatching you.** So five of
  your tests fail at the start: that is expected, and it is the first part of this run.

## 1. The tests that read `sample_data` (qa's list, exact)

qa made each change in a copy of the tree and ran it there (5 failing to 18 passing). Its diff
is the file main names in the prompt (`others_tests.diff`); read it, take what is right, and say
where you did otherwise. Its list, in docs/crew/roles/qa/handoff.md under Requests:

- `tests/data/test_anchor.py` SampleDataTest: scan `sample_data/sem` and `sample_data/awkward`
  only (not `line/`), keep `synth.by_ids(ws)`, home frames from collections of
  `truth["former"][n]["files"]` for LOT01_grid and LOT02_grid under `wafer_by="ids"`. Every
  number stays (grid 32 x 25, spec Row 8 fwd +2, home Row 7 fwd +2, 384 model rows).
- `tests/data/test_output_rowcol.py` SampleDataTest: scan `sem` and `awkward` only; `LOT01_grid`
  becomes `LOT01_W01`. Numbers as before.
- `tests/data/test_single_csv.py` SeveralWafersTest: the csv of two wafers is
  `awkward/two_wafers.csv`, copied into a folder of its own (1,768 LE500 rows; 408 with `dies=`;
  TEM 24 dies, unmatched none).
- `tests/data/test_wafer_by.py`: the several-wafers test on `two_wafers` with `LOT03_W01`;
  `test_four_combinations_on_sample_data` with grid_row matched (24, 0) by default and
  `grid_row_by_csv.csv` (48, 0).
- `tests/data/test_facts_grid.py`: a comment only.

Done when `checks/builder-data.py` is green on the regenerated `sample_data`, and you say for each
test what number changed and what stayed.

## 2. One wafer of the line layout reads as a 1 x 1 grid

`line/LOT04_W02.csv` alone (one wafer of the 1 x 600 line, 25 dies, columns 0.015 apart, jitter
0.005): `position_grid`'s automatic tolerance gives 1 x 1; `LOT04_W01` alone gives 1 x 600. qa
holds it as an expected failure:
`tests.e2e.test_c_features.FeaturesTest.test_C2_a_line_csv_of_one_wafer_reads_its_600_columns`.
Find why one wafer differs from the other (your rule: a short numpy study on the data first, the
numbers quoted), fix the tolerance so both read 1 x 600 and no fixture's grid changes (every
preset, per_wafer_edge included). Done when qa's test shows as an unexpected success (say so to
qa under Requests: the mark is qa's to remove).

## 3. A collection of two layouts gives a wrong alignment with no word

A collection of `sem/` (a 30 x 20 grid) and `line/` (1 x 600) under the same feature names reads
as one 31 x 2 grid and the search returns Column 0 rev +4 (R2 0.463), nothing said (qa's
`mix_probe.log`, named in the prompt). The owner's data may well hold csv of different layouts
under one feature name, so this is a wrong result waiting to happen.

- What is asked: the product notices that the members' layouts of a location group differ (the
  per-member facts have each member's grid: rows, columns, pitch) and says so: a note on the
  collection (`collection_sem` notes, the way "holds N wafers" is said) that names the csv of
  each layout, and the alignment search on such a collection refuses or warns instead of
  returning a fit of a grid that no member has. Say which you chose and why. It costs no table
  read: the facts are there.
- Not asked now: aligning each layout on its own inside one collection. Say under Discovered what
  that would take.
- Done when: the mixed collection gives the note with both layouts' csv named, the search does
  not hand back Column 0 silently, and a collection of one layout says nothing new and is as
  fast as before (quote the time of the note on 20 csv).

## Not in this run

D-48 (the rows condition in the data scope, `docs/briefs/W6-scope-rows.md` part A) is your next
item, `W6-data-scope-rows`: do not start it here.

## Check

`checks/builder-data.py` (limit 300 s), green at hand-back. Tests in the background: no visible
window. Do not commit.
