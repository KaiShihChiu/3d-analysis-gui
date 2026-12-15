# Lessons behind lessons-builder-data-collections-against-one-csv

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
