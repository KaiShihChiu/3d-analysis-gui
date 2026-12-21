# Lessons behind lessons-builder-ml-placing-csv-on-an-image

## L-313 — 2026-12-17 — [crew-builder-ml] The profile maximum of qa's pads sat 0.8 px off their centre a
- What: [crew-builder-ml] The profile maximum of qa's pads sat 0.8 px off their centre along x because of a dot on the rim, so the first pin missed the 0.5 px tolerance (1.07 px) => rule: locate a structure on a profile by the middle of its extent near its foot, and measure peak minus truth per row on the fixture before tuning anything else.
- Why: qa's `placed` pads carry a dot on the rim, which moves the profile's maximum (0.8 px along x) but not the bump's feet; the first pin read 1.07 px off against the 0.5 px tolerance. With the extent middle `[profiles pin]` reads 0.243 px worst (run 20261217-001301-997aa3).
- How to apply: locate a bump as `semlab/ml/profiles.py` `_extent_centres` does: the middle of the two crossings at `EDGE_LEVEL` (0.15) of the way from each side's valley to the top (refine's `_extent_middle` the same for the mean structure); before tuning anything, print peak minus truth per row on the fixture (`tests/ml/test_profiles.py` `Site.truth_px`).
- Rule: Locate a structure on a profile by the middle of its extent near its foot, and measure peak minus truth per row before tuning
- Source: handoff-rule of run 20261217-001301-997aa3#492145c2d2

## L-314 — 2026-12-17 — [crew-builder-ml] The other-sites fit went one pitch off on a csv with rows a th
- What: [crew-builder-ml] The other-sites fit went one pitch off on a csv with rows a third of a pitch out, because nearest-peak matching plus a median let the comb slip => rule: match rows to peaks by order from one anchor, and choose the whole comb's move by most rows on peaks and then the smallest mean move, never row by row.
- Why: a row a third of a pitch out matched to its nearest peak can take the neighbour, and a median over such rows moved the whole comb one pitch on the other sites; matched by order from one anchor, `[profiles approximate]` gives the same level-2 crossings for 80 pins as the exact csv (run 20261217-001301-997aa3).
- How to apply: match rows to the peak lattice by order from the anchor row and peak (`semlab/ml/profiles.py` `_match`), and move the whole comb by the shift that puts most rows on peaks, ties to the smallest mean move (`_comb_shift`, used by `fit_sites`); never a per-row nearest peak.
- Rule: Match csv rows to the image's peak lines by order from one anchor with one scale for both axes, and move the whole comb, never row by row or by the csv's own spacing
- Source: handoff-rule of run 20261217-001301-997aa3#011a2daab9

## L-318 — 2026-12-17 — [crew-builder-ml] On qa's approximate csv, `csv_axis` read 8 rows as 11 steps an
- What: [crew-builder-ml] On qa's approximate csv, `csv_axis` read 8 rows as 11 steps and missed a real gap, because a spacing of 1.8 pitches is either a gap or two rows each 0.4 out => rule: when the csv's error can reach half a pitch, read the csv's gaps on the image's peak lines by order with one scale for both axes, never from the csv's own spacing.
- Why: on qa's `placed_approx` the csv alone read LOT07_W01 LE500's 8 rows as 11 steps and missed LOT08 LE500's gap: a spacing of 1.8 pitches is a gap or two rows 0.4 out each, and only the image's lines tell which (run 20261217-012709-c4f2b8).
- How to apply: read steps on the image as `pin` and `fit_sites` do: `semlab/ml/profiles.py` `_fit_scale` finds one scale for both axes against the peaks' lines (`SCALE_RANGE` 0.6 to 1.6 times the median-spacing estimate) and `_order_lines` keeps the rows in order; `csv_axes(...).steps` alone still misreads an approximate csv, so do not build on it.
- Rule: Match csv rows to the image's peak lines by order from one anchor with one scale for both axes, and move the whole comb, never row by row or by the csv's own spacing
- Source: handoff-rule of run 20261217-012709-c4f2b8#a334b2b3fd

