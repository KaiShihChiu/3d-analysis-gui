## as of
- run 20261222-083158-504a6c (written by the hook at the hand-back)
- 2026-12-22 (the hook writes the run id)
## did
- **W15-data-keys-tied**: done, both parts. New `tests/data/test_say.py::SayTiedToMlTest` (one test).
  - Part 1 (.1): done. `rois.SAY_KEYS == fswlines.SAY_KEYS` as tuples, in order.
  - Part 2 (.2): done. Tied: `rois.SHIFT_MAX` = `fswlines.MAX_SHIFT` (40); `rois.START_ROW_MAX` (10000) = ml's literal in `fswlines._check_say` (accepted at the limit, MlError one above, y and x).
  - Not tied, the store's own (comments added in `semlab/data/rois.py`): `LEAVE_OUT_MAX` (200) and the count's upper bound (`START_ROW_MAX * 1000`); ml limits neither.
## checks
- `.venv/Scripts/python.exe -B checks/builder-data.py`: exit 0, `Ran 585 tests in 531.991s`, `OK`, `OK (builder-data)`; cache-field checks OK; groupby scan 0 findings.
- A scratch probe patched one side at a time and ran the new test: it passes as is and fails for ml keys grown, ml keys reordered, data keys grown, ml shift 41, data start row 10001 and 9999.
## left
- none
## Discovered
- Say keys and limits: data's copy is in `semlab/data/rois.py`, ml's in `semlab/ml/fswlines.py` (`MAX_SHIFT`, `SAY_KEYS`, `_check_say`), a third shift limit in `semlab/ui/placing_jobs.py` (`MAX_SHIFT`); data against ml is tied in `tests/data/test_say.py`.
## Requests
- to builder-ui: `semlab/ui/placing_jobs.py` holds its own `MAX_SHIFT = 40` and no test under tests/ names it => done when: a ui test asserts it equals `semlab.data.rois.SHIFT_MAX`, or the UI reads the store's
- to builder-ml: `fswlines._check_say` writes the start-row limit as a literal 10000 and above it says "is 0 or more" => done when: the limit is a named constant and the message gives the range
## Lessons
- none
