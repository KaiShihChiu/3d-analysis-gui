## as of
- run 20261215-182347-40c927 (written by the hook at the hand-back)
- run (written by the hook at the hand-back)
- 2026-12-15, M3-steward-digest: builder-data's digest, with its queued and new code-map notes. Nothing committed.

## did
- builder-data digest **done**: 0 loose of 56 (was 12). Filled the Why/How of stubs L-211..L-213, L-228..L-230, L-239..L-244 from their runs' handoffs (Edit); shortened L-229's cut What under 400. Set R-159..R-170 from scratch setrules.sh, `--index`.
- Plan by Edit, `--plan` OK first time, apply: no topic rebuilt; lessons added to same-tables-proof (L-211 with L-183, L-243 with L-136/137), prove-on-the-target (L-230 pandas, L-213 timing, L-228 with L-174, L-229 with the split rule, L-244 own rule), changing-what-others-read (L-212 grep rule, L-239+L-240 and L-242 two new rules), new-fixture-or-csv-layout (L-241, own rule; when broadened, path trigger tests/data/synth.py). Headings rewritten to the plan's rules, every added lesson cited.
- New whens (why to open now) for what-a-load-decides (0 of 5 followed), contract-statistics (5 of 11), new-fixture (4 of 12). grid-numbers-and-anchors left as is (always is at 3).
- Evals: new case changing-what-others-read/rename-keys (2 graders), new-fixture/generated-tree-test (2 graders), prove-on-the-target grader 03-budget-last.
- Folded into data-code-map: fold-queue E-304, E-308, E-333 and the HOLD `_keys_only`/`tem_coverage` text (read in store.py: `_tem_side` reads `_load_collection(..., _keys_only=True)`, which reads `_member_keys`; `tem_coverage` and `tem_for` both go through `_tem_side`); E-350 (wafer_by helpers, tem_for, assign_tem, `_dies_as_collection`, series choice, `_migrate_w5`, tem.py dataset cells, align.py `check_only`/`only=`, schema DATASET/WAFERID_CSV/WAFER_BY, synth `fixture_tree`/`on_collection`/`by_ids`, test_wafer_by); E-359 (`one_csv_collection`, `load_sem_dataset`, `_stored_alignments`, `_overrides_as_cells`, one-csv ids in `_members`/`_wafer_by`, test_single_csv). Versions are no longer written in the map; changing-what-others-read names four caches plus SCHEMA_VERSION and says W5 moved only COLLECTION_FACTS_VERSION (to "3", `CollectionFacts.wafer_by`) with LOADER, FACTS, KEYS unchanged, as contracts.md 1.8's "Accepted as built (2026-12-15, builder-data W5-data-wafer-by)" bullet says.
- rules.md of builder-data rewritten: 28 lines, R-159..R-170 added as `proposed`.
- fold-queue.md: both builder-data sections deleted (marked DONE).

## checks
- `crew skills builder-data --check`: "OK lesson skills: every one is a complete skill"; listing "56 in a skill, 0 loose"; three always lists "in the brief of every run" (do-first 412 + 395 + 357 = 1,164 chars).
- `crew skills builder-data --plan`: "OK plan: 8 topic(s), 56 lesson(s), 0 retired".
- cache_fields.py on the tree: OK for LOADER '6', FACTS '2', COLLECTION_FACTS '3', KEYS '1'. Its stored list already has `CollectionFacts.wafer_by` under '3' (recorded in builder-data's W5 run): nothing to change.
- Read in code: store.py `SCHEMA_VERSION = "6"`, collfacts.py `COLLECTION_FACTS_VERSION = "3"`, semcsv `LOADER_VERSION = "6"`, `FACTS_VERSION = "2"`, `KEYS_VERSION = "1"`; checks/builder-data.py `test_seconds=300` (L-241's "240 s" stated as the limit then). D-45 in .claude/crew/decisions.md; contracts.md 1.8 lines 1327 and 1402.
- skill_names.py over builder-data's skills: OK, 408 names (`__eq__`, `__hash__` passed with `--known`, the 2 known library misses); over fold-queue.md OK (107).
- rule_text_check.py OK (224). check-lessons: 20 other roles' lessons unclaimed (L-234..L-238 and others; none of builder-data).

## left
- E-350's last bullet (W5-data-meta-filter needs per-member meta values) is a plan note for main, not a code-map line; not folded.
- data-code-map's "Readers outside semlab/data" (semlab/ui lines) not touched: builder-ui is in W5-ui-wafer-by, so it is a half-state.
- fold-queue.md still holds builder-plot, builder-ml, qa (their own digests; the open mend covers only scripts/) and HOLD builder-ui; qa item 8 (D-45 re-check) and item 7 wait for qa's per_wafer tests to settle.
- The hint notes on what-a-load-decides, contract-statistics, new-fixture count earlier runs; the new whens are measured only by later runs.
- Parts 2, 3, 4 of M3-steward-digest; other roles' digests.

## Discovered
- none

## Requests
- to main: approve or reword the proposed rules in docs/crew/roles/builder-data/rules.md (R-159..R-170, on 7 lines) => done when: each reads `approved: <date>` or is changed.
- to main: close E-304, E-308, E-333, E-350, E-359 (folded into builder-data's skills this run) => done when: their status is closed.
- to main: run builder-data's W5-data-meta-filter after `crew integrate steward` => done when: dispatched.

## Lessons
- the fold-queue's HOLD note expected the `_keys_only` branch to change in W5; reading the code showed `tem_for` now shares that path through `_tem_side`, which the note did not foresee => rule: when settling a HOLD note, read the callers of the held function as they are now, not only the lines the note names.
