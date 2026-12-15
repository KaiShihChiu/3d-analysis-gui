---
name: lessons-builder-data-grid-numbers-and-anchors
description: Use when code stores, compares, groups or writes a row or column number, an AlignmentSpec or its anchor, or the ROW and COL of the predict table or the inference output.
---

# grid-numbers-and-anchors

ROW and COL are ordinals inside one frame's extent: the same structure is Row 7 on LOT01_grid alone and Row 8 on the All SEM csv collection. A number stored on one frame and read on another points at the wrong cells without an error, and a spec whose anchor is kept out of equality merges wafers that differ only in place.

## Do first

- Anything stored that names a position is anchored in die-relative coordinates; `resolve_spec(spec, grid)` before reading cells.
- A file's output describes that file: inference ROW/COL are the member csv's own grid (`inference._own_cells`).
- Group or key specs by `spec.to_json()`, never by the spec object.
- Bench a search change against the old path (grid origin NaN).

## Rules

### Store a position in die-relative coordinates and resolve it on the grid at hand; what a file holds describes that file

A stored alignment carries a `SeriesAnchor` (line, start, step, tolerances in WAFERXREL - pitch * XINDEX terms); every reader resolves it with `resolve_spec(spec, grid)` on its own grid and refuses with the reason when no line is near, never shifts. What is written into a file names positions on that file's own grid: the inference output of a member csv holds the same ROW/COL as the output of that csv alone. The predict table keeps the selection's numbers, because the die map draws on them and `inference_output` joins `predicted` by them.

Why: a project alignment found on the collection (Row 8) read as Row 8 on LOT01_grid alone, where the structure is Row 7 (E-140), and the collection's output wrote Row 8 / Col 3 into LOT01_grid's file where the csv alone says (7, 2) (E-155). Main asked for this rule to be stressed.

Example: `build_model_table`, `build_die_table`, `build_predict_table`, `alignment_pairs` and `inference._row_predictions` resolve first (`dataset._on_grid`); a spec made before anchors reads "Row 7, forward, offset +2 (made before anchors: check)". tests/data/test_anchor.py `ExtentsTest` and test_output_rowcol.py `TwoExtentsTest` hold both halves.

### Group by to_json() when a dataclass field is kept out of equality, never by the object

When a dataclass keeps a field out of `__eq__`/`__hash__` (`field(compare=False)`), two objects that differ only there are one dict key. Group, key and deduplicate by the full serialisation.

Why: `AlignmentSpec.anchor` is `compare=False`, so two specs equal in numbers but anchored at different places compare alike; used as a dict key they would have merged two wafers.

Example: `dataset._by_spec` returns a list of (spec, wafers) grouped by `spec.to_json()`; `StoredBeforeAnchorsTest` asserts two specs alike in numbers but not in place stay apart.

Lessons: L-109

### Compute per-candidate search work once per series and bench it against the old path

In `search_alignment` the candidates outnumber the series by far. Work that depends only on the series (its coordinates, its anchor inputs) is computed once per series and reused per candidate; bench the search against the same code with the grid origin NaN, which skips the anchors.

Why: building an anchor (np.median, dataclasses.replace) for each of 900 candidates cost +14 ms (40 %) per search; caching each series' coordinates brought it to +1-3 ms.

Example: `spec_at` in `search_alignment` caches per-series coordinates in `coords_of`; the handoff's table: grid_row 900 candidates 0.034 s anchored vs 0.033 s old path, budget 0.5 s.

Lessons: L-108

## Before hand-back

- A spec stored from one frame, through its JSON, resolves on a frame of another extent to that frame's own numbers (a test like `ExtentsTest`); a missing line is refused with the reason.
- A member's output file equals the csv-alone output in ROW, COL, ORD and STRUCTURE.
- The search bench quotes anchored vs old path.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- The role's playbook, Gotchas: which numbers are where.
