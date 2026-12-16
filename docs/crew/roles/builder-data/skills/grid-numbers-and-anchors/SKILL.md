---
name: lessons-builder-data-grid-numbers-and-anchors
description: Use when code stores, compares, groups or writes a row or column number, an AlignmentSpec or its anchor, ROW and COL of an output, or the die pitch, origin or local frame a few-row frame carries.
---

# grid-numbers-and-anchors

ROW and COL are ordinals inside one frame's extent: on sample_data the same structure is Row 7 on LOT01's own csv (a collection of `sem/LOT01_W01.csv` and `LOT01_W02.csv`, the former LOT01_grid) and Row 8 on all csv together. A number stored on one frame and read on another points at the wrong cells without an error, and a spec whose anchor is kept out of equality merges wafers that differ only in place.

## Do first

- Anything stored that names a position is anchored in die-relative coordinates; `resolve_spec(spec, grid)` before reading cells.
- A file's output describes that file: inference ROW/COL are the member csv's own grid (`inference._own_cells`).
- Group or key specs by `spec.to_json()`, never by the spec object.
- Bench a search change against the old path (grid origin NaN).
- A number moved into a frame (pitch, shift, grid): Grep for everything derived from it (`die_origin`, `_axis_origin`), and test it on one die row.

## Rules

### Store a position in die-relative coordinates and resolve it on the grid at hand; what a file holds describes that file

A stored alignment carries a `SeriesAnchor` (line, start, step, tolerances in WAFERXREL - pitch * XINDEX terms); every reader resolves it with `resolve_spec(spec, grid)` on its own grid and refuses with the reason when no line is near, never shifts. What is written into a file names positions on that file's own grid: the inference output of a member csv holds the same ROW/COL as the output of that csv alone. The predict table keeps the selection's numbers, because the die map draws on them and `inference_output` joins `predicted` by them.

Why: a project alignment found on the collection (Row 8) read as Row 8 on LOT01_grid alone, where the structure is Row 7 (E-140), and the collection's output wrote Row 8 / Col 3 into LOT01_grid's file where the csv alone says (7, 2) (E-155). Main asked for this rule to be stressed.

Example: `build_model_table`, `build_die_table`, `build_predict_table`, `alignment_pairs` and `inference._row_predictions` resolve first (`dataset._on_grid`); a spec made before anchors reads "Row 7, forward, offset +2 (made before anchors: check)". tests/data/test_anchor.py `ExtentsTest` and test_output_rowcol.py `TwoExtentsTest` hold both halves.

### When a number moves into a frame, trace every value derived from it downstream, and test a value carried in attrs on the real builder path

A decision that gives a frame another number (the collection's pitch and shift, XLOCAL/YLOCAL, a grid) changes everything computed from it, not only the columns it names. Grep semlab/data for each function that derives from it (`add_local_coords`, `die_origin`, `_axis_origin`, `position_grid`) and probe each on the case the decision is for (one distinct XINDEX or YINDEX) before building. A value carried in `df.attrs` (`features.LOCAL_FRAME`, read by `known_local_frame`) gets a test on the real builder path that fails without it; a reader that must use its own numbers pops it; where an explicit argument exists, prefer it (the builders' `facts=` read nothing from attrs).

Why: main's answer to E-260 said to take XLOCAL/YLOCAL from the facts, but `die_origin` took the pitch across rows as 0 on one distinct YINDEX, so anchors still missed by a die until the pitch reached `_axis_origin(..., pitch=)` too (real LE500, first 3 dies a wafer: 240 of 240 STR rows with a value, 0 of 240 shipped). pandas keeps attrs through copy, loc, astype and concat but drops them on merge (2.0.3 and 3.0.1): with the attrs cleared and the frame merged, 276 of 720 STR cells were wrong without facts.

Example: `inference._own_cells` pops `LOCAL_FRAME`, so a member's output cells stay its own csv's (E-155); tests/data/test_few_dies.py `test_dies_on_one_die_row` and test_facts_grid.py `test_dies_on_one_die_row_without_attrs` (clears the attrs, then merges) hold both halves.

Lessons: L-190, L-191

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
- A number moved into a frame: the handoff names each derived value changed or checked unchanged, and a carried attrs value has a test that fails without it.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- The role's playbook, Gotchas: which numbers are where.
