# Lessons behind lessons-builder-data-same-tables-proof

## L-79 — 2026-12-15 — [crew-builder-data] The union-features stacked frame silently split a group (new
- What: [crew-builder-data] The union-features stacked frame silently split a group (new key, lost alignment) and the builders took points from `g.features[0]` only; both passed every single-csv test => rule: when a function gains a multi-source input, test it with a source that lacks part of the input against the per-source result put together
- Why: with `features="union"`, `location_groups` split a group when one member lacked a feature (new key, lost alignment), and the builders took points from `g.features[0]` only, so that member lost the whole group; every single-csv test passed (run 20261214-235808-618ee0)
- How to apply: when a function gains a multi-source input (a collection frame with SOURCEID), test it with a member that lacks part of the input against the per-source results put together, as test_collections `test_collection_alignments_feed_the_builders` does
- Rule: When a function gains a multi-source input, test it with a source that lacks part of the input against the per-source results put together
- Source: handoff-rule of run 20261214-235808-618ee0#1feaae814d

## L-114 — 2026-12-15 — [crew-builder-data] My first sample_data comparison failed on 9 % of rows that h
- What: [crew-builder-data] My first sample_data comparison failed on 9 % of rows that had nothing to do with numbering: groups exist on the csv alone that the collection does not have, and I had aligned them on one side only => rule: a "same as the csv alone" comparison gives both sides the same alignments, and a difference is first sorted into numbering vs which groups exist before it is called a fault
- Why: the first sample_data comparison failed on 9 % of rows (3,050 of 33,050): LOT01_grid's groups B and C exist on the csv alone but not on the collection (D-25), and had been aligned on one side only (run 20261215-024308-694bc6)
- How to apply: in a "same as the csv alone" test give both sides the same alignments (group A only, as test_output_rowcol does), and sort any difference into numbering vs which groups exist before calling it a fault
- Rule: A same-as-the-csv-alone comparison gives both sides the same alignments and sorts a difference into numbering or groups before calling it a fault
- Source: handoff-rule of run 20261215-024308-694bc6#667fa766ec

## L-115 — 2026-12-15 — [crew-builder-data] The old `fake_prediction` is built from ROW/COL, so it diffe
- What: [crew-builder-data] The old `fake_prediction` is built from ROW/COL, so it differs between frames by construction => rule: a test comparing outputs across selections uses a prediction made from the measured values and the die, never from grid numbers
- Why: `fake_prediction` in test_inference is built from ROW/COL, so its values differ between frames by construction, and a comparison across selections would fail on the fixture, not on the code (run 20261215-024308-694bc6)
- How to apply: in a test comparing outputs across selections, make the prediction from the measured value and the die (test_output_rowcol `_prediction`), never from grid numbers
- Rule: A test comparing outputs across selections makes its prediction from measured values and the die, never from grid numbers
- Source: handoff-rule of run 20261215-024308-694bc6#0cee725972

## L-136 — 2026-12-15 — [crew-builder-data] The literal 90 % rule merged the structure group into a code
- What: [crew-builder-data] The literal 90 % rule merged the structure group into a code column filled on every row (FSW covered 90.6 % of LAYER_CODE's rows), which I saw only beca [cut here: 75 of 475 characters] => rule: a change to location_groups is compared against the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), and each difference is named before the change counts as done
- Why: the literal D-35 rule (a bucket joins a group it covers at 90 %) let a code column filled on every row take the structure group over: per_wafer_edge's LAYER_CODE has 35,100 rows and FSW 30,000 of them (90.6 %), and FSW's holes were exactly the EDGE, SITE and OVL rows. Only scratch compare_groups.py, the old features.py against the new on 151 frames (make_data, Real, project_csvs, sample_data, every tools.synth preset, each csv and All, per care area), showed it: 141 frames equal, 10 different and each named (the D-35 case), and the apart-guard was added before hand-back.
- How to apply: before a change to location_groups (or anything that decides groups) counts as done, run a scratch copy of the old code and the new code over every fixture (synth make_data and Real, project_csvs, sample_data, every tools.synth preset with per_wafer_edge, each csv and All SEM csv, per care area), compare key, features, n_rows, kind and layout, and name every difference in the handoff as intended or a fault.
- Rule: Compare a change to groups, a load or a speed path with the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), value for value, and name each difference before it counts as done
- Source: handoff-rule of run 20261215-045719-6c7cd3#d666c0de28

