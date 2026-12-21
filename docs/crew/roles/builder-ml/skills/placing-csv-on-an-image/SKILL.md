---
name: lessons-builder-ml-placing-csv-on-an-image
description: Use when you find peaks, pitch or scale on an image profile, match csv rows to its lines, refine positions, or score a placement or offset map against chance.
---

# placing-csv-on-an-image

Putting a csv's positions on an SEM image (D-51, D-52, D-53: `semlab/ml/profiles.py`, `refine.py`, `placescore.py`) fails by whole pitches and by chance that looks like signal. A mark on a structure moves its maximum, a missing line doubles the pitch, an approximate csv slips one row, and the best of a thousand placements beats one placement's chance on noise. These rules keep a placement within its sub-pixel bar and a score honest about its search.

## Do first

- Measure peak minus truth per row on qa's fixture (`placed`, `placed_approx`) before tuning any constant.
- Match csv rows to the image's lines by order from one anchor, one scale for both axes; move the whole comb, never row by row.
- Every fit of rows to lines pays for each line with a peak it passes over (`PEN_SKIP`).
- A search's best is judged against the same search on shuffled values (`map_chance`), never one placement's chance.
- Time each step of one call of an image pass on 2048 px before building on it; hoist what the rounds do not change.
- A threshold or bound is set from the null or the noise on 3+ seeds, and the module is run on seeds you did not tune on (name them).

## Rules

### Locate a structure by the middle of its extent near its foot, measure peak minus truth per row before tuning, and take the pitch as the shortest strong repeat that the best repeat is a multiple of

Place a bump on a profile, or a structure on the mean image, at the middle of its extent where it crosses `EDGE_LEVEL` (0.15) of the way from each side's valley to its top, not at its maximum. Before you change a smoothing, a level or a tolerance, print peak minus truth per row on the fixture so you know which rows are off and by how much.

Why: qa's `placed` pads carry a dot on the rim, which shifts the profile's maximum 0.8 px along x and leaves the feet where they are; the first pin read 1.07 px against the 0.5 px bar. With the extent middle the worst pin is 0.243 px.

Example: `semlab/ml/profiles.py` `_extent_centres` (and `refine._extent_middle` for the mean structure); the truth per row is `tests/ml/test_profiles.py` `Site.truth_px`.

Read the pitch from the autocorrelation as the shortest strong maximum (at least `MIN_REPEAT` and half the best) whose multiple the best lag is, not as the best lag itself. Test a lattice with a missing line beside a full one.

Why: a lattice with one missing line repeats more strongly at twice its pitch. On `placed_approx` LOT08_W01 LE500 read 0.42 at its 64 px pitch and 0.64 at 128 px, so the best lag gave 128 px and `profile_peaks` found no peaks at all.

Example: `semlab/ml/profiles.py` `_pitch`: the loop over lags that takes the first lag within 0.1 of a divisor of the best one, else the first within 0.8 of the best.

Lessons: L-313, L-319

### Match csv rows to the image's lines by order from one anchor with one scale, move the whole comb, and charge every fit for each line with a peak it passes over

When the csv's error can reach half a pitch, read its steps and gaps on the image: fit one scale for both axes against the peaks' lines, put the rows on lines in order from one anchor row and peak, and choose a site's move for the whole comb (most rows on peaks, then the smallest mean move). Never match each row to its nearest peak, take a median of per-row moves, or count steps from the csv's own spacing.

Why: a spacing of 1.8 pitches is a real gap or two rows each 0.4 out, and the csv alone cannot tell: `csv_axis` read LOT07_W01 LE500's 8 rows as 11 steps and missed LOT08 LE500's gap. Nearest-peak matching plus a median moved the other sites' comb one pitch on a csv with rows a third of a pitch out.

Example: `pin` and `fit_sites` go through `_fit_scale` (`SCALE_RANGE` 0.6 to 1.6 times the median-spacing estimate), `_order_lines` / `_best_order`, `_match` and `_comb_shift`; `csv_axes(...).steps` alone still misreads an approximate csv, so a new caller does not build on it. `[profiles approximate]`: 80 pins give the same level-2 crossings as the exact csv.

