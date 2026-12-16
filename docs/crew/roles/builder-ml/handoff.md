## as of
- run 20261217-001301-997aa3 (written by the hook at the hand-back)
- 2026-12-17

## did
- W8-ml-profiles (D-52, D-53 level 2): built `semlab/ml/profiles.py`, exported from `semlab.ml`, and tested it in `tests/ml/test_profiles.py` (16 tests, about 8 s) on qa's `placed` preset.
- The names I chose:
  - `roi_profiles(image, roi=None) -> Profiles`: y, x, roi, polarity_guess, skew.
  - `profile_peaks(profile, polarity, start) -> Peaks`: centres, lattice, pitch_px, regularity, spread_px, found, words, `nearest(px)`.
  - `csv_axis` / `csv_axes(positions) -> CsvAxis`: values, steps, pitch, labels, even. These use site_positions' ROW/COL when the frame has them.
  - `scale_from_pitch(pitch_px, csv_pitch, nm_per_px=None, unit=None) -> PitchScale`. Its words read "pitch 24.0 px; csv pitch 0.024 -> 1000 px per unit (csv in um at 1 nm/px)".
  - `propose_orientation(peaks_y, peaks_x, positions) -> Orientation`, with turn 90/0/None. `shared_turn(orientations)` gives a care area that cannot tell its turn the turn of another care area of the same csv.
  - `comb_fit(peaks, axis, row0, peak0, sign, scale=None) -> CombFit`: per-row peaks, ticks, distances, candidates one peak apart.
  - `pin(peaks_y, peaks_x, positions, row_peak_px, col_peak_px, csv_point, image_size, arith, rotation, flip, decide_flip=True, scale=None) -> Pin`: placement, rows/cols CombFit, placed_px, grid_px, flip_decided, flip_words, words.
  - `grid_points(row_peaks, col_peaks, row_labels, col_labels)`: level 2.
  - `fit_sites(SitesJob) -> SitesFit` [process]: SiteFit has offset, rows_on/cols_on, rms, ok, grid_px, words.
- Layering: semlab.ml does not import semlab.data (architecture.md). So the arithmetic is passed in as `arith`, which is the module `semlab.data.placement` or `arithmetic_of(it)` for the job. Every pixel reported comes from `arith.place`, and every placement is an `arith.Placement` that the store takes.
- Peak centre: the middle of each bump's extent at 0.15 of its height. The profile's maximum was 0.8 px off along x on qa's pads because of the dot on the rim.
- The csv is matched by order. Gap steps use floor(d/pitch + 1/3), so a row up to a third of a pitch out is still one step. The other sites take the comb move that puts the most rows on peaks with the smallest mean move, which keeps it within half a pitch.

## checks
- `.venv/Scripts/python.exe -B checks/builder-ml.py`: "Ran 212 tests in 226.123s / OK (skipped=3) / OK (builder-ml)". The loop linalg scan and the groupby scan are OK.
- Each done-when line is printed by tests/ml/test_profiles.py:
  - `[profiles scale]`: worst pitch scale against the truth is 0.140 % over 32 sites (limit 0.5 %). The unit and nm/px match the truth.
  - `[profiles pin]`: the worst pinned placement is 0.243 px from the truth at any position (limit 0.5). Rotation, flip, scale and offset equal the truth's. Placement.check() passes.
  - `[profiles sites]`: the worst own offset against site_shift_px is 0.066 px. 32 of 32 sites sit well.
  - `[profiles turn]`: LOT06_W01 LE500 is proposed turn 90. LE1000 (28 x 28) is undecided and `shared_turn` gives it 90. The flip is UNDECIDED by the fit (even csv spacing) and the words say so. Flip x given gives the truth. A gapped synthetic grid gets flip x decided by the fit.
  - `[profiles approximate]`: 80 pins with the csv's rows out by up to a third of a pitch give the same level-2 crossings as the exact csv.
  - No structure: noise and flat images give found False, no peaks, "nothing is proposed", pin raises MlError, and a site is "not fitted". 40 white-noise seeds find nothing.
  - `[profiles timing]`: profiles and peaks of 2048 x 2048 take 7.9 ms (budget 50 ms). The fit of 8 sites of 448 px takes 0.04 s (budget 2 s). One run through a spawned pool gives the same offsets.

