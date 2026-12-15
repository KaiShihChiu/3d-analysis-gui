# W5-qa-by-dataset: the owner's data as a fixture, and the acceptance lines that read it

For qa. Plan item `W5-qa-by-dataset`; it answers E-332. Owner, 2026-12-15 (requirements.md section
2, the last three bullets); decisions D-41 to D-46. Acceptance lines B13, B14, D13, D14, E27, E28.

This run is **part 1 only**, with the package-level tests written and skipped where the call does
not exist yet. builder-data is building `wafer_by`, the TEM `DATASET` column, `assign_tem`,
`tem_for` and `only=(axis, None)` right now (contracts 1.4, 1.5 point 10, 1.8), so `semlab/data` is
half-changed while you work and tests/e2e will fail on it for reasons that are not yours.

## Part 1: preset `by_dataset`

What the owner's data looks like, said by the owner: one csv is always one wafer; the WAFERID
cells do not tell the csv apart; a TEM file may hold only the die and the T columns.

- N csv (6 will do), each one wafer, **all saying the same LOTID and WAFERID**, the same dies, two
  care areas, the features of the `per_wafer` preset with its planted relation and its planted
  TEM row, direction and offset. One wafer's relation differs a little, as in `per_wafer`, so
  LOWO means something. Dataset names that differ only as a user's would (`W01_LE.csv` ...).
- A metadata column of two values (`RECIPE`: A on some dies, B on others, the same split in every
  csv) and one metadata column constant per csv (`TOOL`), for E28 and the role list.
- TEM, the same values three ways: `tem/with_dataset.csv` (a Dataset column naming each csv, and
  one row group naming a csv that does not exist), `tem/per_csv/<csv name>_tem.csv` (die and T
  columns only: to be assigned to its csv), `tem/lot_wafer.csv` (lot and wafer only: ambiguous by
  construction, every csv says the same).
- `truth.json`: the planted alignment, the coefficients, the die lists per csv, the expected
  matched counts for each of the three TEM forms, the csv name that does not exist, and the row
  counts per `RECIPE` value and care area.
- Two csv of the same name in two folders (`dup/a/SAME.csv`, `dup/b/SAME.csv`) for B13.
- Small: the whole set under 15 MB and written in a few seconds; a `--preset by_dataset` of
  `tools.synth.make_fixtures`; a copy under `sample_data/by_dataset/` only if `sample_data` is
  written by a preset of its own (do not regenerate `sample_data` in this run: other roles read
  it).

## Package-level tests (written now, each skipped with the missing call named)

D13 (`only=("row", None)` finds Auto's row with the same score; `("col", None)` lists no row),
D14 (Dataset column matched csv by csv; the unknown name said and matched to nothing; assigned
files matched to their csv only; `assign_tem` moves rows; the alignment after assignment equals
the one with lot and wafer on `per_wafer`), E27 (default collection keeps every row, N wafers
named by the csv, LOWO N folds, LOFO per csv never holds out the same site number of two csv
together, R2 above 0.9; `wafer_by="ids"` keeps one csv's rows and says so). They find a chart
through `chart.shown` where they show one (E-332). A test skipped for a missing call must fail
once the call exists and the behaviour is wrong: skip on `AttributeError`/`TypeError` of the call
itself, never on a wrong answer.

## Not in this run

The window tests of B13, B14, E27, E28 (after builder-ui's parts), the rest of W4-acceptance, and
G2/G3 (paused by the owner). Your check will be run by main when builder-data has handed back.
