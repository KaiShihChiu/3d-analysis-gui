# builder-data W2c-data-project-align: Store the alignment for the project and reuse it across csv files by default

The owner said (decision D-9, in your brief): the 600 structures of a die lie on a **grid**; TEM cuts
**one row or one column** of it, normally the same one throughout a project, so the csv files of a
project share the alignment. The owner then corrected the main session: sharing is the **default**,
not a rule; a csv can still be aligned again on its own, by choice.

The spec was changed for it. Read these before writing code:

- `docs/requirements.md` section 2 (the last two points) and section 4.
- `docs/spec/contracts.md` section 1.5: the `only` parameter and step 10 of `search_alignment`, the
  paragraph **The project's alignment**, `ResolvedAlignment` and `resolve_alignments`.
- `docs/spec/contracts.md` section 1.8: `Workspace.save_project_alignment`, `delete_project_alignment`,
  `project_alignments`, the new meaning of `alignments()` and the note on how the caller builds the
  two arguments of `build_model_table`.
- `docs/spec/architecture.md`: the `project_alignment` table and the rule "wafer, then pair, then
  project".

## Items

1. **`only=` in `search_alignment`.** `only=("row", r)` or `("col", c)` scores only that series'
   candidates; `n_candidates` counts only them; a series that does not exist raises `AlignmentError`.
   Test on the `real` geometry: `only=("row", 7)` on the reversed TEM returns row 7, reversed, offset
   +3, and is faster than the full search (print both times).
2. **The `project_alignment` table and its three methods.** Created by the same schema step as the
   other tables, and added to a workspace made before this change without losing anything in it
   (`CREATE TABLE IF NOT EXISTS`; test it by opening a workspace file written by the code as it is now).
   `save_project_alignment` replaces the row of the group key. A round trip through a closed and
   reopened workspace gives the same spec, features and source.
3. **`resolve_alignments`.** Pure function, no database. Tests: the pair's own alignment wins; the
   project's under the same group key gives origin `project`; a group whose feature list differs by
   one feature gives `project-similar` and one below the 0.5 share gives nothing; two stored project
   alignments that both pass take the larger share, and a tie takes the same group key first, then
   the smaller key.
4. **Reuse proved on two csv files.** In `tests/data/synth.py` add a second csv of the same project
   (another lot, the same grid and the same latent profile per row, its own noise) and a third whose
   grid has only rows 2..19 (so its own row numbers are shifted by two). Then: the alignment found on
   the first csv, stored for the project, resolves for the second csv with origin `project` and
   `build_model_table` gives the expected rows with no search; on the third csv the inherited row 7
   is found in `search_alignment(...).candidates` with R2 below 0.5 while `best` is row 5, which is
   the comparison the UI shows. Storing row 5 for the third csv and TEM dataset (`save_alignment`)
   makes it resolve with origin `pair` and leaves the project's and the other csv files' untouched;
   `delete_alignment` (or what the Workspace calls it; add it if it is missing and say so) brings
   origin `project` back.
5. **A series the csv does not have.** `build_model_table` given a spec whose row or column does not
   exist in this csv's grid gives that group no rows and one line in the table's warnings naming the
   group, the series and the series that do exist; it does not raise. Test it on the `small` geometry
   (two rows) with a spec for row 7.

6. **Chance level** (decision D-10: your proposal from W2b-data-600 is accepted as you wrote it).
   `contracts.md` section 1.5, paragraph **Chance level**: `Candidate.r2_chance`, `by_die` columns
   `r2_chance` and `determined`, the message when the best is under its chance level, undetermined
   dies not counted as disagreeing. The ranking stays as it is. Tests: the three cases of
   `acceptance.md` D10. Your gap rule was also accepted as built (section 1.3), with the 1 by 1200
   case written down as a known limit.

## Not yours

The Alignment tab (builder-ui, `docs/spec/ui.md` section 5) and the generated files under
`sample_data/` (qa). You build and test the functions they call.

## Done when

- `checks/builder-data.py` passes with the new tests, inside its 300 s limit.
- The handoff lists every public name added or changed with its signature, so that builder-ui can
  call them without reading your code, and says plainly where you departed from `contracts.md` and why.
