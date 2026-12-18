---
name: lessons-builder-data-same-tables-proof
description: Use when a change alters which rows, members or dies a load or builder reads (a collection, a dies= load, groups, a speed path) and its tables must equal the old code, all rows or the csv alone, which is every run of this role.
---

# same-tables-proof

The contract promises that a narrower or faster path gives the same tables: a `dies=` load "never changes a table" (contracts 1.8), and a csv predicted in a collection "gets what it gets alone" (1.6, D-39). That promise broke silently in this role's own work: a fault shipped with W3-data-few-dies left the aligned features of the STR table empty with only a warning, because the tests that said "same tables" did not test what the product does. These rules make the comparison catch it.

## Do first

- Old code (scratch copy) against new on every fixture, value for value, per_wafer_edge at both care areas included; name each difference; count a planted case apart and the entries built.
- Fewer rows or `where=`: groups, tolerances, pitch and grid from the facts (`facts=`) or a guard; count per table the cells a fall-back changes.
- Tests store anchored specs as the product does, keep a one-die-row case, and assert their die selection.

## Rules

### Compare old code and new on every fixture, value for value, tally a deliberate case apart, and name each difference before the change counts

Before a change to groups, a load or a speed path is done, run a scratch copy of the code at the start of the run and the new code over every fixture: synth `make_data` and `Real`, `project_csvs`, sample_data, every tools.synth preset (per_wafer, per_wafer_edge and by_dataset among them; `many_large` for the 20 x 238k set), each csv and All SEM csv, per care area, and under both wafer rules (`wafer_by` 'dataset' and 'ids') when the change touches wafers. Compare with `assert_frame_equal(check_exact=True)` plus the report's `enters` and warnings. Write every difference in the handoff as intended or as a fault. For speed work, save the result before the first change and compare again after each step. When the run plants a case on purpose (a key stored in a new spelling, say), count the comparison with and without it, so what remains equal is a number, not an argument.

Why: the literal D-35 rule let a code column filled on every row take the structure group over (per_wafer_edge LAYER_CODE: FSW covered 90.6 % of its rows); only the old-against-new run over 151 frames showed it, and the 10 differing frames were each named. The speed work that took the STR table from 0.81 s to 0.52 s is trusted because the comparison log stayed identical after every step. In W5-data-single-csv the dump flagged `alignments()` as different on every fixture because the run had stored one override (Gk2) in a collection's spelling to test the new read; with Gk2 set aside it was equal on every fixture under 'ids'.

A name rule that widens which columns ride along (a rider rule by name) also turns a csv's own column of that spelling into a rider, and the group key of that csv moves with it. Plant such a csv, one with an own column of the new spelling, in the old-against-new run and tally its difference apart, like the planted override.

Why: only the planted csv showed its group key change; the fixtures alone were equal, so the run would have said "equal" over a case the rule changes. The archive holds only the What of L-338 so far.

Example: run 20261215-045719-6c7cd3 wrote scratch `compare_groups.py` (old features.py against new: key, features, n_rows, kind, layout); run 20261215-103116-bc5bf2 compared 1,797 alignment items on 15 cases, old on every row against new with facts plus a `dies=` load: 0 differences, after the first run of it found 1. Run 20261215-175909-7013bb reported "`alignments()` under ids is equal on every fixture once the override stored on purpose (Gk2) is set aside". For L-338 (run 20261217-031455-4e1482): the csv with an own column of the new rider spelling is the planted case, counted with and without it.

Lessons: L-136, L-137, L-243, L-338

### Compare cached objects attribute by attribute, never by pickled bytes, and count the entries built per kind and side before calling a comparison equal

Compare a facts object, a plan or any cached result through its attributes with a deep compare (frames by value), not by `pickle.dumps` bytes or file hashes. In every old-against-new dump, print per kind (load, groups, die tables, facts) and per side how many entries were built and how many came back as an error or a refusal; "equal" counts only when the built numbers are the expected ones and not zero, and the handoff quotes them.

Why: in W7-data-csv-label the bytes of `collection_facts` just built and of the same facts read back from their file differed with every value equal, so the byte compare could prove nothing about a display-only change. In W8-refined-points the dump read the die tables through an attribute that does not exist, every one of 187 tables was an error on both sides, and the first comparison said "equal" over nothing.

Example: tests/data/test_csv_label.py `_snapshot(ws)` and `_same(a, b, where=...)` compare `collection_facts` attribute by attribute; run 20261217-015756-3840c3 quoted "`build_die_table(tem=None)` (187 tables, 5,748 rows: frame, features, warnings, enters)" once the dump built them.

Lessons: L-292, L-322

### A column the workspace adds to a csv's table rides on an existing group, and old and new tables are proved equal on every fixture first

A column that the workspace adds to every load of a csv (IMG_DX / IMG_DY from the refined points, `store._with_moves`) is not a feature for the group rule to place: attach it to an existing location group, its key, rows and grid taken from that group's own features. Before building anything on the column, prove the load, `location_groups`, `build_die_table` and the collection facts equal to the old code on every fixture, less the new column.

