---
name: lessons-builder-data-changing-what-others-read
description: Use when you change a column, a field, a cached result, its cache key, a guard or a message that tests, other packages or the owner's caches already read, which is most runs of this role.
---

# changing-what-others-read

builder-data's results are read by tests in other modules, by tests/ml and tests/e2e, by the UI, and by pickles already on the owner's disk. A change that is right in the module under work breaks one of those readers, and the break shows only in the full suite, in qa's run or in the owner's next warm read.

## Do first

- Grep all of tests/ (e2e too) for the old column, field, guard input or message text.
- A field on `SemTable`/`ColumnRoles` bumps `LOADER_VERSION`; run `scripts/cache_fields.py`.
- A load that changes the cache key stores under the new key; bench several warm reads.

## Rules

### Grep every tests/ folder for the old column list or the old guard and fix those tests in the same run

After changing a result's columns or moving a guard, search every tests/ folder for the old names or the old inputs, and update each assert in the same run. Where a test compares against a literal list, make it use the module's constant (`BY_DIE_COLUMNS`, `PAIR_COLUMNS`).

Why: two new `by_die` columns broke an exact column-list assertion in another test module; and the contract's "2.5 in a die column is (2, 5)" contradicted the role's own older test `parse_die_label("31.2") is None`. Both surfaced only in the full-suite run, after the change looked done.

Example: adding `r2_chance` and `determined` to `BY_DIE_COLUMNS` in `semlab/data/align.py`: Grep tests/ for `'agrees'` finds every literal list. For the guard: the content guess moved from `parse_die_label` into `sniff_tem_csv` (`semlab/data/tem.py`, `_all_die_labels`), so Grep tests/ for `parse_die_label(` and its old decimal inputs.

Lessons: L-28, L-33

### Bump LOADER_VERSION in the same change that adds a field to a cached result

`load_sem_cached` (`semlab/data/cache.py`) stores pickled `SemTable` results keyed with `LOADER_VERSION` (`semlab/data/semcsv.py`, "6" now). Any field added to or removed from `SemTable` or `ColumnRoles`, or a change in what a cached frame holds, moves the version, with a comment naming why.

Why: `SemTable.source_names` (W2f) would have made every older pickle raise AttributeError on first access, in the owner's workspace rather than in a fresh test; later bumps (3: `sources`, 4: `files`/SRCROW, 5 and 6: text columns) each changed what a cached frame means.

Example: `python docs/crew/roles/builder-data/skills/changing-what-others-read/scripts/cache_fields.py` fails when the fields changed and the version did not; after a bump it says "run with --record", which main does at integration (this folder is read-only for the role).

Lessons: L-43

### When a load changes anything in the cache key, store the result under the new key too and bench several warm reads

The cache key of a SEM table includes its roles (and name map). If a load decides or corrects something that goes into the key and the Workspace stores it, the next read asks under the new key: store the result there as well, or keep the key independent of what the load decides. Bench with several warm reads in a row, since the first warm read is the one that misses.

Why: `Workspace.load_sem` stored the corrected roles, so the first warm read after a load parsed every csv again: 2.85 s for 20 members against a 2 s budget. One warm read in the bench would have hidden it.

Example: the E-131 build pickled the table under the corrected roles' key too; under D-33 a 'scan' load passes no roles, so the roles-less key stays the same and the second pickle was dropped. The bench then read "cold 3.32 s, then 0.56, 0.49, 0.46, 0.48 s".

Lessons: L-99

### A message that adds coordinates keeps the grid numbers the user saw beside them

When a warning or error changes what it names (coordinates instead of row numbers, a new form of a die label), keep the words the user and the tests already know beside the new ones, and Grep tests/ (e2e too) for asserts on the old text.

Why: qa's D8 test counted warnings holding "7"; the first anchored refusal named only coordinates and broke it, though the row number is what the reader knows the alignment by.

Example: `resolve_spec`'s refusal in the builders reads "No row at y 2.95 (within 0.09) ... (Row 7, forward, offset +2 on the grid it was found on)", and `tests.e2e.test_d_alignment` passes without an edit.

Lessons: L-107

## Before hand-back

- Grep of tests/ for every old column, field, guard input or message text returns only updated asserts.
- `scripts/cache_fields.py` prints OK (after a bump: ask main for `--record` in Requests).
- After a load or cache change, the handoff quotes a cold read and at least three warm reads. Name changed columns for builder-ml / builder-ui / qa in Requests.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/cache_fields.py` and `scripts/cache_fields.json`: the cached classes' fields and the version they were recorded under.
