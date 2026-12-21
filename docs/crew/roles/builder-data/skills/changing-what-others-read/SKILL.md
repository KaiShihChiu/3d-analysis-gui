---
name: lessons-builder-data-changing-what-others-read
description: Use when you change a column, a value rule, a cached structure, its cache key, a guard, a message or a name that tests, other packages or the owner's caches already read, which is every run of this role.
---

# changing-what-others-read

builder-data's results are read by tests in other modules, by tests/ml and tests/e2e, by semlab/ui, and by pickles already on the owner's disk. A change that is right in the module under work breaks one of those readers, and the break shows only in the full suite, in qa's run, or in the owner's next warm read.

## Do first

- Grep all of tests/ (e2e, ui too) for the old column, guard input, message text, literal values and cache-folder counts.
- A cache layout change bumps that cache's own version in the same edit; prove the first warm load over old files.
- Before renaming keys or a private helper, Grep semlab/ and tests/ outside semlab/data; list the joins under Requests.

## Rules

### Grep every tests/ folder for the old columns, guard inputs, literal values and cache-folder counts, and fix those tests in the same run

After changing a result's columns, moving a guard, or changing the values a rule gives, search every tests/ folder for the old names, the old inputs and the old literal values, and update each assert in the same run. Where a test compares against a literal list, make it use the module's constant (`BY_DIE_COLUMNS`, `PAIR_COLUMNS`). Before writing a new file kind into a cache folder, Grep tests/ for `listdir`, `glob` and file counts over that folder too.

Why: two new `by_die` columns broke an exact column-list assert in another test module, and the contract's "2.5 in a die column is (2, 5)" contradicted the role's own older test; both showed only in the full suite. D-37 changed values, not names: `S012_INT` now gives detector 'BSE' and TOPO1 gives 'topo1', and two asserts in tests/data/test_names.py held '' and 'TOPO%d'. A grep for the literal values found them before the check ran; a grep for names would not have. `test_few_dies.test_facts_files_are_rebuilt_without_an_error` counts the files in `tables/facts` exactly, so the keys files would have failed it.

Example: adding `r2_chance` and `determined` to `BY_DIE_COLUMNS` (`semlab/data/align.py`): Grep tests/ for `'agrees'` finds every literal list. For D-37: Grep tests/ for `TOPO` and for `detector` next to `''` (`test_renamed_names`, `test_suggest`). For the keys files (W3-data-status-time) a Grep for `listdir` found test_few_dies' count; each new file kind beside them moved it again (the meta files of W5-data-meta-filter, the dies files of D-48: 16 files, 22 after the csv change, read in `test_facts_files_are_rebuilt_without_an_error`). D-48's schema 7 moved the literal "6" in six test files (test_channel_case, test_collections, test_main_feature, test_names, test_store, test_wafer_by).

When a schema number moves (`SCHEMA_VERSION` in `semlab/data/store.py`), first list every literal of it in tests/: Grep the quoted old number next to "schema_version" and `SCHEMA_VERSION`, then bump them all in one script written at a literal scratch path.

Why: the first run of the new tests passed at once because the old tests' schema literals had been found by Grep before the edit and bumped by one script. The archive holds only the What of L-379 so far.

Lessons: L-28, L-33, L-146, L-212, L-379

### Bump a cache's own version in the same edit that changes its layout, and prove the first warm load over old files on a tree generated into scratch

Six caches carry their own version (read each value in its file; numbers here go stale): the table pickle (`LOADER_VERSION` in `semlab/data/semcsv.py`; fields of `SemTable` and `ColumnRoles`), each member's facts (`store.FACTS_VERSION`; `_MemberFacts`, `_WholeFacts`), each member's keys file (`store.KEYS_VERSION`; `_MemberKeys`, whose df `_keys_table` cuts: a change of that cut changes no field, so it bumps `KEYS_VERSION` by hand), each member's meta file (`store.META_VERSION`; `_MemberMeta`, for `meta_values`), each member's dies file (`store.DIES_VERSION`; `_MemberDies`, for `tem_coverage(where=)`, D-48) and the collection's facts (`collfacts.COLLECTION_FACTS_VERSION`; `CollectionFacts` and the `DiePitch`, `PositionGrid`, `LocationGroup` it holds). A field added, removed or reordered in one of them bumps that version in the same edit, with a comment naming the change; the member files' versions move without `LOADER_VERSION` (contracts 1.8). A change of meaning with no field changed bumps by hand too (`COLLECTION_FACTS_VERSION` went to "4" when the notes and warnings of a plain collection changed meaning). The other way needs no bump: every file under `tables/facts` is named from the member's table cache key, which holds `LOADER_VERSION` (`store._whole_facts`, `_member_summary`, `_collection_facts_name`), so a `LOADER_VERSION` bump already sets old files aside; the facts names also hold `["gap rule", GAP_RULE]` and, under a condition, the `where`, so a new grid rule or a new condition gets new files without a bump. The sqlite schema has its own `SCHEMA_VERSION` in store.py with a `_migrate*` step per bump (schema 7, D-48: `where_json` on the three alignment tables, added in place by `_migrate_where_column`). Then run one warm load on a workspace that holds files of the old layout and quote that it rebuilt without an error, what it wrote, and its time. The old code builds that workspace in one process and the new code opens it in another, so generate the tree into the run's scratch folder (`python -m tools.synth.make_fixtures --out <scratch>/tree --preset <name>`); `synth.fixture_tree` serves tests within one process.

