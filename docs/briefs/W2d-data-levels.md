# builder-data W2d-data-levels: Build the DIE-level table and the prediction table, and follow the owner's grid

Your W2c run was integrated and passed. Accepted as built: the TEM rows are kept with empty features
when a csv lacks the inherited series (`acceptance.md` D8 now says so), `by_die` in the one-value-per-die
mode, the "N of D dies are undetermined" message, `chance_r2` and `Workspace.project_alignment_rows()`.

The owner then said three things (decisions D-12 and D-13, in your brief):

- The 600 structures are **30 by 20** (taken as 30 rows by 20 columns).
- At present TEM exists on **two wafers, one die on each**.
- There are **two levels**. Sometimes TEM is a die-level mean; sometimes every feature is averaged per
  die and a die-level model predicts other dies; a die-level model must also be able to predict
  structure-level values, so that training with STR-level and with DIE-level TEM can be compared.

Read first: `docs/requirements.md` section 4, "Two levels: STR and DIE"; `docs/spec/contracts.md`
section 1.6, the paragraph **Two levels** (`ModelTable.level`, `build_die_table`,
`build_predict_table`), and section 1.4 (the new rule for guessing the die column);
`docs/spec/data-formats.md`, "The `real` preset" (30 by 20 and the new TEM files).

## Items

1. **`ModelTable.level` and `build_die_table`.** One row per die of the frame, with or without TEM;
   `TEM` and `N_TEM` as the contract says; `die_features="all"` and `"aligned"` with the fallbacks
   named there. Tests on the `real` geometry: 50 rows; 24 with TEM and `N_TEM = 20` for a whole row of
   20 structures; a one-value-per-die TEM dataset gives `N_TEM = 1` on every die with no alignment
   given; `"all"` equals `die_aggregate`; `"aligned"` equals the mean of the STR table's rows of that
   die for the dies with TEM, and uses the same series positions for the dies without.
2. **`build_predict_table`.** `positions="series"` and `"all"`, as the contract says, with `ORD`,
   `STRUCTURE`, `ROW`, `COL`, `XLOCAL`, `YLOCAL`. Tests: 50 x 20 and 50 x 600 rows on the grid; the
   rows of `build_model_table` are the `series` rows that have a `TEM` (the contract's last point);
   a second location group aligned by its own spec fills its features on the series and is `NaN` off
   it; a csv that lacks the series gives the warning of W2c and no crash. Time `positions="all"` on 50
   dies, print it, and assert it under 3 s.
3. **The owner's grid.** Move `tests/data/synth.py`'s `real` geometry to 30 rows by 20 columns and
   its TEM cases to those of `data-formats.md` (row 7 columns 2..17; column 11 rows 3..26; the long
   case of 24; `grid_row_2dies`: one die on each of two wafers, row 7 whole; `grid_row_full`: 24 dies,
   row 7 whole; the fewer-rows csv with rows 2..29). Every expected alignment must still be found and
   every budget still hold; print the times. For the two-die case print the best R2 and its chance
   level, and assert the true alignment is first and above it.
4. **Guessing the die column** (found by qa): `sniff_tem_csv` no longer takes a column of decimal
   numbers as the die column (contract 1.4). Test with a csv `name,qty,price` whose prices are `2.50`
   style: it is not sniffed as TEM. A column named `die` with `"2.5"` is still die (2, 5).
5. **Say what is thin.** `ModelTable.report` of both builders gets `n_dies_with_tem` and
   `n_wafers_with_tem`, and a warning line when fewer than 3 dies have TEM ("2 dies with TEM: ...").
   The UI reads these; it does not count for itself.

## Not yours

The models (`semlab.ml`: builder-ml builds levels and the cross-level scores in parallel with you, from
the same contract), the tabs, and qa's generator under `tools/synth/`.

## Done when

- `checks/builder-data.py` passes with the new tests, inside its 300 s limit.
- The handoff lists every public name added or changed with its signature, and says plainly where you
  departed from `contracts.md` and why.
