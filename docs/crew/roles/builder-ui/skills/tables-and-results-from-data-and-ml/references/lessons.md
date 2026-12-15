# Lessons behind lessons-builder-ui-tables-and-results-from-data-and-ml

## L-131 — 2026-12-15 — [crew-builder-ui] The UI's runs sent no "prune", and `ValidationConfig.from_dict
- What: [crew-builder-ui] The UI's runs sent no "prune", and `ValidationConfig.from_dict` reads a missing key as an old record (off) => rule: when ml adds a config field with a back-compat default, the UI sends it explicitly and a test reads it back from the stored config.
- Why: after D-34 every run started from the Model tab went out with pruning off and no error, because the UI built its config without "prune" (W3-ui-experiments, run 20261215-034331-9bc012); D-36's `nested_rank` repeated it: before W3-ui-tabs-e the UI sent no key, so every UI run used the old auto
- How to apply: when builder-ml adds a config field, the Model tab's run config (`semlab/ui/tabs/model.py`, the dict with "prune" and "nested_rank") sends it with its value, and a test reads it back from the store (`rec.config["selection"]["nested_rank"] is True`)
- Rule: Send every ml config field explicitly, a back-compat default included, and have a test read it back from the stored config
- Source: handoff-rule of run 20261215-034331-9bc012#4b7a123496

