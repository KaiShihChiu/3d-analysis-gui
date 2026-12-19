---
name: lessons-builder-ui-tables-and-results-from-data-and-ml
description: "Use when the UI builds or shows a training table, a TEM join, load notes or warnings, a run config, a row count from ml, or saved predictions: a wrong table still trains, and only a proof on the real object shows it."
---

# tables-and-results-from-data-and-ml

What the UI hands to semlab.data and semlab.ml, and what it shows of their answers, goes wrong without an error. A missing config key is read as an old default, a sparse column is dropped, a note is returned and shown nowhere or in every cell, a cancelled save says less than the disk holds, and a per-csv rewrite changes results that the fixtures do not cover. Every test that only checks that a model or a file came back still passes. These rules keep the owner's numbers and words equal to what the code meant.

## Do first

- Model tab: `project.prepare_training` (facts, then dies with TEM; `facts_kw`). Alignment: `prepare_alignment`. Predict on a collection: one csv at a time (`members.py`). Never stack every member.
- Per-member change: compare before and after on isolated trees, with every single-csv target equal and the 20-set notes equal to the stack's.
- A job returns `notes`: grep for the code that shows them first; a note about every csv goes to the page notes once.
- Words about saved files come from the `SaveLedger`, never from on_cancel.
- Every ml config field is sent with its value, and a test reads it back from `rec.config`.
- A TEM join finds nothing: compare both sides' wafer spelling first. A renaming event: every caching tab re-reads. A row filter: drop joined rows with no SEM value.

## Rules

### Train from prepare_training with the facts and predict a collection one csv at a time; never hold the whole stack

For a collection with a TEM dataset, the Model tab's table comes from `semlab/ui/project.py` `prepare_training`: it reads `ws.collection_facts(cid, carearea=..., features="union")` first, then loads `ws.load_sem_collection(cid, features="union", carearea=..., dies=<the TEM dataset's dies>, facts=facts)` and keeps the facts on the Prepared (`prep.facts`); `semlab/ui/tabs/model_jobs.py` `facts_kw(prep)` passes `facts=` to the model and die tables (`build_tables`) and to `models_jobs.check_job` when `prep.few`. The Alignment tab on a collection reads `project.prepare_alignment`, a `FactsPrepared` from the facts and that same `dies=` table, never every row (a typed tolerance still takes `prepare_table`). Predict on a collection goes through `semlab/ui/members.py`: `plan_collection` (`Workspace.collection_plan`) makes the whole-collection decisions without a stack, `member_table` (`Workspace.load_sem_member`) gives one member, and `predict_jobs.predict_job` predicts, keeps and frees each one in turn; members.py uses public semlab.data calls only. The only stacked path is the `_Whole` fallback, and it adds a note.

Why: contracts 1.8 and 1.6 (decision D-39) say the Model tab holds no whole stack and prediction on a collection goes one csv at a time. Before W3-ui-few-dies the Model tab held 2,379,600 rows of the 20 x 238k set, with a 3,019 MB peak during a run. Before W3-ui-predict-per-csv, Predict on "All SEM csv" peaked at 5,244 MB and held Tk for up to 885.7 ms. After both items: 52,880 rows and 206 MB, then 515 MB and 0 ticks over 100 ms. With the facts (W3-ui-align-large, W3-ui-train-facts) the Alignment tab opened the 20 x 238k collection in 4.0-4.4 s at a 0.23 GB peak instead of 12.6-13.2 s at 1.70 GB, and sample_lot03's training table fell from 81,625 rows to 7,452 with the metrics of 8 walks equal.

Example: `predict_job` calls `plan_collection(ctx, ws, int(sem_key), ca, frac=(0.0, 0.25), names=(cname, n))` when `collection_id(sem_key)` is not None, and `prepare_table` only for a single csv. A new reader of the Model table reads `prep.df` from `App.prepared(..., training=True)`, and the Alignment tab's from `App.prepared(..., alignment=True)`, not a whole `prepare_table` of the collection.

### Prove a per-member change equal to the code before it on isolated trees, single csv and 20-set notes included

Copy the tree at the run's start to `<scratch>/before_src`. Build `<scratch>/after_src` from your semlab/ui over the run-start copy of the other packages, and refresh it after every ui edit. Compare every collection target and every single-csv target (sample_data LE500, per_wafer 500, per_wafer_edge 500 and 1000): single-csv files and fields stay equal byte for byte. A change that rewrites notes is also compared on the 20 x 238k set's note list against the stack's, in code. Write the comparison scripts again each run, because the scratch folder goes at integration.

Why: in W3-ui-predict-per-csv, builder-data edited semlab/data/store.py mid-comparison and 120 predictions failed with "NameError: table_cache_key", a fault of neither tree. A note rule that matched "this csv" turned the stack's 2 notes into 21 on the 20 set while the anchored fixtures showed nothing. A helper that listed wafers without predictions changed at least 16 single-csv results.

Example: the final comparison of that run: 268 of 303 files byte-equal, every single-csv target equal, and the 35 differing files all in collection targets, each difference named for main under `## Requests`.