## L-319 — 2026-12-17 — [crew-builder-ml] A lattice with one missing line repeats more strongly at twice
- What: [crew-builder-ml] A lattice with one missing line repeats more strongly at twice its pitch, so the profile found no peaks on LOT08 LE500 (0.42 at 64 px against 0.64 at 128) => rule: take the pitch as the shortest strong repeat that the best repeat is a multiple of.
- Why: LOT08_W01 LE500's y profile misses one line; its autocorrelation was 0.42 at the 64 px pitch and 0.64 at 128 px, so the best repeat gave twice the pitch and `profile_peaks` found no peaks (run 20261217-012709-c4f2b8).
- How to apply: `semlab/ml/profiles.py` `_pitch` takes the shortest autocorrelation maximum of at least max(`MIN_REPEAT`, half the best) whose multiple the best lag is (within 0.1), else the first within 0.8 of the best; test a gapped lattice beside a full one.
- Rule: Take a profile's pitch as the shortest strong repeat that the best repeat is a multiple of
- Source: handoff-rule of run 20261217-012709-c4f2b8#96c765b718

## L-320 — 2026-12-17 — [crew-builder-ml] The scale search with free line skipping fitted a harmonic sca
- What: [crew-builder-ml] The scale search with free line skipping fitted a harmonic scale (2825 against 2000), and the order DP skipped a line when the fitted scale was 9 % off => rule: every fit of rows to lines charges each line with a peak that it passes over.
- Why: when skipping a line cost nothing, a scale that puts rows on every other line fitted as well as the true one: the scale search took a harmonic (2825 against 2000), and the order DP skipped a line at a scale 9 % off (run 20261217-012709-c4f2b8).
- How to apply: `semlab/ml/profiles.py` `_order_lines` charges `PEN_SKIP` (0.5) for each line with a peak passed over between two rows and `PEN_NO_PEAK` (1.0) for a row whose line has none; `_axis_costs`, `_fit_scale` and `_way_cost` go through the same costs, and a new fit of rows to lines does too.
- Rule: Charge every fit of rows to lines for each line with a peak that it passes over
- Source: handoff-rule of run 20261217-012709-c4f2b8#d9a0dff255