A cost that lets a fit skip lines for free also fits a harmonic: rows on every other line fit as well as rows on every line. Give each line with a peak passed over between two rows a cost (`PEN_SKIP`), and each row whose line has no peak another (`PEN_NO_PEAK`), in every search that places rows on lines (scale, flip, turn, other sites).

Why: with free skipping the scale search fitted 2825 against the true 2000, and the order DP skipped a line when the fitted scale was 9 % off.

Example: `semlab/ml/profiles.py` `_order_lines` charges `PEN_SKIP` 0.5 and `PEN_NO_PEAK` 1.0; `_axis_costs`, `_fit_scale` and `_way_cost` use the same costs, and a new fit is written through them, not with its own.

Lessons: L-314, L-318, L-320

### Judge a search's best against the same search on shuffled values, never one placement's chance, and score a map cell only when most of its positions are read

The chance level of a maximum is the maximum's distribution under the null: shuffle the values, run the whole search, and keep the largest |r| anywhere per shuffle; its 95th percentile is the chance the peak must beat. One placement's chance stays for the score at one placement only, and the words name which chance they used.

Why: the null feature GLR_HGT_L0 reached |r| 0.36 to 0.44 somewhere on the 8 ways x 1089 offsets of the map, above one placement's chance of about 0.2, and the words called it "cannot tell neighbours apart". The same search on shuffled values gives 0.44 to 0.48, and the map now says "does not tell the placement".

Example: `semlab/ml/placescore.py` `offset_map`: `map_chance` over `MAP_SHUFFLES` (100) shuffles from `_map_way`'s per-shuffle maxima; `chance` beside it. A score over many candidate features (no `check`) likewise takes the best candidate's chance under the same shuffles.

A cell of a search whose positions leave the image reads r from fewer points, which is noisier, and the search's maximum picks exactly those cells. Score a cell only when `MAP_MIN_SHARE` (75 %) of the positions are read, for the observed map and every shuffle alike.

Why: from a start 1.3 pitches off, cells with half the positions off the image raised the map's chance to 0.74 against the true peak's 0.75, so the true placement could no longer win.

Example: `semlab/ml/placescore.py` `_map_way` passes need = max(`MIN_POSITIONS`, 0.75 x positions) to `_r_of`; `[map peak]` then finds one clear peak from a start 1.3 pitches off with a map chance of 0.45 to 0.48.

Lessons: L-324, L-325

### In a pooled correlation count each side only over groups where both sides vary

When r is pooled over sites (sum of products over the square roots of the sums of squares), a site where the feature or the ROI means are flat adds nothing to the products and must add nothing to either count, per feature. Test with one flat site among varying ones.

Why: a site with flat ROI means still added its feature count to the pooled denominator, and the pooled r read 0.865 where the varying sites gave 0.99.

Example: `semlab/ml/placescore.py` `_standardise` gives a flat column count 0 (`_VAR_REL` 1e-12 of the raw sum of squares, as R-81), and `placement_score` sums `saa += float(na) * (nb > 0)`.

Lessons: L-327

### Hoist what does not change between rounds of an image pass, and time each step of one call; time a summed-area table against a direct gather before choosing it

Before tuning an image pass or a round-based search, make once what the rounds do not change (search regions, their FFTs, window norms), and time each step of one call on a 2048 px image in a scratch probe (BLAS threads 1, under `timeout`). Mind the axis of a numpy reduction: along the rows of a C-ordered image is several times faster than down them.

Why: refine gathered, FFT'd and normed the search regions again every round: 600 positions on 2048 px took 2.26 s against a 2 s budget, 0.845 s once hoisted. A summed-area table by cumsum down the rows took 75 ms (60 ms against 13 along them) of a 1 s score budget.

Example: `semlab/ml/refine.py` `_Matcher` (FFTs and norms made once, each round only multiplies by the template); `semlab/ml/placescore.py` `_sat` (cumsum along axis 1, then `np.add(s[r], s[r - 1], out=s[r])` row by row). Budgets: `[refine timing]` 2 s, `[score timing]` 1 s and the map 6 s.

