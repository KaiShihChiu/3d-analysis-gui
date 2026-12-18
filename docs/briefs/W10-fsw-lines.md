# W10-fsw-lines: lines between bars are found on a strip profile; two best points, peak top and geometric centre, side by side

Owner, 2026-12-17 (docs/requirements.md section 2, "A real structure, drawn by the owner"; the
sketchpad case `docs/owner-sketches/cases/20261217-104735/`, log in `docs/owner-sketches/log.md`):

- The structure: long bright bars along y; in every gap between two bars thin lines cross from
  bar to bar, two per pitch at unequal spacing, far darker than the bars (about 1 : 5). One csv
  row is one line. 1 nm/px, pitch 49 nm.
- Where to read: "for x, first work out the midline of the left and right bars, then take a few
  pixels to each side as the ROI width"; along y the lines are peaks of that strip's gray
  profile, on a ground that may trend along y.
- The order: "csv physical position + template matching, then fine tuning."
- On the image made from numbers (`sketchpad/fsw.py`): "The image counts as similar; the
  algorithm can be tried on it. It can find the peak centre and the geometric centre, two kinds,
  so that the user can compare them."

## Decision D-57

A second kind of structure beside today's (a structure on a grid, refined against the mean
structure, D-53): **lines between bars**. For it, level 3 of D-53 is not a 2-D patch match:

1. **x** is the midline between the two bars beside the position: half-way between the left
   bar's falling edge and the right bar's rising edge, read over a few rows around the line.
2. **The strip**: midline +- a half width the user may set (default 4 px); its mean along x is
   the line's profile along y; the ground's trend along y is taken out.
