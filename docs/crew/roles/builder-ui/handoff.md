## as of
- run 20261221-193434-8a23a1 (written by the hook at the hand-back)
2026-12-21

## did
- W15-ui-structure-group: done. Every positions read of the Place page (Place, Refine, Proof), the Position features page, `profile_save` and the recipe jobs reads `by_feature=F, leave_out_lone=<check box>`; every paired read (`placed_site`, `propose_scales`, `refined_points`, `refined_site`, `refined_lines_site`) takes the same two keywords through `pj.pos_kw(ws, did, ca)` (each job reads the kept choice itself). Place page: picker "Positions of" ("GLR_FSW_L0  30 x 20"), check box "Leave out rows / columns of one point" (on by default), a one-line sentence under the position plot (the count left out, "fit again" when what is stored was made under another choice), the left-out points drawn faint. A change of feature or check box keeps the choice, then reads the positions again. The choice is kept (`ws.set_placing_choice`) before a placement, refined points or position features are stored, never on mere viewing. After `apply_recipe` the recipe job reads the choice again; a DataError (csv lacks the recipe's feature) comes back as `refused` with its sentence.
- W15-ui-free-counts: done. The lines kind no longer refuses on `counts_ok`: `fit.placed_all` decides. Found lines and gaps are drawn on the image and on both projections in three looks (used green solid, left out by the user pink dashed, found but not used orange thin). A click on a line or gap (image or projection) leaves it out or takes it back (say kept with the ROIs through `ws.set_say`, the fit made again as a cancellable process job); four arrow buttons shift the comb; polarity change clears the say; the say goes to the lines job, the refinement (through the fit) and the recipe (four keys into CsvJob). Fewer found than asked: the sentence says so and "Use anyway" goes on; rows without a line stay "not found". Runs that fit equally are said in the sentence.
- Layout (D-55): nothing moved; the picker rows sit under the plot in its cell, the arrows in the Propose row, "Use anyway" in the "Use for other csv..." row, the found sentence in the copy words' slot (now 2 lines, was 3). The chart is the cell's whole width and the cell's height less the three rows.

## checks
- `.venv/Scripts/python.exe checks/builder-ui.py`: OK (budgets met; 0 background window violations in 16013 polls), desktop scan, shadow scan, groupby scan all OK.
- New `tests/ui/test_structure_group.py` (8 tests, OK) on the owner-shaped csv (`tests/ui/owner_fixture.py`: site average at the centre, `SITE_AVG_CD` on every row):
  - title "30 rows x 20 cols", the list's ROW is 0..29 (never a Row 30), the picker lists "GLR_FSW_L0  30 x 20" and the average's column, viewing keeps nothing.
  - the average's own column with the check box on is still 30 x 20 with one faint point; off gives 31 x 21; the choice is kept (`ws.placing_choice`).
  - a refined set stored and then another feature chosen says "fit again" under the plot.
  - free counts on a csv with 28 rows against 30 lines: no refusal, statuses used and not used, a click leaves one out (say in `ws.rois().say()`), a second click takes it back, shift buttons keep `shift_y` / `shift_x`, polarity change clears the say, half ROI waits for "Use anyway" and keeps nothing before it.
- `test_lines_rest.test_2` (chart = cell less the picker rows) and `test_5` (no refusal; "Use anyway") rewritten for the new behaviour.
- Captures read: `docs/crew/roles/builder-ui/captures/W15-round2/` (picker_owner_csv, picker_average_lone_on, lines_two_more_than_rows, lines_one_left_out, lines_after_shift), 1920x1080, no path of the home folder on any (Place page only). Only looked at: the three looks on the image and projections, the faint ring, the arrows' fit.

## left
- Nothing is proved on real images or the owner's real csv; the owner-shaped csv is the `fsw` sample rewritten.
- The found sentence can be cut at 2 lines when a site has both a user say and gap words (capture lines_after_shift shows "1 of ..." at the end); the whole text is in `page_state` but there is no tooltip with it yet.
- The runs sentence ("N runs fit equally") and the recipe's passing of the say are wired but not exercised by a test; the recipe tests (`test_recipe`) pass unchanged.
- `DrawTest` in `test_structure_group.py` only checks the three looks differ; the drawing itself (clipped segments, faint rings) was looked at, not asserted.

## Discovered
- Choice (picker, check box, stale note): `semlab/ui/tabs/placing_choice.py` (`ChoiceMixin`); jobs `choice_of`, `pos_kw`, `choice_job`, `set_choice_job`, `keep_choice`, `stale_words` in `semlab/ui/placing_jobs.py`; `pos_kw` also in `posfeat_jobs.py`, `profile_save.py`, `recipe_jobs.py`.
- Found lines / click / shift / Use anyway: `semlab/ui/tabs/placing_found.py` (`FoundMixin`); say helpers (`say_toggled`, `say_shifted`, `say_store_job`, `say_clear_job`, `found_of`, `runs_words`, `clean_say`) in `placing_jobs.py`; `_lines_proposed` / `_lines_adopt` / `_lines_note` in `tabs/placing_lines.py`.
- Drawing: `FOUND_LOOK`, `MarkedImage.set_found`, `ProfileView.set_found`, `MarkedDieMap.set_faint` in `semlab/ui/widgets/placeview.py`; the Large view copies the found marks (`widgets/largeview.py`).
- Test fixture: `tests/ui/owner_fixture.py` (`owner_fsw(dest, drop_rows)`); each variant needs its own `NAME` (the workspace copy cache is keyed on the folder name).

## Requests
- none

## Lessons
- A new row in the Lines pane squeezed the position plot to "Too small" at 1920x1080 and the first answer (a frame beside the counts label) cut sentences => rule: before adding a row to a pane in a fixed layout, list the existing blank slots (copy words 3 lines, a label's spare line) and take room from them, and measure `pos_plot` against `_min_plot` (about 160 px high at 125 %) in the layout test.
- A sentence from the data layer listing 15 rows ("1st, 2nd, ...") cut the fixed-line label => rule: shorten data sentences for a fixed-line label (leave long lists to a tooltip) and run `measure` on the worst case (half ROI) before calling a label done.
- Two test classes built from sources of the same folder name shared one cached workspace => rule: give every variant fixture its own folder name.
