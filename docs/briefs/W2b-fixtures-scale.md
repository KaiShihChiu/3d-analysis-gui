# qa W2b-fixtures-scale: Fixtures at the owner's scale: the real preset, one site per die, multi_site

Your W2-fixtures run was integrated and passed (44 tests, none skipped). Your requests are answered:

- **The profile**: accepted. `docs/spec/data-formats.md` now fixes `[0.4, 0.0, -0.5, -1.2, 0.9, 1.6]`
  and your rule (compute the noiseless score of the worst wrong window for every TEM length used).
  Regenerate, and print the new margins.
- **Row counts**: the table is now marked as rounded; `truth.json` holds the exact counts and tests
  assert those. Report the exact counts of every preset in your handoff.
- **Decimal numbers as die labels**: accepted (`contracts.md` 1.4); builder-data changes the sniffer.
  Put decimal prices back into `awkward/not_sem.csv` so that it is tested.
- **A test hook for the application**: defined in `contracts.md` section 4 ("A test drives the
  application through one hook"). builder-ui builds it in wave 3; you write the tab-driven tests then
  (W4), not now.
- builder-ui asked of you: the bench takes an idle Tk-loop baseline first (as
  `tests/ui/helpers.idle_lateness`) and reports, or skips with the reason, a run whose baseline p95 is
  over 15 ms. A skipped run proves nothing and the report must say so.

Since you started, the owner said (decisions D-7 to D-13, in your brief):

- One die is one field of view: **one site per die**.
- One die holds **600 structures**, on a **grid of 30 by 20** (30 rows by 20 columns), and there are
  **50 dies**. A test on less does not count.
- TEM cuts **one row or one column**, normally the same one in a project, so csv files of a project
  share the alignment **by default**; a csv can still be aligned again on its own.
- At present TEM exists on **two wafers, one die on each**.
- There are **two levels, STR and DIE**: a model is trained at one and scored at both.

Read `docs/spec/data-formats.md` section 4 again from the top: it was rewritten for all of this.

## Items

1. **The `real` preset** as `data-formats.md` describes it: `sem/LOT01_grid.csv` (30 by 20),
   `sem/LOT02_grid.csv`, `sem/LOT03_fewer_rows.csv`, `sem/LOT01_line.csv`; every TEM file of its
   table, with the expected `AlignmentSpec` in `truth.json`; the `project` and `inherits` keys; the
   die-wide TEM offset carried by `GLR_HGT_L0` and the `levels` ranges for `grid_row_full.csv`
   (measure the four cells with your independent numpy check under leave-one-die-out, then widen by
   0.05 each way). `verify.py` covers every file: the true alignment first, with its margin printed.
2. **One site per die** in every standard preset, and `awkward/multi_site.csv` with two sites per die
   and its TEM file.
3. **The acceptance tests and the bench move to `real`**, and `sample_data/` is regenerated with
   `real`. Keep `small` for the tests that only need a shape. `medium` may stay as a quick size.
4. **Project reuse**: tests for `acceptance.md` D6, D7, D8 and D9 at the level of the contract calls
   (`Workspace.save_project_alignment`, `resolve_alignments`, `save_alignment`, `only=`). These exist
   in `semlab.data` now.
5. **Chance level and levels**: tests for D10, and for E8 to E12 at the level of the contract calls.
   `build_die_table`, `build_predict_table` (builder-data) and `level`, `cross`, `compare_levels`
   (builder-ml) are being built in parallel with you: write the tests against `contracts.md`, let
   `need()` skip the ones whose function does not exist yet, and list in the handoff which ran.
6. **The bench baseline** as builder-ui asked (above), with the `real` sizes in `ui.md` section 9.

## Done when

- `checks/qa.py` passes inside its 600 s limit; the handoff says which acceptance lines ran, which
  were skipped and why, the exact row counts, the margins of every TEM file, and the four level cells.
- `sample_data/` holds the `real` preset and opens with `python -m semlab --workspace <a new folder>`
  after its folders are added by hand (say in the handoff how long generation took and how large it is).