## L-141 — 2026-12-15 — [crew-builder-ui] The image columns were dropped by ml's max_missing (20 %) when
- What: [crew-builder-ui] The image columns were dropped by ml's max_missing (20 %) when one wafer had no images, and the run said nothing => rule: when the UI joins sparse columns, the readiness line states the missing share and what ml will do with it.
- Why: ml's `ValidationConfig.max_missing` (0.2) drops a feature missing on more than 20 % of rows; when one wafer had no images every IMG_ column was dropped and the run gave no sign (W3-ui-tabs-d, run 20261215-045803-5c279a). In W3-ui-tabs-e a walk with one of two image folders selected got "12 of 24 training dies" and the columns were dropped again, this time said by the line
- How to apply: the readiness line names how many training dies have the joined columns and, under the threshold, that the run would drop them and what to untick (`semlab/ui/tabs/model_jobs.py` `image_readiness`, `MAX_MISSING = 0.2` kept equal to ml's)
- Rule: When the UI joins sparse columns for ml, the readiness line states the missing share and what ml will do with it
- Source: handoff-rule of run 20261215-045803-5c279a#b90c0e7de4

## L-169 — 2026-12-15 — [crew-builder-ui] The table's `notes` from `build_tables` had never been shown (
- What: [crew-builder-ui] The table's `notes` from `build_tables` had never been shown ("No die-level score" was lost) => rule: when a job function returns notes, grep for the reader that shows them before adding more.
- Why: `model_jobs.build_tables` returned `notes` that no code in semlab/ui showed, so "No die-level score: ..." was lost until W3-ui-few-dies made `model.py` `_step_saved` add them to the run's notes (run 20261215-090353-0f41d7)
- How to apply: before adding a note to a job function's `notes`, grep semlab/ui for where that key is read and shown (`tables["notes"]` is read by `model.py` `_step_saved`); if nothing shows it, add the reader in the same change and a test that finds the note in the tab's state
- Rule: When a job function returns notes, grep for the reader that shows them before adding more
- Source: handoff-rule of run 20261215-090353-0f41d7#8c430c42f8

## L-176 — 2026-12-15 — [crew-builder-ui] builder-data edited semlab/data/store.py while I compared, and
- What: [crew-builder-ui] builder-data edited semlab/data/store.py while I compared, and 120 predictions failed with "NameError: table_cache_key" => rule: compare before/after with S/before_src against an isolated S/after_src (my ui over the data of the run's start), refreshed after every ui edit.
- Why: in W3-ui-predict-per-csv builder-data edited semlab/data/store.py while the role compared before and after, and 120 predictions failed with "NameError: table_cache_key", a fault of neither tree being compared (run 20261215-093510-23bb8b)
- How to apply: copy the tree at the run's start to `<scratch>/before_src`, build `<scratch>/after_src` from your semlab/ui over the run-start copy of the other packages, refresh after_src after every ui edit, and point PYTHONPATH at each copy when comparing
- Rule: Prove a per-member change equal to the code before it on isolated before and after trees: every single-csv target equal, and the 20 set note list against the stack
- Source: handoff-rule of run 20261215-093510-23bb8b#f383a32f0c

## L-177 — 2026-12-15 — [crew-builder-ui] My per-csv note rule matched "this csv" and turned the stack's
- What: [crew-builder-ui] My per-csv note rule matched "this csv" and turned the stack's 2 notes into 21 on the 20 set, while the fixtures, whose alignment is anchored, showed nothing => rule: a rule that rewrites notes per member is checked on the 20 set's note list against the stack's, not only on the fixtures.
- Why: the per-csv note rule matched "this csv" and turned the stack's 2 notes into 21 on the 20 x 238k set, while the fixtures, whose alignment is anchored, showed no difference (run 20261215-093510-23bb8b)
- How to apply: a change that rewrites notes per member writes the 20 set's note list to json before and after and compares the lists in code; equal fixtures alone do not count
- Rule: Prove a per-member change equal to the code before it on isolated before and after trees: every single-csv target equal, and the 20 set note list against the stack
- Source: handoff-rule of run 20261215-093510-23bb8b#65aac4ef7b

## L-178 — 2026-12-15 — [crew-builder-ui] A helper that listed wafers without predictions changed at lea
- What: [crew-builder-ui] A helper that listed wafers without predictions changed at least 16 single-csv results (wafers listed where today's showed none) => rule: every per-member change runs the single-csv targets through compare_pred too, and they must stay equal.
- Why: a helper that listed wafers without predictions changed at least 16 single-csv results (wafers listed where the old code showed none), which only the single-csv targets of the comparison showed (run 20261215-093510-23bb8b)
- How to apply: every change to the per-member path compares every single-csv target as well as the collections (sample_data LE500, per_wafer 500, per_wafer_edge 500 and 1000), and every single-csv file and field stays equal byte for byte
- Rule: Prove a per-member change equal to the code before it on isolated before and after trees: every single-csv target equal, and the 20 set note list against the stack
- Source: handoff-rule of run 20261215-093510-23bb8b#72e7e60b7d

## L-187 — 2026-12-15 — [crew-builder-ui] The cancel words were made in on_cancel, which the job manager
- What: [crew-builder-ui] The cancel words were made in on_cancel, which the job manager calls at the click while the thread still writes, so the page said "no file was written" over a finished file => rule: words about files a thread writes come from a ledger the thread checks under a lock before each file is put in place.
- Why: the job manager calls on_cancel at the click while the save thread may still be inside a file; walk4 P07 said "Cancelled: no file was written." while LOT01_W01_pred.csv was finished a moment later (run 20261215-105254-03ec36)
- How to apply: share a `semlab/ui/predict_jobs.py` `SaveLedger` between the save job and the page; the job writes each file to a staging name and puts it in place through `SaveLedger.put` under its lock, Cancel calls `close()` and the page's words come from the list `close()` returns (tests/ui/test_predict.py `test_cancel_inside_a_file_puts_nothing_more`)
- Rule: Make the words about files a thread writes from a ledger the thread checks under a lock before it puts each file in place
- Source: handoff-rule of run 20261215-105254-03ec36#b724f03496

## L-198 — 2026-12-15 — [crew-builder-ui] Plan warnings copied into each prediction's notes filled every
- What: [crew-builder-ui] Plan warnings copied into each prediction's notes filled every Files Note cell and would have changed the saved summary => rule: a note that names every csv goes to the page notes once, never into each file's note.
- Why: in W3-ui-align-large the collection plan's warnings copied into each prediction's notes filled every Note cell of the Files page and would have changed prediction_summary.txt, breaking the byte equality with the code before (run 20261215-121615-31e804)
- How to apply: a file's notes are `predict_jobs.notes_of(name, warnings)`, the notes that name that csv; a note about the whole collection (the plan's warnings) stays in the page's notes once and out of `warnings` that `notes_of` reads, and the before/after comparison covers the Files notes and the saved summary
- Rule: Put a note that names every csv in the page notes once, never in each file's note
- Source: handoff-rule of run 20261215-121615-31e804#fba85f1b0a