## L-137 — 2026-12-15 — [crew-builder-data] Sharing one sort between gap_tolerance and cluster_1d and co
- What: [crew-builder-data] Sharing one sort between gap_tolerance and cluster_1d and counting with integer codes took the STR table from 0.81 to 0.52 s with the same table => rule: speed work on a public step saves the result first and asserts value-for-value equality after each change, and reruns the fixture comparison
- Why: the speed work on location_groups and gap_tolerance (shared sort per axis, integer codes, `_grid_labels`) took the per_wafer STR table from 0.812 s to 0.516 s. The table was saved before the work and compared with assert_frame_equal(check_exact=True) after each step, with `enters` and warnings equal, and the 151-frame group comparison was rerun after each change with a log identical line for line; so the gain is known to be of the same result.
- How to apply: before restructuring a public step for speed, save its result on the target fixture; after each change assert value-for-value equality (assert_frame_equal(check_exact=True), plus the report's enters and warnings) and rerun the every-fixture comparison; quote the bench per stage.
- Rule: Compare a change to groups, a load or a speed path with the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), value for value, and name each difference before it counts as done
- Source: handoff-rule of run 20261215-045719-6c7cd3#72bbc0ff29

## L-158 — 2026-12-15 — [crew-builder-data] The row filter passed on the 20 x 238k set and on per_wafer,
- What: [crew-builder-data] The row filter passed on the 20 x 238k set and on per_wafer, but per_wafer_edge's 4 kept dies per wafer read a 156-row grid in [cut here: 66 of 466 characters] => rule: a change that hands a builder fewer rows than today is compared value for value on every fixture (per_wafer_edge included) before it counts, and any decision read from the points (groups, grid tolerances) is checked on the whole data or guarded
- Why: the first `dies=` row filter of load_sem_collection gave equal tables on the 20 x 238k set and on per_wafer, but on per_wafer_edge, care area 500, the 4 kept dies per wafer read group A as a 156 x 20 grid instead of 32 x 20, because the gap tolerances of contracts 1.3 come from the points given: 251 of 256 STR rows differed. A per-member guard (a member is kept whole when its groups or grid read otherwise) and a stack check were added; per_wafer_edge 500 then read every row, with equal tables.
- How to apply: for a change that hands a builder fewer rows (a `dies=` load, a filter, a sample), compare the tables value for value with the all-rows path on every fixture, per_wafer_edge at both care areas included; take anything read from the points (D-35 groups, gap tolerances, the die pitch, the grid) from the whole data (member facts, collection facts) or guard it, and warn when the guard reads every row.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261215-082536-648b91#2d9d040743

## L-159 — 2026-12-15 — [crew-builder-data] The first stack check compared each member's grid size with
- What: [crew-builder-data] The first stack check compared each member's grid size with the stack's and threw away the filter on real (LOT03 has 28 rows, the stack 30) => rule: a guard against "reads otherwise" is itself run on every fixture, and a guard that turns off the gain on a normal fixture is too strict
- Why: the first stack check of the `dies=` load compared each member's grid size with the stack's; on real (project_csvs) LOT03 has 28 rows and the stack 30, so the check threw the filter away on a normal fixture and the gain was gone. It was loosened that run and later replaced by the exact `_stack_matches_facts`; the every-fixture run then printed the kept counts (real "9795 of 81625 rows kept").
- How to apply: run a guard against "reads otherwise" over every fixture itself and print what it kept (rows kept, members kept whole, "every row read"); a guard that turns the gain off on a normal fixture (real, per_wafer) is too strict and is changed before hand-back.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261215-082536-648b91#6560e5a9c3

