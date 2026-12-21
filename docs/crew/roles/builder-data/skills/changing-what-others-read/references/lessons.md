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

## L-146 — 2026-12-15 — [crew-builder-data] The new rule changed two old asserts (detector `''` and `TOP
- What: [crew-builder-data] The new rule changed two old asserts (detector `''` and `TOPO%d` in test_names) that I found by grepping tests/ before running => rule: when a value rule changes (not a column), grep tests/ for literal values of the old rule too, not only names
- Why: D-37 (an image channel is one name whatever its case) changed values, not columns: `S012_INT` with pattern ("S{site}_INT", "internal") now gives detector 'BSE', not '', and a `{channel}` capture of TOPO1 gives 'topo1'. Two asserts in tests/data/test_names.py (`test_renamed_names` with detector '', `test_suggest` with 'TOPO%d') held the old values; a grep for the function names alone would not have found them, a grep for the literal values did, before the check ran.
- How to apply: when a rule changes the values a function returns (a spelling, a default, a detector), grep all of tests/ (e2e and ui too) for the old literal values as well as for the function names, and fix those asserts in the same run.
- Rule: When a rule changes values rather than columns, grep all of tests/ for the old literal values as well as the names
- Source: handoff-rule of run 20261215-063243-f341f1#ddcca3118c

## L-173 — 2026-12-15 — [crew-builder-data] I changed the facts tuple from 4 to 5 fields while files of
- What: [crew-builder-data] I changed the facts tuple from 4 to 5 fields while files of the old layout sat under the same FACTS_VERSION; a warm load would have failed to unpack them => rule: a cached structure's layout change bumps its version in the same edit, and the first warm load after it is part of the proof (it rebuilt in 6.41 s here, no error)
- Why: the member facts tuple went from 4 to 5 fields while files of the old layout sat in cache/tables/facts under the same FACTS_VERSION; a warm load in the owner's workspace would have failed to unpack them. `store.FACTS_VERSION` went to '2' in the same run, and the first warm load after the bump rebuilt every file in 6.41 s with no error; the next one took 1.98 s.
- How to apply: when a cached structure's layout changes (SemTable or ColumnRoles fields: LOADER_VERSION; member facts: store.FACTS_VERSION; collection facts: collfacts.COLLECTION_FACTS_VERSION), bump that version in the same edit with a comment naming the change, then run one warm load on a workspace holding old files and quote that it rebuilt without an error, and its time.
- Rule: A cached structure layout change bumps its own version in the same edit, and the first warm load over old files is part of the proof
- Source: handoff-rule of run 20261215-094742-ad9051#b8deb4a223

## L-212 — 2026-12-15 — [crew-builder-data] A new file kind in `tables/facts` would have broken `test_fe
- What: [crew-builder-data] A new file kind in `tables/facts` would have broken `test_few_dies`'s exact file count and version check. A Grep for listdir on the folder found it before the run => rule: before adding a file beside a cache, Grep tests/ for listdir/glob/counts of that folder and update them in the same change
- Why: `test_few_dies.test_facts_files_are_rebuilt_without_an_error` counted the files in `tables/facts` exactly and checked their versions, so the new keys files would have failed it in the check. The Grep found it before the run; the test now counts 10/14 files with 3 keys files and checks `KEYS_VERSION`.
- How to apply: before writing a new file kind into a cache folder, Grep all of tests/ for `listdir`, `glob`, `scandir` and file counts over that folder, and update each one (and any version it checks) in the same change.
- Rule: Before adding a file beside a cache, grep tests/ for listings and counts of that folder and update them in the same change
- Source: handoff-rule of run 20261215-140813-cedab0#91b83eb671