Lessons: L-176, L-177, L-178

### When a job function returns notes, find the reader that shows them before adding more

Before you add a note to a job's `notes`, grep semlab/ui for the code that reads and shows that key. If nothing shows it, add the reader in the same change, and a test that finds the note in the tab's state.

Why: `model_jobs.build_tables` returned `notes` that nothing showed, so "No die-level score: ..." was lost until W3-ui-few-dies made `semlab/ui/tabs/model.py` `_step_saved` add them to the run's notes.

Example: `grep -rn '\["notes"\]' semlab/ui` before adding the few-dies note (`project.few_dies_words`) to `prep.few_notes`; `build_tables`' `notes` start with `prep.few_notes`, and `_step_saved` shows them.

Lessons: L-169

### Put a note that names every csv in the page notes once, never in each file's note

A file's notes on the Files page and in prediction_summary.txt are `predict_jobs.notes_of(name, warnings)`: the notes that name that csv as a whole word. A note about the whole collection (the plan's warnings, "Every csv was read at once ...") belongs in the page's notes once. Do not copy it into each file's notes, and keep it out of the `warnings` list `notes_of` reads when it names every member.

Why: in W3-ui-align-large the collection plan's warnings copied into each prediction's notes filled every Note cell of the Files page and would have changed the saved summary, which broke the byte equality with the code before.

Example: `predict_job` sets `f["notes"] = notes_of(f["name"], warnings)`; `file_note(f)` shows the first one in the owner's words with "(+N more in Notes)"; the plan's warnings stay out, and the per_wafer comparison stayed 9 of 9 files equal.

Lessons: L-198

### Make the words about saved files from the ledger the save thread checks under its lock

The job manager calls on_cancel at the click, while the save thread may still be inside a file. So the page never says what was written from on_cancel alone: the save job and the page share a `predict_jobs.SaveLedger`, the job writes each file to a staging name and puts it in place through `SaveLedger.put` under the ledger's lock, Cancel calls `close()`, and the words come from the list `close()` returns. Any new background writer that the owner can cancel follows the same shape.

Why: in W3-ui-tabs-g walk4 P07 said "Cancelled: no file was written." while LOT01_W01_pred.csv was finished a moment later.

Example: `semlab/ui/widgets/predict.py` makes `written = pj.SaveLedger()` and submits `pj.save_output_job` with it as `written`; the summary (`SUMMARY_NAME`) is put last through the same gate; tests/ui/test_predict.py `test_cancel_inside_a_file_puts_nothing_more` compares the disk with the words after the thread ends.

Lessons: L-187

### Send every ml config field explicitly and have a test read it back from the stored config

When builder-ml adds a field to `ValidationConfig`, or a decision adds a key to `selection`, add it to the run config that the Model tab builds. Give it the value the UI means, even when ml's default would give that value today. Add a test that runs from the UI and reads the field back from the experiment store, and make Load settings restore it (an old run reads back as ml's old default).

Why: `ValidationConfig.from_dict` reads a missing key as an old record. After D-34 every run from the Model tab went out with pruning off, because the UI sent no "prune". After D-36 every UI run used the old auto ranking, because it sent no `nested_rank`. Neither raised an error, and the numbers looked plausible.

Example: `semlab/ui/tabs/model.py` builds the selection dict with `"prune": bool(self.setup["prune"])` and `"nested_rank": bool(self.setup.get("nested_rank", True))`; tests/ui/test_tabs_e.py `test_d36_nested_rank_and_reference` asserts `rec.config["selection"]["nested_rank"] is True`.