## L-181 — 2026-12-15 — [crew-builder-data] Last run's `dies=` tests used unanchored specs (`AlignmentSp
- What: [crew-builder-data] Last run's `dies=` tests used unanchored specs (`AlignmentSpec("series","row",0,...)`), so a kept stack with an unmeasurable pitch passed "STR equal"; the stored specs are anchored, and old-vs-new on the real path [cut here: 31 of 430 characters] => rule: a "same tables" test uses specs as the product stores them (anchored on the whole grid), and has a case whose kept dies lie on one die row away from index 0
- Why: the W3-data-few-dies tests built specs as `AlignmentSpec("series","row",0,...)`, unanchored, so a kept stack whose dies lie on one die row (pitch_y not measurable, die-relative y off by a die) passed "STR equal". The product stores anchored specs, and on them the aligned features of the STR table came out empty (real LE500, first 3 dies a wafer: 0 of 240 rows filled), with only the builder's "not on this csv's grid" warning. That fault shipped and was found one run later (W3-data-align-facts).
- How to apply: in a "same tables" test, store the spec as the product does (anchored on the whole grid, through `save_project_alignment`) and read it back through the builders; keep a case whose kept dies lie on one die row away from YINDEX 0 (tests/data/test_few_dies.py `test_dies_on_one_die_row`; `aligns_for` gives anchored specs).
- Rule: A same-tables test uses specs as the product stores them (anchored on the whole grid) and has a case whose kept dies lie on one die row away from index 0
- Source: handoff-rule of run 20261215-103116-bc5bf2#c8db86140d

## L-182 — 2026-12-15 — [crew-builder-data] `few_tem` took each wafer's first dies, which happened to sh
- What: [crew-builder-data] `few_tem` took each wafer's first dies, which happened to share one die row on the real fixture and to sit in another member on a split wafer, so tests read paths they did not mean => rule: a test's die selection is chosen for what it tests (spread over rows and columns, inside the member meant), and the selection is asserted (YINDEX count, dies per member)
- Why: tests/data/test_few_dies.py `few_tem` took each wafer's first dies; on the real fixture they shared one die row, and on a split wafer they sat in another member, so the tests ran paths they did not name, and the one-die-row fault of L-181 hid behind them. `few_tem(tem, per_wafer, spread=True)` now spreads the dies over rows and columns; `spread=False` keeps the old choice.
- How to apply: choose a test's dies for what the test is about (spread over rows and columns, inside the member meant, or on one row on purpose), and assert the choice in the test: the number of distinct YINDEX and XINDEX, and the dies per member.
- Rule: Choose a test die selection for what the test is about and assert it (distinct YINDEX and XINDEX, dies per member)
- Source: handoff-rule of run 20261215-103116-bc5bf2#24f88b3329

## L-183 — 2026-12-15 — [crew-builder-data] `tem_coverage` held 1.15 GB on the 20 set while every other
- What: [crew-builder-data] `tem_coverage` held 1.15 GB on the 20 set while every other step stayed under 0.2 GB; it read every row's keys to make die sets => rule: a function that needs only distinct keys reduces each member to them before the stack
- Why: on the 20 x 238k set `tem_coverage` held 1.15 GB while every other step stayed under 0.2 GB: its keys-only read still kept every row's keys and made die sets from them after the stack. Keeping one row per (die, care area) of each member after the wafer rules cut its peak under 0.2 GB, with the same result on 15 fixture cases and the 20 set.
- How to apply: when a function needs only distinct keys (die sets, coverage, lot and wafer lists), reduce each member to its distinct key rows before the stack, and quote the process peak on the 20 set before and after.
- Rule: A function that needs only distinct keys reduces each member to them before the stack
- Source: handoff-rule of run 20261215-103116-bc5bf2#93be5c3787

## L-193 — 2026-12-15 — [crew-builder-data] The default guard read every row on sample_data and on per_w
- What: [crew-builder-data] The default guard read every row on sample_data and per_wafer_edge 1000; built without its fall-back, the STR and DIE tables were equal there anyway, only the predict table's grid differed => rule: before calling a guard's fall-back necessary, build every table on the narrow path without it and count the cells that differ, per table
- Why: the `dies=` guard (`store._stack_matches_facts`) fell back to every row on sample_data (82,645 rows) and to 22,806 rows on per_wafer_edge 1000. Built on the few rows with the carried attrs and no fall-back (run 20261215-121626-6da6b8, probe_nofacts), the STR and DIE tables were equal there; only the predict table's grid differed (sample_data 14,400 rows against 14,688, a 30 x 20 grid against 32 x 25). The fall-back cost every row for two tables that did not change; the count per table showed that only the grid had to come from the whole data (the builders' `facts=`).
- How to apply: before a guard's fall-back counts as needed, build every table (STR, DIE all and aligned, predict) on the narrow path with the guard switched off, over every fixture, and count the differing cells per table against every row; name the table and the value that differ, and take only that value from the whole data.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261215-121626-6da6b8#1055dade33

