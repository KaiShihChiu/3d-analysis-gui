## as of
- run 20261219-011212-7fae18 (written by the hook at the hand-back)
- 2026-12-19 (run id written by the hook at the hand-back)
## did
- **W12-ml-per-site-growth**, part 1 done (E-626: the held per-site data is found and freed; the peak at 90 sites is 23 MB above the peak at 30, bound 50 MB).
- **What was held (two things, both named by tracemalloc, owner's scale, 2000 x 2000, 16-bit, 30 gaps x 76 lines, images as functions):**
  1. `fswrefine.refine_lines` kept every site's strips (`w.prof`, 2280 lines x 105 columns of float64 = 1.9 MB a site) for its rounds: alive after a round 71.5 MB at 30 sites, 190.0 MB at 90 (1.97 MB a site). Now `_site_strips(s, w, cut)` makes a site's strips from its image (through `image_of`) in each pass and drops them: two passes a round over the sites, all kinds in one pass; the kind's mean is summed in the order `np.vstack(parts).mean(axis=0)` adds. Alive after a round: 20.5 MB at 30, 36.7 MB at 90 (0.27 MB a site, the fit's arrays).
  2. `posfeat.jump_table` built a one-hot matrix positions x sites (`onehot.T @ values`): 8 bytes x 205k positions x 90 sites = 148 MB, growing with the square of the sites; it was the traced peak at 90 sites (327 MB at `jump_table`). Now a `np.bincount` a feature.
- **Table before / after (one run each, nothing else of the crew running; the machine's other load: RustDesk, Logi agent idle; the sites sit in the probe process as uint16 arrays, read as float32 per use, 357 / 849 MB before the job):**

  | | before 30 sites | before 90 | after 30 | after 90 |
  |---|---|---|---|---|
  | traced peak (tracemalloc) | 203.3 MB | 327.4 MB | 203.3 MB | 226.8 MB |
  | traced kept result | 33.7 MB | 76.4 MB | 33.7 MB | 76.4 MB (0.71 MB a site) |
  | held during refinement rounds | 71.5 MB | 190.0 MB | 20.5 MB | 36.7 MB |
  | working set added by the job (sampled max over before) | 211-213 MB | 338 MB | 213 MB | 235 MB |

  Traced peak per site 30 to 90: 2.06 MB a site before, 0.39 MB a site after (the kept result's own growth). Working-set growth 30 to 90: +127 MB before, +22 MB after (limit 50). The traced peak at 30 and at 90 is `gate.rect_means` (a constant per-site transient of about 150 MB: the shuffles' boxes), not growing with the sites. Job time 74 to 83 s at 90 sites before, 83 to 93 s after (two more passes over each site's image per round; strips cost 16 ms a site per pass at this scale); 27 to 30 s at 30 sites both.
- **Equal results:** `apply_to_csv` on 8 sites at the owner's scale, old tree (git archive of HEAD) against new, centre_by mean, and own with smooth_px 1.0 (so the unsmoothed and smoothed strips and `_own_gaps` run): 92 arrays (features table, refined px, found, match, points, mean lines, gates, sentences): max difference 0 on all but one: the jump table's `share` differs by at most 6.5e-15 (the sums per site are now a sequential bincount, the old were a BLAS product whose order is not reproducible; it differs by 1e-8 between thread settings on my 10 x 2280 test). `jumps`, `expected`, `n` equal.
- **Tests (tests/ml/test_owner_scale.py `GrowthPerSiteTest`):** `test_the_peak_and_the_result_grow_by_less_than_a_bound_a_site` (6 x 6 lines, 10 against 80 sites, tracemalloc: kept 40 kB a site (bound 60), peak 31 kB (bound 45), alive in the rounds 26 kB (bound 45; 79 kB with the old strips: fails on the old tree); prints `[owner scale growth]`); `test_the_jump_table_equals_a_loop_over_sites_and_holds_no_matrix_of_positions_by_sites` (120 sites x 400 rows against a per-site loop to 12 places, traced peak 3.6 MB against the one-hot's 46 MB; old tree 49.7 MB: fails; prints `[owner scale jump]`). Both fail on the old code.
## checks
- Whole check once, final code: `.venv/Scripts/python.exe checks/builder-ml.py`: `Ran 348 tests in 477.322s`, `OK (builder-ml)`, loop linalg scan OK, groupby scan OK, 0 background violations.
- Before it: test_owner_scale, test_posfeat, test_fswlines, test_refine together: 76 tests OK (1 skipped), 199 s.
- Large fixtures: none written to disk (sites drawn in memory); the scratch copy of the old tree and the npz files are deleted.
## left
- The grid kind in `refine.refine_positions` still holds every site's padded copy (the mean and the matchers need all pads over the rounds): not built, not in the csv job's path (`kind="lines"`); its working set is not flat in the sites.
- The tracemalloc measurement is on 2000 x 2000 images held as uint16 in the process and read as float32; the files' reader (`Workspace.image_file`) was not run here (qa's probe at 90 sites writes 4.7 GB; not run). The working-set numbers above are therefore not directly qa's (322 / 348 / 487 MB); the delta over the job's start is the comparable one.
- The remaining 0.71 MB a site of the kept result (0.25 MB of it the table) is the `fit` / `refined` / proof records (grid_px, csv_px, level2_px, refined_px, move_px, move_units, centre_px, roi_mean arrays, 0.05 MB each at 150 lines, about 0.3 MB at 2280): what the UI reads. Not trimmed.
## Discovered
- `semlab/ml/fswrefine.py`: `_site_strips` (new), `refine_lines` rounds loop (two passes a round; `cut` = (reach, half, mask_px, smooth) passed to `_finish` for `_own_gaps`); `semlab/ml/posfeat.py` `jump_table` (bincount per feature).
- `tests/ml/test_owner_scale.py` `GrowthPerSiteTest`, constants `PER_SITE_KEPT_MAX`, `PER_SITE_PEAK_MAX`, `PER_SITE_ROUNDS_MAX`.
- Method that found it: tracemalloc with `progress` callbacks printing the traced size between stages, plus a polling thread recording the main thread's stack at the traced maximum (`sys._current_frames`); the peak moved from the gate (30 sites) to `jump_table` (90 sites), so the first fix alone left the peak unchanged.
- A BLAS product against a one-hot matrix is not bit-reproducible (thread settings change it by 1e-8 on sums of 2e6): compare such tables to 1e-12 relative.
## Requests
- none
## Lessons
- The first fix (strips freed) left the traced peak at 327 MB because the peak was in another stage (`jump_table`'s one-hot matrix, quadratic in the sites), and the per-stage "held now" numbers had hidden it => rule: for a growth hunt, record the traced current at each stage and the stack at the traced maximum (polling thread), and look at the peak's place at both sizes before and after each fix.
- A one-hot matrix times a value matrix (`onehot.T @ v`) is positions x groups of floats: it grows with the square of the sites and its sums are not bit-reproducible => rule: group sums by `np.bincount(weights=...)` per column, never a one-hot product, when positions and groups both grow with the sites.
