## as of
- run 20261218-105534-9586ba (written by the hook at the hand-back)
- 2026-12-18 (run id written by the hook)

## did
- W11-ui-recipe (inbox E-579, E-581, E-582, E-583), all four parts and the shown names done: A done (A1 to A4); B done; C done and now run through the window; D done with a setup that carries the signal; E done.
- The refused integration (`'folds improved' not found in '3 of 5 ...'`): cause was no room for the note beside the B/C switch. The switch now sits in the fold card's title line, the note has a full-width row of its own, `page_state()["chart_note"]` returns the whole text and the test asserts that no label is cut (`cut == []`).
- Comparison page (part 1 of the message): the page has the full width of the Model tab (the training-settings column and the notes row are hidden while it is shown, restored on the other pages); variants table shows feature names and both intervals whole; fold chart shows all 12 folds at 1920x1080 and 2048x1152 (test: at least min(n,10) shown, scrolls beyond); "x of y folds improved." whole; sentence card (12 lines) and TEM warning whole; nothing changes size when the comparison finishes (boxes equal empty vs done at both sizes). At 1280x775 the page is short (525 px): `_fit_short` hides the legend and gives lines back; the chart draws 5 of 12 bars (scrolls) and sentence/warning/rows are cut with their full text in a tooltip. Accepted for that size, said here.
- Batch page (part 2): State column 112 px so "already holds" is whole; recipe list shows date yyyy-mm-dd, csv name and 8 characters of digest whole; the lines column is now "csv rows / image lines" (rows the csv has at each site against the lines the images show, summed over the sites counted; a skipped site counts too; tooltip says so). On fsw_recipe the csv "with four sites of 600 lines" has 30 rows x 20 columns per site, so 4 x 30 = 120 rows: W03 reads 120 / 120, W04 120 / 118 (site 2: 30 rows, 28 lines). Test asserts these and `cut_cells == []` at both sizes.
- A4 (decision of the main): "Data bar" and "Adjust by hand" sit in the first toolbar row of the lines kind (after the kind switch); the second toolbar row shows only while "Adjust by hand" is ticked; grid kind unchanged. The chart cell is 244 px at 1920x1080 (was 201, limit 200) and 316 px at 2048x1152. The geometry test across steps within a kind holds.
- Comparison test (part 4): collection "um wafers" (W01, W03, W06; the three um wafers with TEM and image features), LODO, 360 rows, 12 folds; group kind ("series","grid") asserted and all features enter "at TEM position". Printed: A 2.240, B 1.883, C 1.870 (RMSE, n 360); asserts B and C below A by 0.2 and equal to `compare_with_images` on the same rows to 9 places. LOWO with five wafers cannot be set up through the Model tab: see Requests (finding).
- Window test of the unrun path (part 5) `test_b_...`: train through the Model tab with an image feature on the wafers with TEM; model keeps recipe "strip minus ground" and digest f01bfd73b1e8adb0; held-out LOT11_W07 (csv features cleared) is first refused (button "Apply recipe strip minus ground to these csv"), "Apply recipe" opens step 5 with W07 chosen, the batch runs, Predict then predicts W07 (unseen, 4 dies) and the report names recipe and digest; with W04 as target the report names the die left out ("site 2: the csv has 30 rows, the image shows 28 lines").
- Found and fixed by that test: (1) the position-feature stores did not drop the table cache, so Predict did not see features just made ("does not offer now"): `recipe_page._stored` drops the cache and the batch publishes `datasets` at its end; (2) a csv with no image feature at all got no "Apply recipe" fix because the missing-feature refusal came first: `predict_job` now asks the recipe check first for a model that kept a recipe (a model with no record keeps the old order).
- Captures replaced: docs/crew/roles/builder-ui/captures/W11-recipe/ (batch_empty/ready/running/done, prediction_refused, compare_empty/running/done, each at 1920x1080 and 2048x1152; 16 files).
- Wireframe changes since the last handoff: the Folders column is hidden on step 5; the variants table has no n column (n said above); Pair/Remove sit beside the two drop-downs; one label shows what is missing else the progress words.

## checks
- Whole `checks/builder-ui.py`: first run of this run 361 tests, 718 s, 4 errors, all `tests.ui.test_predict_posgone` (a stand-in workspace has no `features_ready`: my reorder asked the check before the old refusal). Fixed at the cause (the early check runs only for a model that kept a recipe). After it: test_predict_posgone + test_recipe 17 tests OK. Scans in that run: desktop 0, shadow 0, groupby 0. Second whole run: see the line below.
- Second whole run after the fix: `checks/builder-ui.py` OK, 361 tests in 711 s, 0 window violations; desktop scan 0, shadow scan 0, groupby scan 0.

