---
name: lessons-builder-ui-config-and-columns-sent-to-ml
description: Use when the UI builds a run's config for semlab.ml, builder-ml adds a config field or a decision (D-34, D-36), or the UI joins sparse columns such as image features into ml's tables.
---

# config-and-columns-sent-to-ml

semlab.ml reads what the UI leaves out with a default chosen for old records, and drops what it finds too sparse, both without an error. A run from the Model tab then trains a different model from the one the owner set up, and every test that only checks "a model came back" passes.

## Do first

- Every ml config field goes out with its value, back-compat default or not.
- A test reads the field back from the stored config (`rec.config[...]`).
- Joined sparse columns: the readiness line says how many rows have them and that ml would drop them.

## Rules

### Send every ml config field explicitly and have a test read it back from the stored config

When builder-ml adds a field to `ValidationConfig` (or a decision adds a key to `selection`), add it to the run config the Model tab builds, with the value the UI means, even when ml's default would give that value today. Add a test that runs from the UI and reads the field back from the experiment store, and make Load settings restore it (an old run reads back as ml's old default).

Why: `ValidationConfig.from_dict` reads a missing key as an old record. After D-34 every run from the Model tab went out with pruning off because the UI sent no "prune"; after D-36 every UI run used the old auto ranking because it sent no `nested_rank`. Neither raised, and the numbers looked plausible.

Example: `semlab/ui/tabs/model.py` builds the selection dict with `"prune": bool(self.setup["prune"])` (commented "D-34: ValidationConfig.from_dict reads a missing "prune" as off") and `"nested_rank": bool(self.setup.get("nested_rank", True))`; tests/ui/test_tabs_e.py `test_d36_nested_rank_and_reference` asserts `rec.config["selection"]["nested_rank"] is True`.

Lessons: L-131

### When the UI joins sparse columns, the readiness line states the missing share and what ml will do

Before a run that joins columns not every row has (image features per site, a second csv), count the training rows or dies that have them and say it in the readiness line. Under ml's threshold, say that the run would drop them and what the owner can untick. Keep the UI's copy of the threshold equal to ml's.

Why: ml's `max_missing` (0.2) dropped every IMG_ column when one wafer had no images, and the run said nothing. In the next run a walk that selected one of two image folders got "12 of 24 training dies": the line said so, and the result was explained instead of reported as the D-36 comparison.

Example: `semlab/ui/tabs/model_jobs.py` `image_readiness` writes "Image set bse-sample: 24 of 24 training dies have images", or adds "so the run would drop them: untick the wafers without images under Training dies"; `MAX_MISSING = 0.2` there is ml's `ValidationConfig.max_missing`.

Lessons: L-141

## Before hand-back

- Grep the run config in `semlab/ui/tabs/model.py` for every field of the ml change named in the brief or inbox (D-34 "prune", D-36 "nested_rank"); each is sent and read back by a test.
- If ml's `max_missing` default changed, `MAX_MISSING` in model_jobs.py follows it.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