## L-211 — 2026-12-15 — [crew-builder-data] `tem_coverage` read 20 tables of 237,780 rows to keep 360 ro
- What: [crew-builder-data] `tem_coverage` read 20 tables of 237,780 rows to keep 360 rows each. Of its 1.6 s, the unpickling was 0.4 s and the rest was per-row work on rows it threw away => rule: when a call keeps a small distinct subset of a cached table, store that subset beside the table cache once (keyed by the table key, with its own version) and read only it
- Why: on the 20 x 238k set the status job's `tem_coverage` took 1.61 to 1.69 s warm: unpickling the 20 tables was 0.40 s, the rest per-row work on rows the keys read then dropped (a member of 237,780 rows has 360 distinct lot, wafer, die and care area rows). Reading the member's keys file (`_MemberKeys`, `KEYS_VERSION`) it takes 0.06 to 0.11 s, traced peak 3 MB from 73 MB, with 0 differing cells on every fixture.
- How to apply: when a call keeps a small distinct subset of a cached table, write that subset as its own file beside the table cache (`tables/facts/<table key>.keys.pkl`, as `store._keep_member_keys` does), with its own version constant in `cache_fields.py`'s list, rebuilt when missing, older or of a changed csv; prove it equal to the whole-table result on every fixture, cold and warm.
- Rule: When a call keeps a small distinct subset of a cached table, store that subset beside the table cache with its own version and read only it
- Source: handoff-rule of run 20261215-140813-cedab0#4b298e647c

## L-243 — 2026-12-15 — [crew-builder-data] The before/after dump flagged the alignments as differing on
- What: [crew-builder-data] The before/after dump flagged the alignments as differing on every fixture because I had stored one override in a collection's spelling on purpose => rule: tally a deliberate case apart (with and without it) in the comparison, so the remaining equality is counted, not argued
- Why: W5-data-single-csv's before/after dump showed `alignments()` differing on every fixture because the run had stored one override (Gk2) in a collection's spelling to test the new read; with that key set aside, `alignments()` under 'ids' was equal on every fixture, and `collection_alignments` differed only through Gk2.
- How to apply: when a comparison holds a case planted on purpose, count the comparison with and without it and report what remains equal ("equal on every fixture once Gk2 is set aside"), instead of explaining the differences in prose.
- Rule: Tally a deliberate case apart in a comparison, with and without it, so the remaining equality is counted
- Source: handoff-rule of run 20261215-175909-7013bb#7ca2274dcc

## L-249 — 2026-12-15 — [crew-builder-data] meta_values under 'ids' counted every csv because I recorded
- What: [crew-builder-data] meta_values under 'ids' counted every csv because I recorded the dropped wafers after the "no row left" `continue`, so a member whose only wafer the rules dropped was never recorded; a test against the load's own `value_counts` caught it => rule: test a number computed beside a load (counts, drops) against that load's output, on a case where a member loses all its rows
- Why: W5-data-meta-filter's `Workspace.meta_values` counts metadata values from the members' meta files without reading a table; under wafer_by 'ids' it must leave out the rows of a wafer held twice, as the load does. The drops were recorded after the "no row left" `continue`, so a member whose only wafer the rule dropped was counted whole. The test comparing meta_values with `value_counts` of the load itself, under both wafer rules and both care areas of qa's by_dataset tree, failed and found it.
- How to apply: when a function computes beside a load what the load would give (counts, drops, coverage) from other files, test it against the load's own output under every wafer rule and care area, on a collection in which one member loses all its rows (tests/data/test_meta_filter.py `MetaValuesTest`).
- Rule: When a function gains a multi-source input, test it with a source that lacks part of the input against the per-source results put together
- Source: handoff-rule of run 20261215-183340-1191ad#be3673da99