3. **y, two best points, both found by one job and both kept**:
   - **peak top**: the top of the line's gray peak on the strip profile;
   - **geometric centre**: the middle of the line's extent along y (the two places where the
     profile crosses `profiles.EDGE_LEVEL` of its height above the ground: the rule today's
     mean structure's centre follows).
   The two differ on a skewed line. Neither is "the" best point: the user sees both on the image
   and on the profile, with how far apart they are, and picks which one the features are read
   at. Proposed default for this kind: peak top (the owner's words on this structure: "one csv
   row is one line, the place near its peak"); the owner may overturn it. For the grid kind
   nothing changes (the geometric centre, or the point the user names).
4. The line is found by matching the **mean line** (the mean strip profile of the lines of the
   same kind: the two lines of a pair are two kinds, their neighbours sit on opposite sides) to
   a fraction of a pixel, inside a window that cannot reach the other line of the pair.

What the trial on the generated image gave (`python -m sketchpad.fsw`, 600 lines, seeds 0 to 2
alike; a trial, not the product's code): the csv's shift (+7, -13) px found as (-6.9, +12.2);
x by the midline: median 0.06 px, max 0.31; y by the plain peak top: scatter median 0.40, p95
1.18, max 2.96 px; y by matching the mean line: median 0.32, p95 1.05, max 1.55 px; without
noise 0.19 px. The numbers below are set from these.

Order: part A (qa), then B (builder-ml), then C (builder-data), then D (builder-ui).

## Part A, qa (W10-qa-fsw-fixture): a preset that holds this structure and its truth

Read `sketchpad/fsw.py` (`generate`, `DEFAULTS`): it is the image the owner called similar. Port
it into `tools/synth` (do not import `sketchpad`: it is not the product and not on its import
scan); keep its numbers.

1. **Preset `fsw`** of `make_fixtures`, also written to `sample_data/fsw/` (the owner tries by
   hand). One csv is one wafer (D-45); two wafers, one care area each, two sites each; per site
   20 columns (gaps) x 30 rows (lines, 15 pairs): 600 positions, the owner's scale. Images
   1 nm/px, about 1281 x 831, `Internal_Site_<N>_.tiff` and `Topography1` to `4` (aligned,
   differently shaded, as in `placed`), each site its own seed, gain and offset.
   - Wafer 1: the generator as it is (both lines of a pair skewed the same way), csv in um.
   - Wafer 2: the skew mirrored inside a pair (the owner's own YZ drawing shows the two peaks of
     a pair mirrored), csv in mm. Here peak top and geometric centre differ in opposite
     directions for the two lines of a pair.
2. **The csv**: the columns the other presets have; one row per line; `WAFERXREL`/`WAFERYREL`
   are the nominal grid (the midline of the gap; the line's nominal y) in csv units, **off from
   the image** as a real csv is: a shift of the whole site under half a pitch (the generator's
   (+7, -13) px on one site, another of your choice on the next, both in the truth: note that
   13 px is more than half the 20.6 px between the two lines of a pair, so the nearest peak to a
   csv row is the wrong line on that site), plus a seeded error per line (sd 2 px), plus the
   line's own jitter the generator has. `GLR_FSW_L0` follows the line's own brightness (the
   generator's `amp`) with noise, so the placement score of D-51 has something to find; say the
   rule in the truth. The position grid must read 30 rows x 20 columns (hold it in a test).
3. **The truth**, key `fsw` of `truth.json`: per csv and care area the placement in the same
   words as `placed` (matrix, px_per_unit, offset, per-site shift); per site and position (in
   the csv's row order, with the SRCROW or the key the `placed` truth uses):
   - `mid_x`: the midline between the two bars' edges at the line (rows +- 4);
   - `top_y`: the generator's own parameter;
   - `peak_y` and `centre_y`: what an exact reader would see, measured **on the image before
     noise** (after the beam blur), on the strip `mid_x` +- 4 px averaged along x, with the
     ground the generator added taken out: `peak_y` the maximum of that profile to a fraction of
     a pixel (a spline through the samples, not a three-point parabola: the peak is skewed);
     `centre_y` the middle of the two crossings of `semlab.ml.profiles.EDGE_LEVEL` (0.15) of the
     line's height above the ground. Say the strip width and the level in the truth.
   - the line's kind (first or second of its pair), its `amp`, and one **wiped line** per wafer
     (drawn with no line; the csv still has its row) named in the truth.
4. Tests in `tests/e2e` that hold the fixture's own truth without product code that does not
   exist yet: sizes and counts; a plain strip peak on the stored image within 3 px of `peak_y`
   at every line that is not wiped; `centre_y - peak_y` has one sign on wafer 1 and both signs
   by line kind on wafer 2, and its size is said in the hand-back (mean and sd per wafer and
   kind: main passes the numbers on); the csv's row is nearer the wrong line of the pair on the
   site shifted by 13 px.
5. Say the pixels and bytes of the preset and what it adds to the suite's time.
6. In the same run, **W8-qa-layout-marks**: remove the expectedFailure marks of H1 to H4 and H2b
   in `tests/e2e/test_w_place.py` (builder-ui mended them; they are unexpected successes and
   your check is red on them).

Check: `checks/qa.py` green. Tests in the background; nothing shows a window.

## Part B, builder-ml (W10-ml-fsw-lines, after part A): the lines kind of the refinement

1. **Levels 1 and 2 on this structure first.** Run today's profiles (`roi_profiles`,
   `profile_peaks`, `comb_fit`, `grid_points`, `propose_orientation`) on the preset and report
   what they give. What must hold: the columns of the csv are the **dark** gaps of the x profile
   while the rows are the **bright** lines of the y profile (a polarity per axis); the y
   profile's peaks come two to a pitch at 20.6 and 28.4 px, and the comb of the csv's rows fits
   them one way only (a comb moved by one line fits worse and must not win), also on the site
   whose csv is off by 13 px; the lines are a tenth of the bars' height, so the y profile must
   be read where the bars do not drown it (the bars are constant along y: say whether the whole
   ROI's profile is enough or the gaps' columns alone are needed). Mend what is in your files;
   what the screen must offer for it (a polarity per axis, a kind) goes back as a request.
   **The direction (owner, 2026-12-17: "might the csv's physical positions map onto the image
   in the opposite direction, because of the coordinates?").** A csv's y usually grows upward
   and an image's rows downward, so a flip is the likely case, not the rare one. This
   structure's geometry cannot tell it: the rows' spacings read a, b, a, b, ... a from either
   end, and the columns are even. So for each axis the flip is decided by something that is not
   the spacing, and the words say by what: the D-51 score of the two ways against a csv feature
   (GLR_FSW_L0 follows the line's brightness), the wiped line's place, or the user. Never
   chosen silently: when the two ways score alike the screen says "cannot tell" and asks. Done
   when: the fixture's flipped wafer (a request to qa if the preset has none: one wafer with
   the csv's y growing upward) is proposed its flip with the reason, and with GLR_FSW_L0
   shuffled it says it cannot tell.
2. **Level 3 for the kind `lines`** (an argument of the refine job beside today's kind; today's
   path is not changed): points 1 to 4 of D-57 above. Arguments: the strip's half width
   (default 4 px), which best point is the refined point (`peak` | `centre`). The result has
   today's shape (`RefineResult`, `RefinedSite`: refined pixel, move, match, found), and beside
   it **both** point sets per position, the mean line of each kind with its own peak top and
   centre marked (the picture the screen shows in place of the mean structure), and the
   comparison in numbers: per position `centre - peak` in pixels and csv units, and a sentence
   ("600 lines: the centre lies 0.7 px above the peak on average, sd 0.3 px; first lines of a
   pair +0.6, second -0.8").
   - The kinds of line are found from the csv's own row spacing (alternating spacings give two
     kinds; even spacing one); do not assume two.
   - The bound: no point may reach the other line of its pair (a window under half the smaller
     spacing); a line whose match is low or whose best place is on the window's edge is not
     found and stays at level 2, as today.
   - Try both ways of getting the centre (per line on its own profile; or the mean line's
     centre carried over by the match) and the plain top against the matched top; keep the best
     against the truth and say the numbers of the others in the hand-back.
3. **Done when**, on every site of qa's `fsw` (lines that are not wiped): x within 0.5 px of
   `mid_x` at every line, median at most 0.15 px; the peak top against `peak_y`: mean within
   +-0.3 px, median |error| at most 0.5 px, 95 % at most 1.3 px, no line more than 5 px off; the
   geometric centre against `centre_y`: the same bounds; no pick needed for the site whose csv
   is off by 13 px; the wiped line is reported not found and is not placed on its neighbour;
   600 lines on a 1281 x 831 image under 2 s as a job. A bound the noise does not allow is
   reported with the measured number and the noise-free number beside it, not met by tuning to
   the seed.
4. Requests: to builder-data, the fields to keep (both point sets, the kind, the strip's half
   width, which point is in use); to builder-ui, the calls as built.

Check: `checks/builder-ml.py` green; tests in `tests/ml` on the preset. Python 3.8, numpy and
scipy only.

## The owner, 2026-12-17 (second round): what changes in parts A, B and D

1. "Matching by site is a filter, isn't it? ... We can choose one feature column (usually GL), so
   it can be set against the GL computed afterwards; that secures the placing to a degree."
   That is the check feature of D-51; it stays the user's choice, GL columns proposed first,
   and for this kind it also decides the flip.
2. "The x and the y projection should belong to different ROIs; that may show the accuracy
   better." **Two ROIs, one per projection** (each starts as the whole image without its data
   bar; the user may draw either). For this structure the y projection is read in the gaps only
   (the bars drown the lines otherwise) and both leave the anchor out.
3. "The csv's spacing is still right: if it holds thirty rows and twenty columns, the image
   must hold that many structures. Each structure's place is a little off, so the tool's GL is
   not so stable; that is why we analyse the image." So the csv's grid (counts and spacings) is
   trusted as a rigid comb for levels 1 and 2: the whole grid is laid on the peaks by one offset
   per axis, and a count that does not hold (30 rows asked, 29 peaks found in the ROI) is said,
   not worked around. What moves is each structure, and level 3 finds it.
4. "At the side of a real image there is an anchor pattern, a structure that has nothing to do
   with FSW." "Every site is taken the same way, so the anchor's place does not change." So the
   direction (turn, flip) is one fact per csv and care area, decided once and used for every
   site; and the anchor is something the ROIs must be able to leave out, and that must not be
   read as a column or a row when the user has not drawn a ROI (say what happens then).

**Part A2, qa (W10-qa-fsw-anchor)**: in preset `fsw`, (a) an anchor pattern at one side of every
image, the same place on every site (a bright structure unlike the bars and lines, beside the
field with a margin, inside the image; its box in the truth); (b) a third wafer whose csv y
grows upward (the image is the same way up as the others: the truth's flip says y), anchor at
the same image side; (c) the truth names, per site, a ROI for each projection that leaves the
anchor out. Tests hold it. The numbers of part A stay.

## The owner, 2026-12-17 (third round): the ROIs are kept, and other csv may share them

"Keep them. Other csv can share this ROI too."

**Part C2, builder-data (W10-data-rois, answers E-544).** The two placing ROIs (x projection, y
projection; image pixels, with the image size they were drawn on) are kept per csv and care
area: set, read, clear. Shared two ways: `copy` to named csv (the user's "use for these csv
too"), and a csv with none is **proposed** the ROIs of another csv of the project with the same
care area and image size (the newest; the call says whose they are); a proposal is not stored
until taken. ROIs of another image size are not proposed (say so in the words). A changed ROI
makes the placing's results that were read with it stale, as a changed point does. Schema step;
old workspaces open.

## The owner, 2026-12-18 (fourth round): columns that do not line up; three constants opened

Shown `explain_columns.png` (columns aligned against every second column 12 px lower): "In
theory it will be example one, but let us take example two into account too; perhaps the columns
can first be matched by a template, as an alignment done only where it is needed?" And on the
constants: "As proposed" (least match, least height, the centre's level, opened to the user;
the search window and the bound stay fixed). The x pitch may be typed by hand.

**Part B2, builder-ml (W10-ml-columns).**
1. **A y offset per column, found by matching, used only when needed.** After the gaps are
   found, each gap's own y profile is matched against the profile of all gaps (or the csv's comb)
   within less than half the repeat (the doublet makes it unique there), to a fraction of a
   pixel: one offset per column. When every offset is small (say under 2 px, your number with
   its reason) the pooled profile of today is used and the words say "columns line up (largest
   offset 0.6 px)". Otherwise the columns are shifted by their offsets before they are pooled,
   the level-2 points of a column carry its offset, and the words say which columns sit where
   ("columns 1, 3, 5 ... sit 12.0 px lower"). A column whose own profile is too weak to match is
   said and takes its neighbours' offset. Result fields for the screen and the store: the
   offsets, whether they were used, the words.
2. **Three arguments** of the lines refinement, with today's constants as defaults and their
   allowed ranges: the least match (0.5), the least height as a share of the mean line's (0.3),
   the level of the geometric centre (0.15, `EDGE_LEVEL`; the grid kind keeps its own). A changed
   level changes `centre` only; say what each does to the counts in the sentence.
3. **The x pitch given by hand** (an argument; None: found as today), used for the gaps' search.
4. **An optional smoothing for the alignment** (owner, 2026-12-18: "perhaps an optional
   smoothing is needed too, for the alignment"): `smooth_px` (None: today's values; 0 to 6 px, a
   Gaussian) on the profiles used for finding and aligning only (line peaks, column matching,
   the strip during the match). The reported peak top and centre are not biased by it (a skewed
   peak's top moves toward its gentle side when smoothed): the mean peak error stays within
   +-0.3 px at 0, 1.5 and 4 px. In the Advanced row of the screen.
Done when, in tests/ml on qa's `fsw`: unchanged images say "line up" and give today's points
within 0.05 px; with every second gap column of an image rolled down by 12 px in the test (and
by 5 px, and one single column by 8 px) the offsets are found within 0.5 px, 30 lines are read,
and the refined points meet part B's bounds against the truth shifted the same way; the three
arguments change what they should (a least match of 0.95 loses most lines and says so; a level
of 0.5 moves the centre toward the peak); the grid path and today's tests stay green.

**Part D2, builder-ui (W10-ui-lines-rest and W9-ui-tem-correlations, one run).** Lines page: the
column offsets' words under the counts; an "Advanced" row, closed by default and of fixed room
(D-55): least match, least height, centre level, x pitch by hand (empty = found); the nm/px
label whole; the stale position features shown in the window after a point switch; the
count-mismatch test; the trim of the direction's scores dropped (E-554). Then the TEM column and
reference rows of `docs/briefs/W9-tem-correlations.md` point 3. Captures at 1920 x 1080 and
2048 x 1152 (125 %); 1280 x 775 is not a gate (owner, 2026-12-17).

## Part C, builder-data (W10-data-two-points, after part B's request)

The stored refinement keeps, for the lines kind, both point sets and which is in use; switching
the point in use does not run the job again; features at the positions (posfeat) read the point
in use and are stale when it changes; `IMG_DX`/`IMG_DY` say which point they are of. Old
workspaces open. Written in full from builder-ml's request.

## Part D, builder-ui (W10-ui-fsw-compare, after part C; after builder-ui's digest)

The Place page: the kind of structure (Grid | Lines between bars) per csv and care area, the
strip's half width, **Best point: Peak top | Geometric centre**; with Compare on, both are drawn
on the image in two marker styles; the mean line's profile with both points marked takes the
mean structure's place; the list has both y, their difference and the match; the sentence of
part B. No layout moves when the kind or the point changes (D-55); legends outside the image.

### Part D in full (parts B, C and C2 are integrated; the calls are in E-542, E-546, E-549)

On the Place page (`semlab/ui/tabs/placing.py`, `placing_jobs.py`), for the csv and care area
shown; everything heavy in a job, nothing on the UI thread:

1. **Structure: Grid | Lines between bars.** Grid is today's screen, unchanged. With Lines the
   placing runs `fswlines.propose_lines` and the refinement the kind `lines`.
2. **Two ROIs**, "ROI x projection" and "ROI y projection": each drawn on the image (two
   outline styles, named in a legend outside the image), each with Clear (= whole image). Kept
   with `set_rois`; on opening a csv with none, the proposal of `propose_rois` is shown as a
   proposal ("from LOT10_W01, same image size: Use | Ignore") and stored only on Use; **"Use for
   other csv..."** opens a list of the project's csv with that care area (tick boxes) and calls
   `copy_rois`, then shows its words.
3. **The count and the comb** in words as `propose_lines` gives them ("30 rows of the csv, 30
   lines found; 20 columns, 20 gaps"); a count that does not hold is shown as a warning, and
   nothing is stored from it.
4. **Direction**: a line "csv y: same as image | opposite; csv x: ...", how it was decided
   (spacings, score against <check feature>, user, cannot tell) with the scores; the check
   feature is a drop-down (GL columns first); when it cannot tell, two buttons ask the user, and
   the user's choice is stored as the user's (`set_direction`). Decided once per csv and care
   area; the other sites follow.
5. **Best point: Peak top | Geometric centre** (default peak top), `set_refined_point`: no job;
   the table and markers follow; what went stale is said where it is shown (Position features).
   **Compare** on: both points drawn in two marker styles with a line between them.
6. **The mean line** in the mean structure's place: per kind of line its profile along y, the
   peak top and the centre marked, the strip's half width as a field (1 to 12 px; a change asks
   for the refinement again). The sentence of part B under it.
7. **The list** of positions: row, column, kind, x, y peak, y centre, centre - peak, match,
   found; sortable as today's; not-found lines marked and counted.
8. Layout: nothing moves between Grid and Lines, between the points, or as results come in
   (D-55); it fits 1280 x 775 at 96 and 120 dpi and the owner's 2048 x 1152 at 125 %; long
   words are cut with a tooltip as today.

Done when, in tests/ui on qa's `fsw` (no window on the owner's desktop): for LOT10_W01 the walk
Lines -> propose -> refine stores a lines set whose peak points equal the truth's `peak_y`
within the bounds of part B; LOT10_W03 shows "opposite" for y with the score as the reason;
Best point switched to centre changes the markers and the list without a job and marks the
position features stale; ROIs drawn, stored, the app's workspace reopened: the same ROIs; a
second csv is proposed them and takes them on Use; Grid on `placed` behaves as before (its
tests green). Captures of the Lines screen at 1280 x 775 and at 2048 x 1152 (125 %) in
`docs/crew/roles/builder-ui/captures/W10-fsw/` for the main to look at.
