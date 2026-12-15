# Lessons behind lessons-builder-data-grid-numbers-and-anchors

## L-108 — 2026-12-15 — [crew-builder-data] The first anchored search built an anchor (np.median, datacl
- What: [crew-builder-data] The first anchored search built an anchor (np.median, dataclasses.replace) for each of 900 candidates and cost +14 ms (40 %); caching each series' coordinates once brought it to +1-3 ms => rule: per-candidate work in the search is computed per series and reused, and benched against the old path (origin NaN) before hand-back
- Why: building an anchor (np.median, dataclasses.replace) for each of 900 candidates cost +14 ms (40 %) per search; caching each series' coordinates once (`coords_of` in search_alignment) brought it to +1-3 ms (run 20261215-021324-531f81)
- How to apply: compute what depends only on the series once per series and reuse it per candidate; bench the search against the old path (grid origin NaN) before hand-back
- Rule: Compute per-candidate search work once per series and bench it against the old path
- Source: handoff-rule of run 20261215-021324-531f81#3a8d8cfd0b

## L-109 — 2026-12-15 — [crew-builder-data] A frozen spec used as a dict key would have merged two wafer
- What: [crew-builder-data] A frozen spec used as a dict key would have merged two wafers whose specs have equal numbers but different anchors => rule: when a dataclass field is kept out of equality, group by its full serialisation (`to_json()`), never by the object
- Why: `AlignmentSpec.anchor` is `field(compare=False)`, so two specs equal in numbers but anchored at different places compare and hash alike; used as a dict key they would have merged two wafers (run 20261215-021324-531f81)
- How to apply: when a dataclass field is kept out of equality, group by the full serialisation (`spec.to_json()`, as `dataset._by_spec` does), never by the object
- Rule: Group by to_json() when a dataclass field is kept out of equality, never by the object
- Source: handoff-rule of run 20261215-021324-531f81#60a7ad2302

## L-190 — 2026-12-15 — [crew-builder-data] Main's decision said "take XLOCAL/YLOCAL from the facts". A
- What: [crew-builder-data] Main's decision said "take XLOCAL/YLOCAL from the facts". A probe showed position_grid's origin (`die_origin`) still took the pitch as 0 on one distinct index, so anchors missed on one die row => rule: when a decision moves a number into a frame, trace every value derived from it downstream (here the grid's origin), not only the columns the decision names
- Why: main's answer to E-260 (W3-data-collection-plan, run 20261215-113353-426529) said to give a one-die-row `dies=` load the collection's XLOCAL/YLOCAL. A probe before building showed that was not enough: `die_origin` / `_axis_origin` in semlab/data/features.py take the pitch across rows as 0 when the frame holds one distinct YINDEX, whatever made the local numbers, so anchors still missed by a die. The fix carried the pitch to the origin too (`_axis_origin(..., pitch=)`); real LE500 with the first 3 dies a wafer then had a feature value on 240 of 240 STR rows (the shipped fault: 0 of 240).
- How to apply: when a decision moves a number into a frame (a pitch, a shift, a grid, a tolerance), Grep semlab/data for every function that derives something from it (here `add_local_coords`, `die_origin`, `_axis_origin`, `position_grid`), probe each on the case the decision is for (one distinct index, one die row) before building, and name in the handoff each derived value you changed and each you checked unchanged.
- Rule: When a number moves into a frame (a decision, df.attrs), trace every value derived from it downstream, and keep a test on the real builder path that fails without it
- Source: handoff-rule of run 20261215-113353-426529#b6d217be94

## L-191 — 2026-12-15 — [crew-builder-data] I carried the local frame in `df.attrs`. pandas keeps attrs
- What: [crew-builder-data] I carried the local frame in `df.attrs`. pandas keeps attrs through copy, loc, astype and concat but drops them on merge, in both 2.0.3 and 3.0.1 (probed before building) => rule: a value carried in attrs gets a test that fails without it on the real builder path (the one-row STR test), and a reader that must not use it pops it (`inference._own_cells`)
- Why: the few-row `dies=` frame carries the collection's pitch and shift in `df.attrs[LOCAL_FRAME]` (`features.LOCAL_FRAME` = "semlab_local_frame"; contracts 1.3). A probe under pandas 2.0.3 and 3.0.1 showed attrs survive copy, loc, astype and concat but not merge, so a value carried there disappears without an error on the first merge, and a reader that should use its own numbers (a member's output cells, E-155) silently takes the collection's. With the facts cleared and the frame merged, 276 of 720 STR cells were wrong (run 20261215-121626-6da6b8, probe_nofacts).
- How to apply: for a value carried in `df.attrs`, keep a test on the real builder path that fails without it (tests/data/test_few_dies.py `test_dies_on_one_die_row`, and `test_dies_on_one_die_row_without_attrs`, which clears and merges); pop it in every reader that must use its own numbers (`inference._own_cells` pops `LOCAL_FRAME`); prefer an explicit argument where one exists (the builders' `facts=`, which read nothing from attrs).
- Rule: When a number moves into a frame (a decision, df.attrs), trace every value derived from it downstream, and keep a test on the real builder path that fails without it
- Source: handoff-rule of run 20261215-113353-426529#f91f44bf0f