## L-277 — 2026-12-16 — [crew-builder-data] Facts under RECIPE A differed from every row's facts in dies
- What: [crew-builder-data] Facts under RECIPE A differed from every row's facts in dies, pitch and shift, yet the STR tables and suggestions of both paths were equal at both care areas => rule: when a cached thing differs under a new condition, count the cells of each table it feeds before calling its reuse wrong, and say "not exact" only with the fixture where a table differs.
- Why: in W6-data-scope-rows (D-48) the facts built on the rows RECIPE A keeps differed from every row's facts in dies (30 of 96), pitch (at the 1e-5 level) and shift, at care areas 500 and 1000, with RECIPE A, RECIPE B and two TOOLs. The STR tables and suggestions of the D-44 path (every row's facts with a condition) were equal to the conditioned path, 0 of 7,200 cells each; no fixture yet has a condition that keeps other positions.
- How to apply: when a cached thing (facts, keys, a grid) differs under a new condition, build every table it feeds (STR, DIE all and aligned, predict, suggestions) on both paths over every fixture and count the differing cells per table; report "not exact" with the fixture and table that differ, or "equal on every fixture, not proven where it would differ" naming the missing case.
- Rule: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Source: handoff-rule of run 20261216-095459-0e31e7#5d830fea9e

## L-292 — 2026-12-16 — [crew-builder-data] My first display-only proof compared the pickled bytes of `c
- What: [crew-builder-data] My first display-only proof compared the pickled bytes of `collection_facts`, and they differed between a facts object just built and the same facts read back from their file (labels or not) => rule: compare cached objects value for value through their attributes (a deep compare), never by pickled bytes.
- Why: in W7-data-csv-label the display-name proof compared pickled bytes of `collection_facts`; a facts object just built and the same facts read back from their file pickle differently (with or without labels), so the byte compare said "differs" where every value was equal and could not prove display-only.
- How to apply: compare cached objects attribute by attribute with a deep compare (tests/data/test_csv_label.py `_snapshot` and `_same`: every attribute, frames by value), never by `pickle.dumps` bytes or file hashes; quote what was compared.
- Rule: Compare cached objects value for value through their attributes (a deep compare), never by pickled bytes
- Source: handoff-rule of run 20261216-192042-6170db#3283cc9e4a

## L-322 — 2026-12-17 — [crew-builder-data] I put the proof's table dump on `ModelTable.table`, which do
- What: [crew-builder-data] I put the proof's table dump on `ModelTable.table`, which does not exist, so all 187 die tables came back "refused" on both sides and the first comparison said equal over nothing => rule: before calling a same-tables comparison equal, count the entries built (not errors) per kind and quote that count.
- Why: in W8-refined-points the old-vs-new proof dumped die tables through an attribute that does not exist, so `build_die_table` came back as an error on both sides for all 187 tables and the first comparison read "equal" over nothing; only the corrected run (187 tables, 5,748 rows) proved anything.
- How to apply: in every same-tables comparison print, per kind and per side, the number of entries built (tables, rows, facts) and the number refused or failed; call it equal only when the built counts match the expected ones and are not zero, and quote them in the handoff.
- Rule: Before calling a same-tables comparison equal, count the entries built (not errors) per kind and side and quote that count
- Source: handoff-rule of run 20261217-015756-3840c3#c4466e80f8

## L-323 — 2026-12-17 — [crew-builder-data] Making the moves features through the group rule as it stood
- What: [crew-builder-data] Making the moves features through the group rule as it stood would have split them into a group of their own, or changed the host group's key and so lost its sto [cut here: 14 of 414 characters] => rule: a column the workspace adds to a csv's table rides on an existing group (its key, rows and grid from the group's own features), and the old-vs-new tables are proved equal on every fixture before anything else.
- Why: IMG_DX / IMG_DY (the refined moves, W8) are columns the workspace adds to every load of a csv (`store._with_moves`); passed through the group rule they would have formed a group of their own or changed the host group's key, and a changed key loses the stored alignments of that group (and every table built on them).
- How to apply: attach a column the workspace adds to an existing location group, taking its key, rows and grid from that group's own features; then prove old and new tables equal on every fixture (load, location_groups, `build_die_table`, collection facts) before building anything on the column.
- Rule: A column the workspace adds to a csv's table rides on an existing group (its key, rows and grid), and old and new tables are proved equal on every fixture first
- Source: handoff-rule of run 20261217-015756-3840c3#d7fdaa64f6

## L-338 — 2026-12-17 — [crew-builder-data] A rider rule by name also turns a csv's own column of that s
- What: [crew-builder-data] A rider rule by name also turns a csv's own column of that spelling into a rider, and only a planted csv showed its group key change => rule: when a name rule widens which columns ride, plant a csv with an own column of the new spelling in the old-against-new run and tally its difference apart.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-031455-4e1482#934f2f87b9