Why: through the group rule as it stood, the moves would have formed a group of their own or changed the host group's key, and a changed key loses that group's stored alignments and every table built on them; the owner would see alignments vanish after a refinement with no error.

Example: W8-refined-points (run 20261217-015756-3840c3) added IMG_DX / IMG_DY after the csv's own features in `_load_sem_keyed`; its old-against-new run compared, over the tools.synth presets small to placed_approx, sample_data, synth.project_csvs and two `make_data` csv, each csv's load, `location_groups`, `build_die_table` and one-csv collection facts per care area before the moves were offered.

Lessons: L-323

### On fewer rows or under a condition, take what is read from the points from the whole data or guard it, run the guard on every fixture, and count per table the cells a fall-back or a differing cached thing changes

Anything decided from the positions themselves (D-35 groups, the gap tolerances of contracts 1.3, the die pitch, the grid and each point's cell in it) changes when a builder gets fewer rows. Take it from the whole data: the collection's facts (`Workspace.collection_facts`, passed as `facts=` to `load_sem_collection(dies=)` and to the three builders, contracts 1.6 and 1.8) or the member facts (`Workspace._whole_facts`). Where that is not possible, guard it, fall back with a warning, and run the guard itself over every fixture, printing what it kept. Before you call a fall-back necessary, or a cached thing's reuse wrong because it differs under a new condition (`where=`, D-48), build every table (STR, DIE all and aligned, predict, suggestions) on both paths and count the differing cells per table: take from the whole data only the value that differs, and say "not exact" only with the fixture and table where a cell differs; when none does, say which case no fixture holds yet.

Why: the first `dies=` filter was equal on the 20 x 238k set and on per_wafer, but per_wafer_edge's 4 kept dies per wafer read group A as a 156-row grid instead of 32, and 251 of 256 STR rows differed. The first stack check went the other way: it compared grid sizes, and on real (LOT03 has 28 rows, the stack 30) it threw the filter away. Later the default guard read every row on sample_data where STR and DIE were equal without it; only the predict table's grid differed, and the count per table showed that the grid alone had to come from the facts. In W6-data-scope-rows the facts under RECIPE A differed from every row's in dies (30 of 96), pitch and shift, yet the STR tables and suggestions of the D-44 path were equal, 0 of 7,200 cells, at both care areas: the facts differ, the tables they feed do not on any fixture so far.

Example: `store._stack_matches_facts` and `_anchors_resolve_alike` check the kept stack exactly when no facts are given; with `facts=` (W3-data-facts-grid) no check runs. tests/data/test_facts_grid.py asserts first that the default load falls back, then that the tables with facts equal every row's. Since D-48 a `dies=` load without facts guards against `collection_facts(where=)`; facts of another condition raise (`rows.check_facts_where`), and tests/data/test_scope_rows.py `FactsUnderWhereTest` compares a few-row load under RECIPE A with every kept row computed from scratch (126,342 cells).

Lessons: L-158, L-159, L-193, L-277

### A same-tables test stores anchored specs as the product does and has a one-die-row case

Build the alignment in a "same tables" test as the product stores it: anchored on the whole grid and saved with `save_project_alignment`, then read back through the builders. Never hand the builders `AlignmentSpec("series","row",0,...)` without an anchor. Keep a case whose kept dies all lie on one die row away from YINDEX 0, where the die pitch across rows cannot be measured.

Why: the W3-data-few-dies tests used unanchored specs, so a kept stack with an unmeasurable pitch passed "STR equal"; with the stored, anchored spec the aligned features were empty (real LE500, first 3 dies a wafer: 0 of 240 rows), with only the builder's "not on this csv's grid" warning. That shipped.

Example: tests/data/test_few_dies.py `aligns_for` gives anchored specs and `test_dies_on_one_die_row` holds the case; a `dies=` load on one die row now stays a few-row load, carrying the collection's pitch (contracts 1.8), and `test_dies_on_one_die_row_without_attrs` (test_facts_grid.py) proves the `facts=` path on it.

Lessons: L-181

### Choose a test's dies for what it tests and assert the choice

Pick the dies a test keeps on purpose: spread over rows and columns, inside the member the test means, or on one row when that is the case under test. Assert the choice in the test (distinct YINDEX and XINDEX, dies per member), so a fixture change cannot move the test onto another path unseen.

Why: `few_tem` took each wafer's first dies; on the real fixture they shared one die row, and on a split wafer they sat in another member, so the tests ran paths they did not name and the one-die-row fault hid behind them.

Example: `few_tem(tem, per_wafer, spread=True)` in tests/data/test_few_dies.py spreads the dies; `spread=False` keeps the old choice. tests/ui/fixtures.py `tem_project` has every die at (0, 0), so no pitch guard bites on it: do not take it as proof of a guard.

Lessons: L-182

### Test a multi-source input, or a number computed beside a load, with a member that lacks part of it or loses all its rows, against the load's or the per-member results

When a function starts taking a collection frame (SOURCEID), add a test where one member lacks a feature, a care area or a wafer, and assert the result equals the per-member results put together. When a function computes beside a load what the load would give (counts, drops, coverage) from other files, test it against the load's own output under both wafer rules and every care area, on a collection where one member loses all its rows.

Why: with `features="union"`, `location_groups` split a group when one member lacked a feature, and the builders took points from `g.features[0]` only, so that member lost the whole group; every single-csv test passed. `meta_values` under 'ids' counted every csv, because the dropped wafers were recorded after the "no row left" `continue`, so a member whose only wafer the rule dropped was counted whole; only the test against the load's `value_counts` showed it.

Example: tests/data/test_collections.py `test_collection_alignments_feed_the_builders` compares the stacked tables with the per-file tables put together, under both pandas. tests/data/test_meta_filter.py `MetaValuesTest.test_counts_equal_the_loads_under_both_wafer_rules` compares `Workspace.meta_values` with the load's counts (the meta files, `_MemberMeta`, read no table).

Lessons: L-79, L-249

### A same-as-the-csv-alone comparison gives both sides the same alignments and sorts a difference before calling it a fault

Align the same groups on both sides. When the comparison fails, first count the differing rows by cause: different numbers on the same group, or a group that exists on one side only. Under D-39 a member's prediction must equal its csv alone; three differences are on purpose (contracts 1.6: a member whose grid lacks the anchored TEM row, cells a member does not have, the last digit of a DIE prediction).

Why: the first sample_data comparison failed on 3,050 of 33,050 rows: LOT01_grid's groups B and C exist on the csv alone but not on the collection, and had been aligned on one side only. The numbering itself was right.

Example: tests/data/test_output_rowcol.py `SampleDataTest` aligns group A only on both sides.

Lessons: L-114

### A test across selections makes its prediction from measured values and the die, never from grid numbers

A fake prediction built from ROW/COL differs between a collection and a member by construction. Build it from what is the same on every selection: the measured value and the die.

Why: `fake_prediction` in test_inference is built from ROW/COL, so a comparison of outputs across selections would fail on the fixture, not on the code.

Example: test_output_rowcol.py `_prediction(pt)`: "a function of the measured values and the die, not of the frame's numbers".

Lessons: L-115

### When only distinct keys are needed, reduce each member to them before the stack, and keep that subset beside the table cache with its own version

A function that needs only keys (die sets, coverage, lot and wafer lists) drops each member to its distinct key rows before the members are stacked, and the handoff quotes the process peak on the 20 set before and after. When such a call runs often (a status job, every choose), store that small subset once as a file of its own beside the table cache, named by the table key and with its own version, and read only it: the whole table is then not unpickled at all. Prove the file's result equal to the whole-table result on every fixture, cold (no file), warm and after a csv change.

Why: on the 20 x 238k set `tem_coverage` held 1.15 GB while every other step stayed under 0.2 GB, because it made die sets from every row's keys after the stack; one row per (die, care area) of each member cut it under 0.2 GB. It still took 1.6 s warm: 0.4 s unpickling 20 tables and the rest per-row work on rows it then dropped (360 kept of 237,780 a member). Reading the keys file it takes 0.06 to 0.11 s, traced peak 3 MB from 73 MB, 0 differing cells.

Example: `store._load_collection(..., _keys_only=True)` reads each member's keys file through `Workspace._member_keys` (`_MemberKeys`, `KEYS_VERSION`, cut by `_keys_table`, kept as `tables/facts/<table key>.keys.pkl`) and keeps one row per (die, care area) after the wafer rules; every other collection load writes a missing one through `_keep_member_keys`. `tem_coverage` and `tem_for` read it through `_tem_side`. The meta file (`_MemberMeta`, `META_VERSION`, for `meta_values`) and the dies file (`_MemberDies`, `DIES_VERSION`, for `tem_coverage(where=)`, D-48) are built the same way beside it. A new file beside a cache also needs its version in `cache_fields.py` and the folder counts in tests/ updated (changing-what-others-read).

Lessons: L-183, L-211

## Before hand-back

- The handoff names the fixtures compared (per_wafer_edge 500 and 1000 among them), the entries built per kind and side (not zero, not errors), the count of differences, and each difference as intended or a fault.
- A new "same tables" test uses anchored stored specs, asserts its die selection, and fails on a scratch copy of the old code where it should.
- A collection test has a member lacking part of the input (and, for a count beside a load, a member losing all its rows); both pandas (`py -3.12` check, `.venv` tests/data) pass it.
- A guard's fall-back is quoted with the differing cells per table it prevents (0 in a table means that table did not need it).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- docs/spec/contracts.md 1.8 "A few dies of many large csv" and 1.6 "A csv predicted in a collection gets what it gets alone": what must stay equal.
- grid-numbers-and-anchors: why ROW/COL differ between a collection and a member; data-code-map: where the facts and the `dies=` helpers live.