A summed-area table pays only for many reads per image (a map), not for one read per position, and percentiles need the pixels anyway: for the ROI sizes in use, time the table against gathering each box's pixels first.

Why: on 2048 px images a summed-area table cost 23 ms an image, while gathering every box's pixels cost 0.15 to 3.8 ms (L-334, from its What).

Example: `semlab/ml/placescore.py` `_sat` serves the map's many reads; a per-position score with percentiles gathers the box instead.

Lessons: L-321, L-326, L-334

### Read an image feature as a difference with a ground ROI sized to the structure, and never divide by the ROI a norm subtracted a level from

Read the image feature as a difference with a ground ROI beside the line (it removes the file's gain and trend), with a box sized to the structure (thin across, long along), and print the score at each box shape and the perfect reader's number beside it on the fixture before fixing the constant. When a norm subtracts a level taken from an ROI, a ratio that then divides by that ROI's own value or noise no longer carries the signal: drop such a feature and say why in the names' docs.

Why: a ratio against the reference ROI under a reference norm, (a - L) / (bg - L), divided by the reference's own noise, read r 0.0 on qa's fixture where the raw ratio read 0.8 (L-333). The plain strip mean read r 0.40 in the real pipeline and lost to the csv's own feature while qa's perfect reader won: the fault was the reader (L-404). A 7x7 gate box read the thin line at r 0.24 to 0.36, a 3 x 9 box at 0.31 to 0.42 on the same points (L-405; all from their Whats).

Example: the image features of `semlab/ml/placescore.py` (check the feature names before citing one): test a new ratio beside the raw ratio, and the box shapes 7x7 and 3 x 9, on qa's fixture.

Lessons: L-333, L-404, L-405

### Compute a fit's standard error on the fixture before building its fix, and take an outside fact only within that error

Before building a fix for a biased fit, compute the fit's own standard error on the fixture. If the bar is under it, find the outside fact that closes the gap and take it only within the fit's own error.

Why: fitting the csv on the peaks' lines removed the errors-in-variables bias, yet the scale stayed 3 % off, because the errors' chance lean on 6 to 12 rows was larger than the bar; the owner's pixel sizes closed the gap (L-361, from its What).

Example: `semlab/ml/profiles.py` `_fit_scale` on a site of 6 to 12 rows: print the scale's standard error beside the 3 % before choosing the fix.

Lessons: L-361

### Take kinds of line from the csv's own row spacing in px, work per column when columns can differ, and test missing rows and ties

Read the kind of a line (level 1 or 2, pair partner) from the csv's row spacing in px, not from the skewed level-2 peaks. On a staggered image level-2 points can differ by column, so every step that uses the rows' places (the ground mask of the refinement) takes them per column. A feature that lets rows go missing is tested by leaving a middle row out, and by running the same test with the new code switched off to see it fail. When runs of a comb tie (evenly spaced lines), break the tie by something the same on every site (height, then the most centred) and report how many runs fit.

Why: kinds read from the skewed level-2 peaks mixed up on one wafer (L-377); a ground mask from pooled places treated a shifted line as ground (L-386). A rank-by-present-rows kind parity looked right on equal counts and collapsed to one kind when a middle row had no point (L-475). On evenly spaced lines a per-site noise draw broke the tie differently on each site, so one shift number could not serve all sites (L-477; all from their Whats).

Example: `semlab/ml/refine.py` ground mask: build it per column on a staggered fixture and test one shifted line; a kind-parity test with a middle row left out.

Lessons: L-377, L-386, L-475, L-477

### Set a found/not-found threshold from the same search on bare ground, and report both tails

Run the same search on bare ground and take the 99th percentile of its null as the not-found threshold; report both the real lines lost and the ground let through.

Why: a threshold set by eye lost real lines and let ground through, because the null on bare ground is heavy-tailed (L-376, from its What).

Example: the threshold of the search in `semlab/ml/profiles.py` or `refine.py` that says a line is found: derive it from the bare-ground run on qa's fixture, not by eye.

Lessons: L-376

### Centre a planted far case by the other rows only, and test a bound at a start offset the window can hold

A planted case that must stay beyond a bound is centred by the other rows only, and the test asserts the bound after centring. A bound is tested at a start offset the search window can hold, and the handoff says what a larger offset does.

Why: a far-row test that centred the disturbance over every position pulled the 0.6-pitch row back to 0.36 (L-362); a 6 px start offset reaches the end of a 0.4 x spacing window and a pair partner sits 20.6 px away (L-378; both from their Whats).

Example: tests in `tests/ml/test_profiles.py` and `test_refine.py` with a planted row beyond 0.5 pitch.

Lessons: L-362, L-378

### Decide a whole-csv property once, bound a signal by a multiple of chance, and set a floor between real lines and noise bumps measured on 3+ seeds

Decide a property of the whole csv (one kind of line or two) once, from all sites pooled with a statistic that has no cut (parity means), not by a per-site cut on a sorted list of noisy spacings. Bound a signal by a multiple of the chance level, never by the largest of a few noise draws. Before leaving a prominence floor, measure the real lines' and the noise bumps' distributions on 3 or more seeds and set it between them; run the fixture module on seeds you did not look at and name them.

Why: a per-site cut flipped one site to "one kind" on seed 59, and a fixed 5x ratio against the largest of three noise draws failed on some seeds (L-397); a floor of 0.34 sat inside the staggered noise tail of 0.30 and showed only on a seed not tried (L-398; both from their Whats).

Example: the staggered fixtures of `tests/ml/test_profiles.py`: run the module on seeds beyond the ones the bound was set on, and quote them.

Lessons: L-397, L-398

### Bound a tail by a percentile plus a wider absolute max, and sweep seeds before calling a bound honest or a failure a defect

Bound a tail by a percentile plus a wider absolute max, not by the max alone. Compare a mean with the truth's own mean over the same lines, not with a truth that ignores the columns' own jitter. Run the module on three seeds and name them. When a seed fails, print which line, which assert and which quantity (the y match, not x) before calling it a defect; sweep 20+ seeds for a count per site and set a count bound from the measured max with the sweep in the comment.

Why: a bound set on one fixture seed failed by a hair on others: a max over thousands of lines, and offsets against a truth that ignores the columns' jitter (L-392). A bound of 2 lost lines a site, set on seed 7 only, failed on 5 of 22 seeds because the count is Poisson (mean 0.74) (L-439; both from their Whats).

Example: a bound in `tests/ml/test_refine.py` over thousands of lines: percentile 99 plus an absolute max, run on three seeds; a lost-lines count bound with the sweep of seeds in its comment.

Lessons: L-392, L-439

### Refine the best several candidates of a coarse search, and test a scale feature at the owner's count of 76 teeth

A coarse candidate search (a comb moved in 2 px steps) refines its best several candidates, not one. A scale feature gets a test at the owner's count of 76 teeth, not only the small fixture's 20 lines.

Why: a comb search that moved only its best 2 px candidate looked right at 20 lines and failed at 76: rounding error times teeth beat a lost end tooth (L-432, from its What).

Example: a test in `tests/ml/test_profiles.py` that builds a 76-tooth comb beside the small one.

Lessons: L-432

### Store a user's pick of a found peak as a place in pixels from the site's own comb

Store the pick as a place measured from the site's own comb, in pixels, never as an ordinal in the list of found peaks.

Why: a stored "15th line" went one off when a moved image gained a bump at its edge (L-476, from its What).

Example: a test that adds a bump at the image edge after a pick is stored and reads the same line back.

Lessons: L-476

## Before hand-back

- Quote the bracketed lines of `tests/ml/test_profiles.py`, `test_refine.py` and `test_placescore.py` your change touches (`[profiles pin]`, `[refine whole]`, `[map null]`, timing lines) against their limits.
- A new search or score: say which chance it is judged against (one placement's or the search's own) and from how many shuffles.
- Name the seeds a bound was run on; a bound set on one seed is not yet honest.
- A new fit of rows to lines goes through `_order_lines` costs; a new image pass has its per-step timing in the handoff.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