Why: `synth.fixture_tree` deletes its tree when its process exits, so in W8-placement-proof the second process found the workspace's csv gone. `SemTable.source_names` would have made every older pickle raise AttributeError in the owner's workspace. The member facts tuple went from 4 to 5 fields while old files sat under the same FACTS_VERSION, and a warm load would have failed to unpack them; after the bump to '2' the first warm load rebuilt every file in 6.41 s with no error. D-48's `CollectionFacts.where` moved `COLLECTION_FACTS_VERSION` to "5"; a workspace written by the old code, opened by the new, wrote 7 files (the v5 facts and 6 dies files) and a second open wrote 0.

Example: `python docs/crew/roles/builder-data/skills/changing-what-others-read/scripts/cache_fields.py` (the check's cache fields step) fails when the fields of one group changed and its version did not: `SemTable`/`ColumnRoles` against `LOADER_VERSION`, `_MemberFacts`/`_WholeFacts` against `FACTS_VERSION`, `_MemberKeys` against `KEYS_VERSION`, `_MemberMeta` against `META_VERSION`, `_MemberDies` against `DIES_VERSION`, `CollectionFacts` and the classes it holds against `COLLECTION_FACTS_VERSION`. After a bump it records the new fields and version itself ("recorded as the new reference"), so the next change is measured from that bump. It reads fields only: the warm load over old files stays the proof that the new layout reads.

Lessons: L-43, L-173, L-332

### When a load changes anything in the cache key, store the result under the new key too and bench several warm reads

The cache key of a SEM table includes its roles and name map, and the facts files are named by that key plus the care area, the feature list and the gap constants. If a load decides or corrects something that goes into a key and the Workspace stores it, the next read asks under the new key: store the result there as well, or keep the key independent of what the load decides. Bench several warm reads in a row, since the first warm read is the one that misses.

Why: `Workspace.load_sem` stored the corrected roles, so the first warm read after a load parsed every csv again: 2.85 s for 20 members against a 2 s budget. One warm read in the bench would have hidden it.

Example: under D-33 a 'scan' load passes no roles, so the roles-less key stays the same; the bench then read "cold 3.32 s, then 0.56, 0.49, 0.46, 0.48 s".

Lessons: L-99

### A message that adds coordinates keeps the grid numbers the user saw beside them

When a warning or error changes what it names (coordinates instead of row numbers, a new form of a die label), keep the words the user and the tests already know beside the new ones, and Grep tests/ (e2e too) for asserts on the old text.

Why: qa's D8 test counted warnings holding "7"; the first anchored refusal named only coordinates and broke it, though the row number is what the reader knows the alignment by.

Example: `resolve_spec`'s refusal in the builders reads "No row at y 2.95 (within 0.09) ... (Row 7, forward, offset +2 on the grid it was found on)", and `tests.e2e.test_d_alignment` passes without an edit.

Lessons: L-107

### Before renaming keys, list every consumer that joins on them outside semlab/data under Requests, and fold test names through the product's matcher, asserting which csv a rewrite reached

A change that renames keys (a wafer, a lot, a die label, a new default spelling) breaks every reader that joins on the old spelling. Before building it, Grep semlab/ and tests/ outside semlab/data for the joins on those keys (`tem_values`, merges or sets on LOTID/WAFERID) and list each caller by file and line under `## Requests` to its owner, so main can plan their move in the same wave. In tests/data, feed inputs through the product's own matcher instead of rewriting literals, and pin the old mode only in the tests about the old rules. A test that rewrites a fixture's names folds them as the matcher does (case, inner blanks, the ".csv" ending) and asserts which csv and how many rows the rewrite reached before it asserts results.

Why: W5-data-wafer-by made a wafer the csv's name by default (D-45). Every tests/data test that fed `tem_values` (the file's lot and wafer) to a collection matched nothing at once; and on the finished data tree tests/ui had 12 failures and 1 error, most from TEM joins in semlab/ui (TemCache reading `tem_values`, project.py's die sets, model_jobs readiness) that no data-side rule could reach. Only `dies=` and `collection_die_rows` could be mapped on the data side. In W7-data-csv-label by_dataset's TEM named one csv "W05_LE.csv"; a test renaming TEM rows by exact name missed it, so the proof covered one csv fewer than it said.

Example: `synth.on_collection(ws, tem)` stores the TEM and reads it back through `Workspace.tem_for`, and `synth.by_ids(ws)` pins `wafer_by="ids"` for tests of the lot and wafer id rules. `Workspace._dies_as_collection` maps `dies=` given in the file's spelling. The UI callers went to builder-ui as a Request with file and line (W5-ui-wafer-by). `labels.label_key` folds case and inner blanks for display names.

Lessons: L-239, L-240, L-293

### A read-side rename maps only keys that name a wafer the data holds and keeps every other key as stored

When stored keys are renamed as they are read (overrides, alignments, coverage rows), build the map from the wafers the data holds, each old spelling to the new one, and pass every key that is not in the map through unchanged. Keep a test with a stored key that names a wafer the data does not hold.

Why: the first `alignments()` of W5-data-single-csv renamed every stored override, so test_store's override for W02 on a csv holding only W01 became the csv's name and landed on a wafer it was not stored for.

Example: `Workspace._stored_alignments` and `_overrides_as_cells` read a key stored in the csv's cells or in a collection's dataset spelling (`name`, `name:id`) and give it as `load_sem_dataset` spells the wafer; a key naming no wafer of the csv stays as stored.

Lessons: L-242

### Put a stack-wide change at the join of members so per-member caches stay in the member's own terms, and add a new input to a cache name only when it differs from the default

When a change applies to the whole stack (a scale of the units, say), apply it where a member joins the stack, not where the member is read, so each member's own caches (facts, keys) stay valid in the member's own terms and no version moves. When the change must enter a cache file's name (the facts name holding the factors), add the new input only when it differs from the default (factors not 1), so existing files keep their names on unchanged data.

Why: in run 20261218-120631-7b9e2e the scale went in at the join, so the member caches stayed valid; the facts name held the factors only when not 1, so no old file was renamed. The archive holds only the What of L-423 and L-424 so far.

Example: the mixed-unit collection of run 20261218-120631-7b9e2e (E-594): `CollectionFacts.unit_scale` in `semlab/data/collfacts.py` holds {dataset id: factor} of the members written in a larger unit; the facts name holds the factors only when one is not 1.

Lessons: L-423, L-424

### Keep a private name another package imports until it has a public call, and rename only with the old name kept

Before renaming or changing the signature of a private helper, Grep semlab/ and tests/ outside semlab/data for it. A name another package imports stays, with its behaviour, until a public call replaces it in a planned item; a rename keeps the old name as an alias meanwhile.

Why: semlab/ui/members.py imported `_member_labels`, `_combine_members` and `group_key` from `semlab.data.features` so the UI's per-member grouping was the data package's own (D-39); a rename there would have broken the UI's prediction path, which tests/data does not run.

Example: W3-data-collection-plan made the public calls (`Workspace.collection_plan`, `load_sem_member`, `CollectionPlan`), and since W3-ui-align-large members.py imports no private name of semlab.data (contracts 1.6); `_member_labels` and `_combine_members` are now used by features.py and store.py only. A Grep for the name over semlab/ and tests/ is what tells the next case.

### A new key in a stored or hashed record is added only when known, so old digests stay

Leave the field out of the text when it is unknown, so every old digest is unchanged. Compare old against new with a helper that leaves the new key out when one side lacks it, and pin the old digest from a scratch copy of the old code.

Why: (L-434 is a stub: the archive holds only its What) a new key in a stored or hashed record would change every old digest.

Example: run 20261218-202803-65cb91 met it (its handoff: .claude/crew/.state/handoffs/20261218-202803-65cb91.md); the record is not named in the archive.

Lessons: L-434

### Before a new module-level name in store.py, Grep the file's imports for it, and run test_store before the whole check

A new module constant can shadow a name imported from `schema`. Grep store.py's imports for the name first, then run one module that imports many schema names (tests/data/test_store.py) before the whole check.

Why: (L-473, L-479 are stubs) a new constant named STRUCTURE shadowed `schema.STRUCTURE` (the TEM column name) in store.py and failed 76 tests, found only by the whole check.

Example: runs 20261221-173046-438000 and 20261221-180835-9eda33 both lost a whole-check run to that one name.

Lessons: L-473, L-479

## Before hand-back

- Grep of tests/ for every old column, guard input, message text and old literal value returns only updated asserts.
- `scripts/cache_fields.py` prints OK for all six versions (a bump prints "recorded as the new reference"; nothing to ask of main); a layout change of any cache quotes the first warm load over old files.
- A private name renamed: Grep semlab/ and tests/ outside semlab/data for it is empty or the old name is kept. Changed columns or values are named for builder-ml, builder-ui or qa under Requests.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/cache_fields.py` and `scripts/cache_fields.json`: the fields of the six cached groups (table, member facts, member keys, member meta, member dies, collection facts) and the version each was recorded under.
- docs/spec/contracts.md 1.8: the facts files and their versions.