## L-239 — 2026-12-15 — [crew-builder-data] The new default renamed collection wafers, so every test fee
- What: [crew-builder-data] The new default renamed collection wafers, so every test feeding raw TEM to a collection failed at once => rule: when a default changes keys, route test inputs through the product's matcher (tem_for via synth.on_collection) and pin the old mode only in tests of the old rules
- Why: W5-data-wafer-by made 'dataset' the default (D-45), so a collection's wafers took the csv names and every test that fed `tem_values` (the file's lot and wafer) to a collection matched nothing at once. `synth.on_collection` (store the TEM, read it back with `Workspace.tem_for`) fixed them; `synth.by_ids` pins 'ids' only in tests of the old lot and wafer rules.
- How to apply: when a default changes keys, route test inputs through the product's matcher (`synth.on_collection`, `Workspace.tem_for`) instead of rewriting literals; pin the old mode (`synth.by_ids`) only in tests about the old rules, and say so in the test's docstring.
- Rule: When a default changes keys, route test inputs through the product's matcher and pin the old mode only in tests of the old rules
- Source: handoff-rule of run 20261215-162307-34b8cc#eef6deef1c

## L-240 — 2026-12-15 — [crew-builder-data] The UI's TEM joins live in UI code, so no data-side rule cou
- What: [crew-builder-data] The UI's TEM joins live in UI code, so no data-side rule could keep them working after the rename; only `dies=` could be mapped => rule: before a change that renames keys, grep every consumer that joins on those keys outside my area and list them in Requests before building
- Why: after the wafer rename, 12 tests/ui failures and 1 error came on the finished data tree, most from TEM joins in semlab/ui (TemCache reading `tem_values`, project.py `tem_dies`, model_jobs readiness, features.py `_tem_dies`); semlab.data could map only `dies=` and `collection_die_rows` (`_dies_as_collection`), and the list of UI callers reached builder-ui only at hand-back.
- How to apply: before building a change that renames keys (a wafer, a lot, a die label), Grep semlab/ and tests/ outside semlab/data for the joins on those keys (`tem_values`, merges on LOTID/WAFERID) and list each caller by file and line under Requests to its owner, so main can plan the move in the same wave.
- Rule: Before a change that renames keys, grep every consumer that joins on them outside semlab/data and list them under Requests before building
- Source: handoff-rule of run 20261215-162307-34b8cc#b4f877ba6c

