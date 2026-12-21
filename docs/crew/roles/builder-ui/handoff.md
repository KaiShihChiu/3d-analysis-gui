## as of
- run 20261222-045736-cf46bb (written by the hook at the hand-back)
- run 20261222-043556-bc4758 (written by the hook at the hand-back)
2026-12-22
## did
W15-ui-say-keys (1 part, done): `semlab/ui/recipe_jobs.py` no longer keeps its own four-key list. `SAY_KEYS` is read from `semlab.data.rois.SAY_KEYS` when asked (module `__getattr__`, since the layering test forbids a module-level semlab.data import) and `say_kw` imports it inside the function: ten keys, the start, start row and count pass to `CsvJob` too. Tests now state the new truth: test_profile_draw's say_kw case gives start_x / start_row_x / count_y and expects them through, and `len(SAY_KEYS) == 10`; test_comb_lines (was `assertNotIn("start_x", kept)`) expects the stored say to hold start_x, start_row_x, count_x equal to the page's, and `say_merged(kept, empty_say())` gives the hand-set comb back. Stale comments in placing_jobs.py corrected. Nothing else in semlab/ui assumed four keys: `pj.stored_keys()` / `say_stored` / `say_merged` already read the data package's keys, and the Place page loads a csv's say by `clean_say(rec.say())` (placing_lines.py:788) and `say_merged` (:679), so a hand-set comb comes back from a stored ROI.
## checks
- `tests.ui.test_comb_lines tests.ui.test_profile_draw tests.ui.test_layering`: 28 tests OK (1 skip, captures) before the last test addition; the full `checks/builder-ui.py` then passed after all edits: OK (builder-ui), `[background]` 18144 polls, 0 violations; desktop, shadow, groupby scans 0 findings.
- Proved: the keys, the stored say holds the hand-set comb after act_set_start, merge returns it. Not proved: closing and reopening the workspace in the live app, real images and real csv (the owner's to run).
## left
- Proposed lines for docs/spec/ui.md: nothing is drawn over the image unless "Lines" is on (profiles always clickable); grid-placed lines and gaps are dashed blue, measured ones solid; the arrows, start and count re-lay the comb at once, a change of direction searches again; the start holds on every site and is kept with the ROIs; the counts sentence says "N by the grid".
## Discovered
- semlab/ui/recipe_jobs.py: module `__getattr__` for `SAY_KEYS`, `say_kw`.
- placing_jobs.py: the unused `SAY_KEYS` (4 keys) and `HAND_KEYS` are deleted (grep showed no user); the comment above `MAX_SHIFT` explains the start and count without a list.
## Requests
- none
## Lessons
- A key list copied into the UI went stale when the data package grew it => rule: the UI reads the data package's key list lazily (function or module `__getattr__`) and a test compares the two.
