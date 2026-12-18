## as of
- run 20261218-215615-1496b1 (written by the hook at the hand-back)
- 2026-12-18 (run id written by the hook at the hand-back)
## did
- **W12-ml-midline-seed61**, all three parts done.
- **1. Seed 61 (done: a bound, not a defect).** The failing assert is the LOST count, not x. On LOT10_W02 site 1 the 4 lost lines (lines 50, 447, 507, 592) were lost by their y match: 0.48, 0.42, 0.48, 0.31 against `MIN_MATCH` 0.5 (the null's 99th percentile); their level-2 x is within 1.5 px of `mid_x`, so no neighbour bar, no wiped line, no midline estimate is involved. The 596 lines found there have max |x error| 0.35 px (bounds 0.5 at 99 %, 1.0 absolute). Sweep of 22 seeds (7 9 59 61 88 4242 1 2 3 4 5 6 8 10 11 12 13 14 15 16 17 18, same code), lost lines per site, 132 sites: 0 on 63, 1 on 47, 2 on 16, 3 on 5, 4 on 1 (mean 0.74, Poisson-like); per seed over the six sites 1 to 10, mean 4.5. The old bound of 2 a site failed on 5 of the 22 seeds (3, 11, 13, 14, 61), so it was tighter than the method gives at this noise. Per seed (lost per site): 7 [2,0,1,1,0,1]; 9 [2,1,1,0,0,0]; 59 [0,0,0,1,0,0]; 61 [0,2,4,3,1,0]; 88 [0,1,1,0,0,0]; 4242 [1,0,0,1,1,1]; 1 [1,0,2,0,1,2]; 2 [1,0,1,1,0,0]; 3 [0,0,1,0,2,3]; 4 [2,0,1,0,0,0]; 5 [0,1,0,2,0,1]; 6 [1,0,2,0,2,0]; 8 [1,0,1,0,1,0]; 10 [0,0,2,1,0,0]; 11 [0,0,1,3,0,0]; 12 [1,0,1,0,0,0]; 13 [0,0,0,1,3,0]; 14 [0,0,3,1,0,2]; 15 [1,0,1,1,1,1]; 16 [1,1,1,1,2,0]; 17 [0,2,1,0,1,0]; 18 [2,1,1,2,1,1]). New bounds in `tests/ml/test_fswlines.py`: `LOST_MAX` 5 a site (measured max 4), `LOST_ALL_MAX` 12 over the six sites (measured max 10), with the measurement in the comment; `LOST_COLUMNS_MAX` 4 keeps ColumnsTest's old `LOST_MAX + 2`. Pinned: `RefineLinesTest.test_seed_61_loses_lines_by_the_match_not_by_x` (own fixture at seed 61: exactly 4 lost, each match under MIN_MATCH, x not the cause, x of the found within the bounds). `SEMLAB_FSW_SEED=61 ... test_x_by_the_midline` now OK. I did not lower `MIN_MATCH` (that trades lost lines for ground let through, L-376).
- **2. E-618 (done).** `fswrefine.refine_lines` strips loop does `del img, prof` after the site's strips; `posfeat.position_features` sets `img = a = None` after the boxes. Test: `FreedImagesTest` now records, at each read, how many earlier images are still alive: before the change max 1 (fails), after max 0 over 60 reads, asserted `== 0`.
- **3. E-619 (done).** `profiles._fit_one` reads `image_of(s.image)`; `refine.refine_positions` kind grid reads `_padded(image_of(s.image), margin)` (imports `lazyimg` in both). Test `tests/ml/test_refine.py` `LazyImagesTest`: Place fit and grid refine on functions (3 reads each) give refined points equal to the array path (max difference 0 px, same `found`).
## checks
- Whole check once, final code: `.venv/Scripts/python.exe checks/builder-ml.py`: `Ran 346 tests in 484.914s`, `OK (builder-ml)`, loop linalg scan OK, groupby scan OK, 0 background violations (8 m 7 s wall; limit 780 s).
- `SEMLAB_FSW_SEED=61 python -m unittest tests.ml.test_fswlines.RefineLinesTest.test_x_by_the_midline`: OK; default seed 7: OK.
## left
- The grid kind still holds every site's padded copy in `refine_positions` (the mean and the matchers need all pads over the rounds): it reads through functions now, but its working set is not flat in the sites. Not built.
- Seeds beyond those swept not run; bound 5 / 12 is set from them.
## Discovered
- `semlab/ml/profiles.py` `_fit_one`, `semlab/ml/refine.py` `refine_positions` (grid), `semlab/ml/fswrefine.py` strips loop and `semlab/ml/posfeat.py` `position_features` now go through `lazyimg.image_of` and free the image per site.
- `tests/ml/test_fswlines.py` `LOST_MAX`, `LOST_ALL_MAX`, `LOST_COLUMNS_MAX`, `RefineLinesTest.test_seed_61_...`; `tests/ml/test_refine.py` `LazyImagesTest`; `tests/ml/test_owner_scale.py` `FreedImagesTest` (`alive_at_read`).
- fswrefine "lost" lines are lost by y match (`MIN_MATCH`), about 0.74 a site of 600 lines; x (`mid`) is not involved.
## Requests
- none
## Lessons
- A test bound of 2 lost lines a site, set on seed 7 only, failed on 5 of 22 seeds (the count is Poisson, mean 0.74) and the failure first read as an x defect => rule: before calling a seed failure a defect, print which line, which assert and which quantity (here the y match, not x), sweep 20+ seeds for the count per site, and set a count bound from the measured max with the sweep in the comment.