Lessons: L-131

### When the UI joins sparse columns, the readiness line states the missing share and what ml will do

Before a run that joins columns that not every row has (image features per site, a second csv), count the training rows or dies that have them and say it in the readiness line. Under ml's threshold, say that the run would drop them and what the owner can untick. Keep the UI's copy of the threshold equal to ml's.

Why: ml's `max_missing` (0.2) dropped every IMG_ column when one wafer had no images, and the run said nothing. In the next run a walk that selected one of two image folders got "12 of 24 training dies". The readiness line said so, and the result was explained instead of being reported as the D-36 comparison.

Example: `semlab/ui/tabs/model_jobs.py` `image_readiness` writes "Image set bse-sample: 24 of 24 training dies have images", or adds "so the run would drop them: untick the wafers without images under Training dies"; `MAX_MISSING = 0.2` there is ml's `ValidationConfig.max_missing`.

Lessons: L-141

### When a TEM and SEM join finds nothing, compare the wafer spelling of both sides before touching the join

A join of TEM to SEM rows (alignment, the training dies, image sets) matches on lot and wafer as each side spells them, and semlab.data decides the spelling: since D-45 one csv is one wafer, named by its csv, while a table read by cell names it by LOTID / WAFERID. When a join finds nothing, print the keys of both sides first (`ws.tem_for(...)` against the table's columns) and bring one side to the table's spelling instead of rewriting the join.

Why: in W5-ui-wafer-by builder-data changed during the run how one csv names its wafers (`tem_for(dataset_id=)` by csv, `load_sem` by cell), and the single-csv tests failed with "best None". The join was right; the two sides spelled the wafer differently.

Example: `semlab/ui/project.py` `to_table_spelling(prep, frame)` and `table_wafers(prep, lot, wafer)` bring image sets and TEM to the table's spelling; `tem_for_side` and `TemCache.get(ws, tem_id, sem_key)` read each side's TEM. test_images 3 and 6 passed again once the sets joined that way.

Lessons: L-246

### Follow an event that renames the wafers or stores position features in every tab that caches a prepared table, and A/B walk both settings

A setting that renames the wafers or changes the keys ("A wafer is", roles, names) publishes a `datasets` event with its `kind`. Every tab that keeps a prepared table (through `App.prepared` or `TableCache`) must re-read on that kind, or it keeps the old table and says nothing. Grep the tabs' subscriptions when you add such a setting, and walk sample_data once with each setting, comparing the dies with TEM. Whatever stores position features does the same: it drops `app.tables` for that dataset and publishes `datasets` (L-417: Predict still refused after Apply recipe, because the table cache kept the old table).

Why: in W5-ui-wafer-by the Model tab re-read only on `kind="roles"`; switching "A wafer is" to Lot + Wafer id publishes `kind=sem`, so it kept the old table and showed 0 dies with TEM. Every test passed; only the A/B walk of both settings showed it.

Example: `semlab/ui/tabs/model.py` marks every step stale when a `datasets` event's kind is "roles" or "sem"; the sample_data probe of that run gave LOWO R2 0.856330764038 under Each csv and the same to the last digit under Lot + Wafer id.

Lessons: L-247, L-417

### A recipe replay passes a stored value only when it was typed, and its check is asked before the missing-feature refusals

A replay of a recipe passes a stored value only when the owner typed it (above 0); a resolved value (an automatic smoothing that came out as 0) is not passed as typed. Compare the sites a replay skips with the first run's. In Predict, a model that kept a recipe asks the recipe check before the generic missing-feature refusals, so a csv with no image feature gets its way out; a stand-in workspace in tests has no recipe.

Why: a replay turned a resolved smoothing 0 into a typed 0 and skipped a site (L-413); a csv with no image feature got no way out because the missing-feature refusal came first (L-418).

Example: replay the recipe on the same wafer and compare the skipped-site list with the first run's; a test with a recipe-keeping model on a csv without image features reads the recipe refusal, not the generic one.

Lessons: L-413, L-418

### A comparison test asserts the group's kind and layout and that features enter at the TEM position before it asserts RMSE

A comparison of two runs is meaningful only if both ran on the same kind of group. Assert the group's kind and layout (site, mixed or collapsed) and that the features enter at the TEM position first; only then compare RMSE.

Why: a collection mixing um and mm csv collapsed to "site average" and the comparison lost its signal (A 2.599 = B 2.598).

Example: in the comparison test, assert the group kind and the entry position of each feature before `assertAlmostEqual` on RMSE.

Lessons: L-416

### When rows are filtered before the TEM join, drop the joined rows with no SEM value and test a whole run with the filter on

A row filter (the Model tab's "Rows:" line, `prepare_training(where=)`) keeps fewer SEM rows, but the TEM join still brings the TEM values of the rows that were left out, as rows whose features are all NaN. Drop the joined rows that have no SEM value, say how many in a note, and test a whole run with the filter on: the row count alone looks right.

Why: in W5-ui-meta-filter "Rows: RECIPE = A" trained on nothing and failed with "every feature missing 64 %", while the kept row count read right.

Example: `semlab/ui/tabs/model_jobs.py` `drop_unkept(table)` drops them and returns the count for the note; tests/ui/test_meta_filter.py runs RECIPE = A to r2 0.988156181950, n 144, and the run with no condition equal before and after (r2 0.994188733246, n 400).

Lessons: L-256

### Pair a ROI with a reference ground ROI before judging an image feature

Raw ROI means carry the slow trend across the wafer, so they read weak against the TEM. Pair a ROI with a reference ground ROI (the `ref_sub` norm) before calling an image feature good or bad.

Why: raw ROI means read r 0.30 against the TEM because they carried the slow trend.

Example: `semlab/ui/posfeat_jobs.py` `NORMS` offers ("raw", "Raw gray levels") and ("ref_sub", "Less the reference ROI"); compare both on the same sites.

Lessons: L-390

### For "the check feature" name the record, and test with a fixture where they differ

The placement score's check feature (GLR_TCD_L0) is not the direction's or the alignment's (GLR_FSW_L0). Say which record a text or code means (alignment, direction, placement score), and test with a fixture where they differ, so a mix-up changes the result.

Why: the placement score's check feature differs from the direction's and the alignment's, and a fixture where all three agree cannot tell them apart.

Example: `semlab/ui/tabs/placing.py` reads `check_var`; a test sets the three records to different features and asserts each reader gets its own.

Lessons: L-394

### Prove a claim about another role's object on the real one: where a field lives, a row count, one image alive at a time

Name a request gives for a field is not where the text lives: print the real object in the test (a say line) before you show it. A row count taken from builder-ml's hand-built table is checked on the UI's own table by wafer and site before it is pinned; say the difference, do not force it. "One image at a time" is proved with a weakref count at each read (alive at read, alive after), not by reading the loop.

Why: a model table has no `.warnings`; the collection load's notes are `prep.warnings`, and `getattr(tbl, "warnings")` left the warning room empty (L-425). The expected 510 rows came from a hand-built table and the UI's recipe gave 540, since W01 made by hand has no gate (L-426). A counting reader showed 1 image alive where ml's code was said to hold one (L-436). All three are stub lessons, written from their What.

Example: in the test print `prep.warnings` next to the table before the room reads it; count rows by wafer and site on `App.prepared(..., training=True)` against the number from ml.

Lessons: L-425, L-426, L-436

## Before hand-back

- Each number or field taken from another role's object is read on the UI's own object in the test.
- Grep your change for `prepare_table(` on a collection path: a new one in the Model tab or Predict is a stack, unless it is the `_Whole` fallback with its note.
- For a per-member change, the handoff quotes the comparison: files equal of all, single-csv targets equal, and the 20-set note list before and after.
- Each new `notes` entry has a reader that shows it, and a note about every csv stands once in the page notes; each new ml config field is sent and read back by a test.
- A cancelled save is tested by comparing the disk with the page's words after the save thread ended.
- If ml's `max_missing` default changed, `MAX_MISSING` in model_jobs.py follows it.
- An image feature is judged with `ref_sub` beside raw; "the check feature" names its record and a test fixture makes the records differ.
- A new setting that renames wafers or keys: every caching tab re-reads on its `datasets` kind, and the handoff quotes a sample_data walk of both settings; a new row filter: a whole run with it on is tested.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