## L-242 — 2026-12-15 — [crew-builder-data] My first `alignments()` renamed every stored override, so a
- What: [crew-builder-data] My first `alignments()` renamed every stored override, so a key naming a wafer the csv does not hold (test_store's W02 on a csv of W01 alone) became the csv's name => rule: a read-side rename maps only keys that name a wafer the data holds, and keeps every other key as stored
- Why: W5-data-single-csv's first `alignments()` mapped every stored override key to the csv's dataset spelling, so test_store's override for W02 on a csv holding W01 alone became the csv's name and landed on a wafer it was not stored for. `Workspace._stored_alignments` now maps a key only when it names a wafer the csv holds (in its cells or a collection's spelling) and keeps the others as stored.
- How to apply: in a read-side rename of stored keys, build the map from the wafers the data holds (each old spelling to the new one) and pass every key not in the map through unchanged; keep a test with a stored key naming a wafer the data does not hold.
- Rule: A read-side rename maps only keys that name a wafer the data holds and keeps every other key as stored
- Source: handoff-rule of run 20261215-175909-7013bb#c2eb1b6b5e

## L-293 — 2026-12-16 — [crew-builder-data] by_dataset's TEM names W05_LE as "W05_LE.csv", so a test tha
- What: [crew-builder-data] by_dataset's TEM names W05_LE as "W05_LE.csv", so a test that renamed TEM rows by exact name missed that csv => rule: when a test rewrites a fixture's names, fold them as the product's matcher does (case, ".csv"), and assert which csv the rewrite reached.
- Why: the by_dataset fixture's TEM Dataset column names one csv "W05_LE.csv", and the product matches it to the SEM csv W05_LE by folding case and the ".csv" ending; a test that renamed TEM rows by exact name silently left that csv out, so the proof covered one csv fewer than it claimed.
- How to apply: when a test rewrites names in a fixture (TEM Dataset, a csv name, a label), fold them as the product's matcher does (`labels.label_key`, `Workspace.tem_for`, `synth.on_collection`) and assert which csv and how many rows the rewrite reached before asserting results.
- Rule: When a test rewrites a fixture's names, fold them as the product's matcher does (case, .csv) and assert which csv the rewrite reached
- Source: handoff-rule of run 20261216-192042-6170db#82c23c2b44

## L-332 — 2026-12-17 — [crew-builder-data] `synth.fixture_tree` deletes its tree when the process exits
- What: [crew-builder-data] `synth.fixture_tree` deletes its tree when the process exits, so a workspace built by one process over it could not be opened by the next => rule: a warm-over-old proof across two processes generates its tree into the scratch folder (`python -m tools.synth.make_fixtures --out <scratch>/tree --preset ...`).
- Why: `synth.fixture_tree` (tests/data/synth.py) shares a generated tree within one process and deletes it at exit; in the warm-over-old proof of W8-placement-proof the old code built a placed_approx workspace in one process and the new code, in a second process, found its tree gone.
- How to apply: for a proof that spans two processes (old code builds, new code opens), generate the tree once with `python -m tools.synth.make_fixtures --out <scratch>/tree --preset <name>` and point both processes at it; keep `synth.fixture_tree` for tests within one process.
- Rule: A warm-over-old proof across two processes generates its tree into the scratch folder with tools.synth.make_fixtures, not synth.fixture_tree
- Source: handoff-rule of run 20261217-024025-1aed6c#8ee175adb1

## L-379 — 2026-12-17 — [crew-builder-data] The first run of the new tests passed at once because the ol
- What: [crew-builder-data] The first run of the new tests passed at once because the old tests' schema literal list was found by Grep before editing and bumped by one script => rule: when a schema number moves, list every literal of it in tests/ first (Grep the quoted old number with "schema_version" and `SCHEMA_VERSION`), and bump them in one script at a literal scratch path.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-181714-2b1e61#2132e1f494

## L-423 — 2026-12-18 — [crew-builder-data] A member's own caches (facts, keys) stayed valid because the
- What: [crew-builder-data] A member's own caches (facts, keys) stayed valid because the scale was applied where the member joins the stack, not where it is read => rule: put a stack-wide change at the join of members, so the per-member caches stay in the member's own terms and no version moves.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-120631-7b9e2e#2f6e84c7dd

## L-424 — 2026-12-18 — [crew-builder-data] The facts name had to hold the factors only when not 1 => ru
- What: [crew-builder-data] The facts name had to hold the factors only when not 1 => rule: a new input to a cache name is added only when it differs from the default, so existing files keep their names on unchanged data.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-120631-7b9e2e#70cbfe812d

## L-434 — 2026-12-18 — [crew-builder-data] A new key in a stored/hashed record would change every old d
- What: [crew-builder-data] A new key in a stored/hashed record would change every old digest => rule: add the field only when known (left out of the text when unknown) so old digests are unchanged, and compare old against new with a helper that leaves the new key out when one side lacks it; pin the old digest from a scratch copy of the old code.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-202803-65cb91#e9c86c6d0c

## L-473 — 2026-12-21 — [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCT
- What: [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCTURE (the TEM column name) in store.py and failed 76 tests, found only by the whole check => rule: before a new module-level name in store.py, Grep the file's imports for it, and run one module that imports many schema names (test_store) before the whole check.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173046-438000#8658980801

## L-479 — 2026-12-21 — [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCT
- What: [crew-builder-data] A new module constant named STRUCTURE shadowed schema.STRUCTURE (the TEM column name) in store.py and failed 76 tests, found only by the whole check => rule: before a new module-level name in store.py, Grep the file's imports for it, and run test_store before the whole check.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-180835-9eda33#dbda6c05ca
