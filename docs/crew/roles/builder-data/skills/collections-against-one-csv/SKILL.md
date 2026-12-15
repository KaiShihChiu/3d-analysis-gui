---
name: lessons-builder-data-collections-against-one-csv
description: Use when a function takes a collection or other multi-source frame, or a test compares a collection's result with the csv alone or across selections.
---

# collections-against-one-csv

A collection stacks member csv (SOURCE, SOURCEID) and keeps only the features every member has (D-25). Code that passes every single-csv test can still split groups or lose a member there, and a comparison "same as the csv alone" fails or passes for reasons that have nothing to do with the code under test.

## Do first

- Test a multi-source function with a member that lacks part of the input, against the per-member results put together.
- Compare collection vs csv alone with the same alignments on both sides; sort a difference into numbering vs which groups exist.
- A prediction used across selections comes from measured values and the die, never from ROW/COL.

## Rules

### Test a multi-source input with a source that lacks part of it against the per-source results put together

When a function starts taking a collection frame, add a test where one member lacks a feature (or a care area, or a wafer) and assert the result equals the per-member results put together.

Why: with `features="union"`, `location_groups` split a group when one member lacked a feature (new key, lost alignment), and the builders took points from `g.features[0]` only, so that member lost the whole group; every single-csv test passed.

Example: `features._source_buckets` now compares masks member by member when the frame has SOURCEID; tests/data/test_collections.py `test_collection_alignments_feed_the_builders` compares the stacked tables with the per-file tables put together, under both pandas.

Lessons: L-79

### A same-as-the-csv-alone comparison gives both sides the same alignments and sorts a difference before calling it a fault

Align the same groups on both sides (a project alignment of the collection's groups), and when the comparison fails, first count the differing rows by cause: different numbers on the same group, or a group that exists on one side only.

Why: the first sample_data comparison failed on 9 % of rows (3,050 of 33,050): LOT01_grid's groups B (EDGE_*) and C (OVL_*) exist on the csv alone but not on the collection, and had been aligned on one side only. The numbering itself was right.

Example: tests/data/test_output_rowcol.py `SampleDataTest` aligns group A only on both sides; the open question of a member's own groups went to main as a Request, not into the test.

Lessons: L-114

### A test across selections makes its prediction from measured values and the die, never from grid numbers

A fake prediction built from ROW/COL differs between a collection and a member by construction. Build it from what is the same on every selection: the measured value and the die.

Why: `fake_prediction` in test_inference is built from ROW/COL, so a comparison of outputs across selections would fail on the fixture, not on the code.

Example: test_output_rowcol.py `_prediction(pt)`: "a function of the measured values and the die, not of the frame's numbers".

Lessons: L-115

## Before hand-back

- The new test has a member lacking part of the input, and both pandas (`py -3.12` check, `.venv` tests/data) pass it.
- A failing collection-vs-csv comparison is reported with the rows split by cause.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- grid-numbers-and-anchors: why ROW/COL differ between a collection and a member.
