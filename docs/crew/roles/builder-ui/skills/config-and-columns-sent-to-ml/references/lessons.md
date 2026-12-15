# Lessons behind lessons-builder-ui-config-and-columns-sent-to-ml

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