## left
- Smoothed-noise profiles (1-D, harsh) gave 4 false finds in 600 (3 or 4 peaks on a comb). No false find came from white noise or from images.
- A real gap (2 pitches) whose csv rows are each about a third of a pitch out reads as one step. This is ambiguous by construction, and the regular grid is favoured.
- The turn of a care area whose rows and columns share one pitch comes only from another care area or from the user.
- A flip on an even grid waits for the D-51 score (W8-ml-score) or the user.
- Level 3 (the mean structure, refine) is W8-ml-refine.

## Discovered
- semlab/ml/profiles.py: the whole of D-52 and D-53 level 2 (names under did). Constants: EDGE_LEVEL 0.15, MIN_REPEAT 0.25, COMB_SPREAD 0.02, MIN_PEAKS 4, SCALE_AGREE 0.03, OFF_PEAK 0.25. Private helpers: `_extent_centres`, `_match` (by-order rows to peak lattice), `_comb_shift`, `_sign_by_fit`, `_axes_of` / `_orientation_of` (turn and flip through arith.Placement.matrix).
- tests/ml/test_profiles.py: `fixture()` (placed preset once a process, removed in tearDownModule), `Site` (csv rows, truth_px, image without the data bar, `pin_truth`), `each_carearea()`, `disturbed(xy, pitch, seed)`, `render(size, pts, radius)`.
- In the placed truth, `positions_px` rows are [csv data row, col, row]. The image size passed to place is the file's size, before crop_bottom.

## Requests
- to builder-ui: the profile screen's calls are in semlab.ml (W8-ml-profiles). Profiles: `roi_profiles(arr, roi)` on `ws.read_channel(site, ch, dataset_id=, crop_bottom=)`, then `profile_peaks(prof.y, pol, prof.y_start)` and the same for x, with the polarity preset from `prof.polarity_guess`. Scale and turn: `propose_orientation(py, px, ws.site_positions(...))` (`.words`, `.rotation`; `shared_turn` across care areas). Pick: `pin(py, px, positions_frame, row_click_px, col_click_px, clicked_position_index, image_size_of_file, semlab.data.placement, rotation, flip)`. Ticks and distances: `Pin.rows/.cols.tick_px`, `.peak_of_row`, `.distance_px`, `.candidates`, with `Pin.words`. Store: `ws.set_placement(did, ca, pin.placement)`. Other sites: `fit_sites(SitesJob(pin.placement, image_size, roi, pol, [SiteInput(site, arr, positions_frame)], arithmetic_of(semlab.data.placement)))` in the process pool, then `set_site_offset(did, site, f.offset)` => done when: the screen draws both profiles with their peaks, a pick stores `pin.placement`, the ticks and `Pin.words` show, and the other sites' `SitesFit.sites` are listed with `words`/`ok`.
- to qa: the placed preset tests every W8-ml-profiles line except two. It has no case where the flip is decided by the fit (a csv with a missing row and column AND the same gap in the image, flipped), and no image without structure. Both are synthetic in tests/ml today. With the seeded csv error, keep the truth's placement (matrix, offset) beside the true centres, so "placement equals truth" stays testable => done when: `placed` (or a sibling preset) has a gapped flipped csv and a blank image, and the truth keeps matrix and offset per care area.

## Lessons
- The profile maximum of qa's pads sat 0.8 px off their centre along x because of a dot on the rim, so the first pin missed the 0.5 px tolerance (1.07 px) => rule: locate a structure on a profile by the middle of its extent near its foot, and measure peak minus truth per row on the fixture before tuning anything else.
- The other-sites fit went one pitch off on a csv with rows a third of a pitch out, because nearest-peak matching plus a median let the comb slip => rule: match rows to peaks by order from one anchor, and choose the whole comb's move by most rows on peaks and then the smallest mean move, never row by row.