## left
- The suite takes about 12 minutes against the 450 s of E-503; not from this item (it was 708 to 715 s before it).
- The fold chart at 1280x775 shows 5 of 12 folds and cuts the sentence (tooltip holds the text).
- Module docstring of recipe_page.py still says "lines found of asked" (cosmetic).

## Discovered
- New: semlab/ui/recipe_jobs.py, tabs/recipe_page.py (`RecipePage`, `act_prepare`, `page_state` with `cut_cells`), widgets/recipecsv.py (`ChooseCsvDialog`), compare_jobs.py (`screen_job`, `compare_job`, `save_group`), tabs/model_compare.py (`ComparePage`, `_fit_short`, `page_state` with `chart_note`, `cut`, `chart_shown`), tests/ui/test_recipe.py (11 tests).
- Changed: tabs/imgfeat.py (STEPS has "recipe"), widgets/stepbar.py, tabs/folderpane.py, tabs/placing.py (`side`, `_fit_fold`, crop and adjust widgets are children of the first toolbar row, `bar1`), tabs/placing_lines.py (`_grid_rows_shown` moves them for the lines kind; `bar2` only while Adjust by hand is ticked), placing_jobs.py `refine_build_job`, tabs/posfeat_page.py (`short_text`), tabs/model.py (PAGES "images"; `setup_outer` and notes row hidden on that page, results card spans both columns), tabs/model_jobs.py (`image_record_job`), models_jobs.py (digest use), predict_jobs.py (`image_check_of`, check order, `Refused(fix="recipe")`), widgets/predict.py (`recipe_btn`, `act_apply_recipe`).
- Data layer: a collection that mixes csv of different units (um and mm) reads one position per die (group ('single','site')), so image features enter as "site average"; same-unit collections stay ('series','grid') ppd 600 and enter "at TEM position". fsw_recipe: W01, W03, W06, W08 um; W02, W04, W07 mm; W05 um mirror with another image size.
- The table cache (`app.tables`) has no stamp for position features stored later; anything that stores them must `tables.drop(did)`.
- unittest orders names as text: `test_10` runs before `test_1`; the comparison tests are `test_a_`, `test_b_` to run last.
- The machine is at 125 % scaling: px values are 1.25 times the earlier run's (side column 519, not 415).

## Requests
- to builder-data: a collection mixing um and mm csv collapses to one position per die, so the Model tab cannot run the five-wafer LOWO setup on fsw_recipe (only W01, W03, W06 are um with TEM) => done when: a mixed-unit collection keeps ('series','grid') per csv, or the handoff names that this is meant.
- to builder-ml: a group call in ExperimentStore (save three runs as one comparison group); today the UI tags "comparison <group>" and sets `data["comparison"]` => done when: `ExperimentStore` offers the group and the UI can use it.
- to builder-data: a recipe should keep the typed smoothing (None = automatic) and the polarity of a UI-made lines refine, like x_pitch => done when: `keep_recipe` stores them and `recipe_holds` is true after a batch without the workaround in `recipe_jobs.prepare_job`.
- to builder-ml: `checks/builder-ml.py` `test_seconds=420` against a measured 359 s; and the setup of qa's reference rows (510 rows LOWO) => done when: the setup is named in a handoff.
- to main: the whole check takes 718 s against 450 s (E-503) => done when: the limit or the suite is changed.

## Lessons
- A collection mixing um and mm csv collapsed to "site average" and the comparison lost its signal (A 2.599 = B 2.598) => rule: a comparison test asserts the group's kind/layout and that features enter at the TEM position before it asserts RMSE.
- Predict still refused after Apply recipe: the table cache kept the old table => rule: whatever stores position features also drops `app.tables` for that dataset and publishes `datasets`.
- A csv with no image feature got no way out because the generic missing-feature refusal came first => rule: ask the recipe check before the missing-feature refusals, for a model that kept a recipe only (a stand-in workspace in tests has none).
- A note beside a Segmented was cut in the whole run only => rule: a text that must stay whole gets its own full-width row, and the test reads the cut state (`cut == []`), not just the text.
- A short window (525 px page) cannot hold the page of 560 px => rule: decide the fold by the frame's own height (`_fit_short`), not by the screen size.
- A job held on purpose made `settle` wait its whole timeout => rule: to capture a running state, hold the job with an Event and draw with `update()` only.