## L-321 — 2026-12-17 — [crew-builder-ml] Refining 600 positions on 2048 px took 2.26 s, because the sea
- What: [crew-builder-ml] Refining 600 positions on 2048 px took 2.26 s, because the search regions were gathered, FFT'd and normed again every round => rule: before tuning a round-based search, hoist everything that does not change between rounds (regions, their FFTs, window norms) and profile one call.
- Why: only the template changes between refine rounds, yet each round gathered, FFT'd and normed the search regions again: 600 positions on 2048 px took 2.26 s against the 2 s budget, and 0.845 s in 2 rounds once hoisted (run 20261217-012709-c4f2b8).
- How to apply: make per-site work once outside the rounds, as `semlab/ml/refine.py` `_Matcher` does (search regions' FFTs in float32 and window norms from integral images, made once; each round only multiplies by the template); profile one call (cProfile, BLAS threads 1, under `timeout`) before tuning rounds, window or chunk.
- Rule: Hoist what does not change between rounds of an image pass out of them, and time each step of one call before building on it
- Source: handoff-rule of run 20261217-012709-c4f2b8#3b5654da70

## L-324 — 2026-12-17 — [crew-builder-ml] The offset map's best |r| for the null feature (0.36 to 0.44)
- What: [crew-builder-ml] The offset map's best |r| for the null feature (0.36 to 0.44) passed a one-placement chance of 0.2, and the words called it "cannot tell neighbours apart" => rule: judge a search's best against the same search run on shuffled values (the largest |r| over the whole map per shuffle), never against the chance of a single placement.
- Why: the largest |r| over 8 ways x 1089 offsets is high on noise alone: the null feature GLR_HGT_L0 reached 0.36 to 0.44 on the map against 0.25 at most at any one placement, while the same search on shuffled values gives a map chance of 0.44 to 0.48 (run 20261217-015741-4a1b4c).
- How to apply: `semlab/ml/placescore.py` `offset_map` takes `map_chance` as the 95th percentile over `MAP_SHUFFLES` (100) shuffles of the largest |r| anywhere on the map (`_map_way` returns each shuffle's maximum) and judges the peak's words against it; `chance` (one placement's) stays beside it for the score.
- Rule: Judge a search's best against the same search run on shuffled values, never against the chance of one placement
- Source: handoff-rule of run 20261217-015741-4a1b4c#bed47c1a39

## L-325 — 2026-12-17 — [crew-builder-ml] From a start 1.3 pitches off, cells with half the positions of
- What: [crew-builder-ml] From a start 1.3 pitches off, cells with half the positions off the image raised the map's chance to 0.74 against a true peak of 0.75 => rule: a map cell scores only when most positions (75 %) are read, so that the chance of the search is not set by its emptiest cells.
- Why: an r from half the positions is noisier, and a maximum over the map picks exactly those cells: from a start 1.3 pitches off they raised the map's chance to 0.74 against the true peak's 0.75 (run 20261217-015741-4a1b4c).
- How to apply: `semlab/ml/placescore.py` `MAP_MIN_SHARE` (0.75): `_map_way` passes need = max(`MIN_POSITIONS`, 0.75 x the positions) to `_r_of`, so a cell with fewer read positions has no r, for the observed map and for every shuffle alike.
- Rule: Score a map cell only when most of its positions (75 %) are read
- Source: handoff-rule of run 20261217-015741-4a1b4c#f791836b4d

## L-326 — 2026-12-17 — [crew-builder-ml] A summed-area table of a 2048 px image took 75 ms, because num
- What: [crew-builder-ml] A summed-area table of a 2048 px image took 75 ms, because numpy's cumsum down the rows is 5x slower than along them => rule: sum along the rows, then add the rows one by one, and time each step of an image pass before building on it.
- Why: numpy's cumsum down the rows of a C-ordered array (axis 0) is about 5x slower than along them (60 ms against 13 ms on 2048 px), so the summed-area table took 75 ms of a 1 s score budget (run 20261217-015741-4a1b4c).
- How to apply: build a summed-area table as `semlab/ml/placescore.py` `_sat` does: `np.cumsum(a, axis=1, out=...)`, then `np.add(s[r], s[r - 1], out=s[r])` row by row; time each step of a new image pass on a 2048 px image in a scratch probe before building on it.
- Rule: Hoist what does not change between rounds of an image pass out of them, and time each step of one call before building on it
- Source: handoff-rule of run 20261217-015741-4a1b4c#52aae3c871

## L-327 — 2026-12-17 — [crew-builder-ml] A site whose ROI means were flat still added its feature count
- What: [crew-builder-ml] A site whose ROI means were flat still added its feature count to the pooled denominator (0.865 for 0.99) => rule: in a pooled correlation, count each side only over groups where both sides vary, per feature.
- Why: a flat site adds nothing to the products but still added its count to the pooled denominator, so the pooled r read 0.865 where the varying sites gave 0.99 (run 20261217-015741-4a1b4c, a mid-run fix).
- How to apply: `semlab/ml/placescore.py` `_standardise` gives a flat column count 0 (`_VAR_REL` 1e-12 of the raw sum of squares), and `placement_score` adds a site's ROI count to a feature's side only where that feature's count is above 0 (`saa += na * (nb > 0)`); test with one flat site among varying ones.
- Rule: In a pooled correlation count each side only over groups where both sides vary, per feature
- Source: handoff-rule of run 20261217-015741-4a1b4c#57b498c072

## L-333 — 2026-12-17 — [crew-builder-ml] A ratio against the reference ROI under a reference norm, (a -
- What: [crew-builder-ml] A ratio against the reference ROI under a reference norm, (a - L) / (bg - L), divided by the reference's own noise and read r 0.0 on qa's fixture where the raw ratio read 0.8 => rule: when a norm subtracts a level taken from an ROI, never divide by that same ROI's value after subtracting; drop such a feature and say why in the names' docs.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-024554-e288d8#446d42a1d7

## L-334 — 2026-12-17 — [crew-builder-ml] Probe before building: a summed-area table cost 23 ms per 2048
- What: [crew-builder-ml] Probe before building: a summed-area table cost 23 ms per 2048 px image, while gathering every box's pixels cost 0.15 to 3.8 ms and percentiles need the pixels anyway => rule: time a summed-area table against a direct gather for the ROI sizes in use before choosing it; it pays only for many reads per image (a map), not for one read per position.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-024554-e288d8#d2260339fa

## L-361 — 2026-12-17 — [crew-builder-ml] I fitted the csv on the peaks' lines as asked and the scale wa
- What: [crew-builder-ml] I fitted the csv on the peaks' lines as asked and the scale was still 3 % off: the errors-in-variables bias was gone, but the errors' chance lean on 6 to 12 ro [cut here: 11 of 411 characters] => rule: before building a fit's fix, compute its standard error on the fixture; if the bar is under it, find the outside fact that closes the gap (here the owner's pixel sizes) and take it only within the fit's own error.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-094005-2880c6#de91c06289

## L-362 — 2026-12-17 — [crew-builder-ml] My first far-row test centred the disturbance over every posit
- What: [crew-builder-ml] My first far-row test centred the disturbance over every position, which pulled the 0.6-pitch row back to 0.36 => rule: a planted case that must stay beyond a bound is centred by the other rows only, and the test asserts the bound after centring.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-094005-2880c6#054a1f4ac6

## L-376 — 2026-12-17 — [crew-builder-ml] A found/not-found threshold first set by eye lost real lines a
- What: [crew-builder-ml] A found/not-found threshold first set by eye lost real lines and let ground through, because the null on bare ground is heavy-tailed => rule: set the not-found threshold from the same search run on bare ground (99th percentile), and report both tails.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-173918-29ef01#b666e9df1e

## L-377 — 2026-12-17 — [crew-builder-ml] Kinds of line read from the skewed level-2 peaks mixed up on o
- What: [crew-builder-ml] Kinds of line read from the skewed level-2 peaks mixed up on one wafer => rule: take the kinds from the csv's own row spacing in px.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-173918-29ef01#f6293f2475

## L-378 — 2026-12-17 — [crew-builder-ml] A 6 px start offset reaches the end of a 0.4 x spacing window
- What: [crew-builder-ml] A 6 px start offset reaches the end of a 0.4 x spacing window and a pair partner sits 20.6 px away => rule: test the bound at a start offset the window can hold and say what a larger one does.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-173918-29ef01#a8fe7e9e8b

## L-386 — 2026-12-18 — [crew-builder-ml] A staggered image cannot be pooled before alignment, and the g
- What: [crew-builder-ml] A staggered image cannot be pooled before alignment, and the ground mask of the refinement (rows' places) treated a shifted line as ground => rule: when level-2 points can differ by column, every step that uses the rows' places (ground mask) takes them per column.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-004940-0784aa#52a6cc82f9

## L-392 — 2026-12-18 — [crew-builder-ml] A bound set on one fixture seed failed by a hair on others (ma
- What: [crew-builder-ml] A bound set on one fixture seed failed by a hair on others (max over thousands of lines, offsets against a truth that ignores the columns' own jitter) => rule: bound a tail by a percentile plus a wider absolute max, compare a mean with the truth's own mean over the same lines, and run the module on three seeds before calling a bound honest.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-051653-fcb2a7#2e0009184d

## L-397 — 2026-12-18 — [crew-builder-ml] A per-site cut on a sorted list of noisy spacings flipped one
- What: [crew-builder-ml] A per-site cut on a sorted list of noisy spacings flipped one site to "one kind" (seed 59) and a fixed 5x ratio against the largest of three noise draws failed on se [cut here: 13 of 413 characters] => rule: decide a property of the whole csv once from all sites pooled with a statistic that has no cut (parity means), and bound a signal by a multiple of the chance level, never by the largest of a few noise draws.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-054625-314e3e#83c42fd883

## L-398 — 2026-12-18 — [crew-builder-ml] A fixed-prominence floor sat inside the staggered noise tail (
- What: [crew-builder-ml] A fixed-prominence floor sat inside the staggered noise tail (0.34 vs 0.30) and only showed on a seed I had not tried => rule: before leaving a floor, measure the real lines' and the noise bumps' distribution on 3+ seeds and set it between them, and run a fixture module on seeds not looked at (name them) before saying it holds.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-054625-314e3e#69ca77811f

## L-404 — 2026-12-18 — [crew-builder-ml] A first real-pipeline reading of the image feature (the plain
- What: [crew-builder-ml] A first real-pipeline reading of the image feature (the plain strip mean, r 0.40) lost to the csv's own feature while qa's perfect reader won, and the fault was the reader [cut here: 19 of 419 characters] => rule: before saying an image feature is worse than the csv's, read it as a difference with a ground ROI beside the line (removes the file's gain and trend) and print both next to the perfect reader's number.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-071337-7cec0b#c393a347e2

## L-405 — 2026-12-18 — [crew-builder-ml] A gate box of 7x7 pixels read the thin line at r 0.24 to 0.36
- What: [crew-builder-ml] A gate box of 7x7 pixels read the thin line at r 0.24 to 0.36 and a 3 x 9 box at 0.31 to 0.42 on the same points => rule: size a ROI to the structure (thin across, long along) and print the score at each shape on the fixture before fixing the constant.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-071337-7cec0b#888886ffe3

## L-432 — 2026-12-18 — [crew-builder-ml] A comb search that moved only its best 2 px candidate looked r
- What: [crew-builder-ml] A comb search that moved only its best 2 px candidate looked right at 20 lines and failed at 76: rounding error times teeth beat a lost end tooth => rule: a coarse candidate search refines its best several candidates, not one, and a scale feature gets a test at the owner's count (76 teeth), not the small fixture's.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-202513-10c065#c6301f1f93

## L-439 — 2026-12-18 — [crew-builder-ml] A test bound of 2 lost lines a site, set on seed 7 only, faile
- What: [crew-builder-ml] A test bound of 2 lost lines a site, set on seed 7 only, failed on 5 of 22 seeds (the count is Poisson, mean 0.74) and the failure first read [cut here: 15 of 415 characters] => rule: before calling a seed failure a defect, print which line, which assert and which quantity (here the y match, not x), sweep 20+ seeds for the count per site, and set a count bound from the measured max with the sweep in the comment.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-215615-1496b1#515fabd5b7

## L-475 — 2026-12-21 — [crew-builder-ml] A rank-by-present-rows kind parity looked right on equal count
- What: [crew-builder-ml] A rank-by-present-rows kind parity looked right on equal counts and collapsed to one kind when a middle row had no point => rule: a feature that lets rows go missing is tested by leaving a middle row out and by running the same test with the new code switched off to see it fail.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-174618-bc6a23#0ac342a5a6

## L-476 — 2026-12-21 — [crew-builder-ml] A stored "15th line" went one off when a moved image gained a
- What: [crew-builder-ml] A stored "15th line" went one off when a moved image gained a bump at its edge => rule: store a user's pick of a found peak as a place measured from the site's own comb (pixels), never as an ordinal in the found list.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-174618-bc6a23#c09823d00c

## L-477 — 2026-12-21 — [crew-builder-ml] On evenly spaced lines the run of a comb is a tie that a per-s
- What: [crew-builder-ml] On evenly spaced lines the run of a comb is a tie that a per-site noise draw broke differently on each site, so one shift number could not serve all sites => rule: break a tie of equal runs by something the same on every site (height, then the most centred), and report how many runs fit.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-174618-bc6a23#4f599a32a7
