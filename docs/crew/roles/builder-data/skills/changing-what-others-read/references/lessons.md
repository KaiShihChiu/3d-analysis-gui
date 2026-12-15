# Lessons behind lessons-builder-data-changing-what-others-read

## L-28 — 2026-12-14 — [crew-builder-data] Adding two by_die columns broke an exact column-list asserti
- What: [crew-builder-data] Adding two by_die columns broke an exact column-list assertion in another test module => rule: after changing a result's columns, grep tests/data for the old column list before running the check
- Why: exact column-list assertions live in modules other than the one under change (and in tests/e2e and tests/ml, which read data results), so the break shows only in a full-suite run, after the role thought it was done
- How to apply: before running the check, Grep tests/ (all folders, not only the role's) for a distinctive column of the old list, e.g. `BY_DIE_COLUMNS` or `'agrees'`; prefer asserting through the module's exported constant over a literal list
- Rule: After changing the columns of a result, a public shape or where a guard sits, grep every tests/ folder for the old list or the old guard and update those tests in the same run
- Source: handoff-rule of run 20261214-212244-dfd863#061a5bcd6c

## L-33 — 2026-12-14 — [crew-builder-data] The contract's "2.5 in a die column is (2, 5)" contradicted
- What: [crew-builder-data] The contract's "2.5 in a die column is (2, 5)" contradicted my own `parse_die_label("31.2") is None` test from W2 => rule: when a contract line moves a guard (here into the sniffer), grep the tests for the old guard and update them in the same run
- Why: a test written to pin the old guard (`parse_die_label("31.2") is None`) contradicts the new contract line, and the role finds it only in the full-suite run after it thought the change was done
- How to apply: when a contract line moves or changes a guard (here: the content guess left `parse_die_label` for `sniff_tem_csv` in `semlab/data/tem.py`), Grep tests/ for the function and its old inputs before running the check, and change those asserts in the same run (same rule as L-28)
- Rule: After changing the columns of a result, a public shape or where a guard sits, grep every tests/ folder for the old list or the old guard and update those tests in the same run
- Source: handoff-rule of run 20261214-213321-6792d4#db05d070d8

## L-43 — 2026-12-14 — [crew-builder-data] Adding SemTable.source_names would have made old cached pick
- What: [crew-builder-data] Adding SemTable.source_names would have made old cached pickles lack the field (AttributeError on access), so LOADER_VERSION was bumped => rule: a new field on a pickled result bumps its cache version in the same change
- Why: the table cache (`semlab/data/cache.py`) unpickles results written by older code; a dataclass loaded from an old pickle lacks the new field and fails with AttributeError on first access, in the owner's workspace rather than in a fresh test
- How to apply: when a field is added to `SemTable` or any result that `load_sem_cached` stores, bump `LOADER_VERSION` in `semlab/data/semcsv.py` (now "2" for `source_names`) with a comment naming the field, and keep a test that an old-version pickle is not read
- Rule: A new field on a pickled or cached result bumps its cache version (LOADER_VERSION) in the same change
- Source: handoff-rule of run 20261214-215515-c3e7dd#52b1e039de

## L-99 — 2026-12-15 — [crew-builder-data] The first warm read after a load that corrected the roles pa
- What: [crew-builder-data] The first warm read after a load that corrected the roles parsed every csv again (2.85 s for 20 members), because the Workspace stores the corrected roles and the cache key includes the roles => rule: when a load changes anything that goes into the cache key, store the result under the new key as well, and run the bench with several warm reads to see it
- Why: `Workspace.load_sem` stored the corrected roles and the cache key includes the roles, so the first warm read after the load parsed every csv again: 2.85 s for 20 members against a 2 s budget (run 20261215-014430-d8aec1)
- How to apply: when a load changes anything that goes into the cache key (roles, name map), store the result under the new key as well, and run the bench with several warm reads in a row, not one
- Rule: When a load changes anything in the cache key, store the result under the new key too and bench several warm reads
- Source: handoff-rule of run 20261215-014430-d8aec1#66ad0c8c9e

## L-107 — 2026-12-15 — [crew-builder-data] qa's D8 test counted warnings holding "7"; my first refusal
- What: [crew-builder-data] qa's D8 test counted warnings holding "7"; my first refusal message named only coordinates and broke it, though the row number is what the reader knows the alignment by => rule: a message that replaces grid numbers with coordinates keeps the numbers the user saw ("Row 7 ... on the grid it was found on") beside the new ones
- Why: qa's D8 test counted warnings holding "7"; the first refusal message named only coordinates and broke it, though the row number is what the reader knows the alignment by (run 20261215-021324-531f81)
- How to apply: when a message gains coordinates, keep the grid numbers the user saw beside them ("(Row 7, forward, offset +2 on the grid it was found on)"), and Grep tests/ (e2e too) for asserts on the old text
- Rule: A message that adds coordinates keeps the grid numbers the user saw beside them
- Source: handoff-rule of run 20261215-021324-531f81#842fd42f2a
