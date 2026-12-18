# W8-image-positions: an image folder belongs to a csv; the csv's positions are drawn on the image

Owner, 2026-12-16 (docs/requirements.md section 2):

1. "I want to link the images with the csv. An image folder can first be linked to a csv by hand;
   the csv holds the site name of each image, that is no problem."
2. "I want to draw the physical positions of the csv on the image. Mainly I want to know how the
   physical positions of the csv's dies (sites) line up with the picture, so that image-based
   features can be taken out and used too. How is this best designed?"

## The design (decision D-50; the main session's answer, the owner may overturn it)

Three steps, each useful alone, each needing the one before.

**Step 1, the link.** An image folder belongs to one SEM csv (one csv is one wafer, D-45). The user
sets it by hand; the lot and wafer guessed from the path are only a proposal. A csv may have several
folders (a folder per channel, or per care area). Inside the link an image finds its rows by
`SITE`. The link says what it covers: images whose site the csv has, images whose site it lacks,
sites of the csv with no image.

**Step 2, the placement.** One placement maps the physical positions of a site onto the pixels of
that site's image: a scale (pixels per unit, x and y), a rotation, a flip, and an offset. It is
stored once per csv and care area (a care area is a landing energy and measures other positions,
D-27), found on one site and then used for every site, as the SEM to TEM alignment is found once
and used for every die. The user finds it in the image viewer: the site's positions are drawn on
the image, and are dragged, scaled, turned by 90 degrees and flipped until they sit on the
structures; or two positions are pinned to two places of the image, which gives scale, rotation and
offset at once. The viewer then steps through other sites to check it, and a site that sits
differently can keep an offset of its own. The program proposes a start (the pixel size of the tiff
when the file gives one, the image's centre for the site's centre) and never stores a placement
by itself.

**Step 3, features at the positions.** With a placement, a patch of the image around each position
(one pitch wide) gives image features per position, on the csv's own rows, grid and care area. They
enter the Features tab, the alignment with TEM and the Model tab as the csv's own features do: per
structure, not only per image.

Not decided until the owner answers (they change steps 2 and 3, not step 1): whether one image
holds every position of its site; whether the pixel size is known; whether a folder of images is of
one care area; whether the channels of a site share one frame.

## Part A, builder-data (step 1 and what the viewer needs for step 2)

1. `image_folder` carries the csv it belongs to (`sem_dataset`, nullable) and how it came to it
   ('none', 'path', 'user'); schema version up by one, an older workspace opens. The lot and wafer
   a folder has today stay readable (the Images tab reads them); a folder whose lot and wafer name
   exactly one csv is proposed for that csv with 'path'; a user's choice is never overwritten by a
   scan.
2. `set_folder_csv(folder, dataset_id or None)`; `image_folders()` gives the csv (id, own name,
   display name of D-49) and the source.
3. Coverage of a link in one call, from the workspace and the caches, without reading the csv's
   rows where the facts or keys already hold the sites: images, distinct sites of the images, sites
   the csv has, sites the csv lacks (listed, at most 20), csv sites with no image (count, first 20),
   per channel. Say how you get the csv's sites and what it costs cold and warm.
4. The positions of one site for the viewer: `site_positions(dataset_id, site, carearea)` (your
   name): per row the physical x and y, the local x and y in the die (`add_local_coords`), the
   location group, ROW and COL where the group has a grid, the die, and the values of the features
   asked for. Budget: a thread job; warm, under 50 ms for a site of 600 positions on the 20 csv set;
   say the cold cost. It reads through the caches the tables use; it does not load the csv a second
   way.
5. What a tiff says about its own scale: a helper that reads the pixel size from an image file's
   tags when it has one (Pillow only), and says "unknown" otherwise. Do not guess.
6. Not in this part: storing a placement (it waits for the owner's answers), any image feature.
7. Requests: the contract words for main (1.x), and the calls as built for builder-ui.

Check: `checks/builder-data.py` green; tests in tests/data on the `real` preset (it has images per
site) and `by_dataset`. Tests in the background, no visible window.

## Part B, builder-ui (after part A, after W7-ui-csv-label)

The Images tab's Folders card links a folder to a csv (a drop-down of the project's csv, the guess
shown as a guess) and shows the coverage; the viewer draws the site's positions on the image
(step 2) once the owner's answers are in. Written when part A is integrated.

## The owner's answers (2026-12-16) and what they settle

1. "All of them are inside; the image is usually larger." Every position of a site lies in its
   image, and the image extends beyond them.
2. "WAFERXREL / WAFERYREL may be um or mm, not sure; the SEM image should be 1 nm or 0.5 nm per
   pixel, the whole thing is perhaps 2 um, so the match can be found: the distance between the
   structure locations in the csv tells." So the scale is worked out, not asked: the candidates are
   the csv unit (um, mm) times the pixel size (the tiff's own tag when it has one, else 1 and
   0.5 nm/px); a candidate under which the site's positions do not fit inside the image is dropped;
   the rest are offered with what each means ("positions 48 nm apart = 48 px"), the likeliest first.
3. "Different channels and LE all go to the same place; as long as they belong to the same wafer csv
   they are together; they can be told apart by site." A folder is not of one care area. A site's
   care area is that of the csv rows with that SITE; the placement is still kept per csv and care
   area, and the viewer knows the care area from the site.
4. "They are aligned; and average the four topography images into one, as one more image type,
   sumExternal." One placement serves every channel of a site. A derived channel **sumExternal**, the
   mean of Topography1 to 4 of a site, is listed with the file channels, shown in the viewer and
   offered to feature extraction.

## Part A2, builder-data (after part A): the placement and sumExternal

1. **Placement, stored.** Per SEM csv and care area: scale x and y (pixels per csv unit), rotation
   (degrees; the buttons give multiples of 90, the two-point fit any angle), flip, offset in pixels
   of the site's reference point (say which point: the centre of the site's positions is proposed),
   who set it and when; and per site an optional offset of its own. Set, read, clear; schema
   version; old workspaces open. `place(positions) -> pixels` and its inverse as plain functions the
   UI and the feature extraction both call, so there is one arithmetic.
2. **Proposals, never stored by the program.** For a site: the scale candidates of answer 2 with
   their reasons, each with the offset that puts the positions' centre on the image's centre; and
   the two-point fit (two csv positions and two pixels give scale, rotation, offset; with a flip
   given). All of it from numbers the data layer has; no image content is read for a proposal in
   this part.
3. **sumExternal.** A channel named `sumExternal` for every site that has the four Topography
   images: the mean of the four, computed in a job on first use and kept in the workspace cache (key:
   the four files' size and mtime), read back by the same call that reads a file channel. A site
   with fewer than four says which is missing and has no sumExternal. The channel list of the
   project (D-15) names it after the file channels.
4. Requests: contract words; the calls for builder-ui and builder-ml.

## Part B, builder-ui (after parts A and A2, and after W7-ui-csv-label)

1. Images tab, Folders: each folder has its csv (a drop-down of the project's csv by display name,
   the path's guess shown as a guess, "none"), and the coverage line; a click lists what is missing.
2. Viewer: **Positions** on or off. The site's positions are drawn on the image as markers coloured
   by the current feature (the colour scale of the die map; legend outside the image), with the die
   map of the same site beside it: hover and click on either marks the other (Row, Col, value).
   Zoom and pan keep the markers on their pixels. The 50 ms budgets of ui.md 9 hold with 600
   markers on a 2048 px image.
3. **Place positions**: with no placement, the scale candidates are offered; then drag (offset),
   wheel or a field (scale), turn 90, flip x, flip y, numeric fields for all; or **two points**
   (click a position, click its place, twice). "Use for this csv and care area" stores it; Left and
   Right step through the sites to check; a site may keep its own offset ("only this site"), shown
   in the site list. Undo of the last change; Esc leaves without storing.
4. `sumExternal` in the channel buttons, labelled as the owner names it.
5. Captures at both sizes; tests in tests/ui on qa's fixture.

## Part C, builder-ml (after part A2): features at the positions

A patch around each placed position (one pitch wide, or a size the user gives) from a channel
(sumExternal included) gives per-position image features on the csv's rows: the statistics and
texture set of today per patch, PCA over the patches. They are a feature set that the Features,
Alignment and Model tabs read as csv features of the site's location group. Written in full when
part A2 is integrated.

## Part D, qa: a fixture that can prove a placement

A preset whose images hold a drawn structure at every csv position of the site under a known
placement (1 nm and 0.5 nm per pixel, csv in um and in mm, a turn of 90 and a flip among the
wafers, the image larger than the positions' extent, the four Topography images aligned and
different), the truth in `truth.json`. Then acceptance lines for the link, the placement, the
sumExternal channel and the features at the positions.

## The owner, 2026-12-16 (second round): confirmed, with one addition; and the next question

- "1 and 0.5 nm/px: add an option to type it by hand. The rest is fine." So decision D-50 stands as
  written (the owner's word), and the pixel size is a field the user may type (any positive number,
  nm per pixel), beside the candidates; the csv unit (um, mm) is a choice the user may set too.
  Part A2 point 2 and part B point 3 take both as given values: a typed pixel size and a chosen
  unit give exactly one scale, shown with what it means.
- "We can start thinking about how to find the features. After the physical positions are found,
  what then? An ROI, the gray level there, matched with the csv to see whether there is a
  correlation, may be one way. The alignment must be made sure of first, mustn't it?"

## Decision D-51 (the main session's answer; the owner may overturn it): a placement is proved by a number before any feature is taken from it

The owner's own idea is the proof. Many csv features are measured on these same images, so the gray
level in a small ROI at a rightly placed position follows a csv feature from position to position,
and a wrong placement (a shift by a pitch, a flip, a turn) loses it. So:

- **Placement score.** For a placement, a channel and a csv feature (the "check feature"; proposed:
  the one with the highest score, the user may pick): the correlation, over the positions of a site
  and over all sites, between the mean gray level of a ROI at each placed position (a box of a
  fraction of the pitch, centred on it) and the feature's value, with its chance level (the same
  placement with the values shuffled among the positions), as the SEM to TEM alignment gives match
  against chance.
- **Offset map.** The score for every offset in a window of a few pitches around the placement, at
  a step below the pitch, for the eight turns and flips: one clear peak says the placement is the
  only one that fits; several equal peaks one pitch apart say the feature cannot tell neighbours
  apart, and the tab says so instead of choosing.
- **Per site.** The score of every site and the shift of each site against the placement (found
  from the image alone, by where the repeating structure sits); a site that scores low or sits
  apart is listed, and may keep its own offset.
- **The mean structure.** The average of all placed patches of a care area and channel: sharp when
  the placement and the sites agree, blurred when they do not. It is shown beside the score.
- Features are offered only from a placement the user has accepted after seeing these.

Arithmetic: one summed-area table per image gives any ROI mean in constant time, so the map is a
job of seconds, in the process pool, never on the UI thread.

## Proposal for the features (step 3; waits for the owner's reaction before it is built)

1. **ROIs drawn once on the mean structure.** The user draws named boxes on the mean structure
   (top, left wall, right wall, bottom...); each box is kept in physical units against the
   position, per care area, and applies to every position, site and wafer.
2. **Per ROI and channel, plain statistics**: mean, standard deviation, median, 10th and 90th
   percentile, and between two ROIs a difference and a ratio. Names say what they are:
   `IMG_<channel>_<roi>_<stat>`.
3. **Gray levels made comparable.** A SEM image's brightness and contrast are set per image, so a
   raw gray level differs between sites for no physical reason. A choice per feature set: raw; or
   against a reference ROI of the same image (background); or ratios of ROIs only. The Features tab
   shows by wafer and site whether a feature jumps from image to image.
4. **They are csv features from then on**: on the csv's rows, grid and care area; in Features
   (wafer map, across structures, scatter against any csv feature), aligned with TEM by the
   alignment in use, ticked in Model, validated by LOWO, LODO, LOFO as any other.
5. **A table of correlations** of each image feature with each csv feature and with TEM where
   aligned, with n and the chance level, so the user sees at once what an ROI carries.
6. Later, each only if the simple ROIs fall short: a line profile across the structure (edge
   places, widths, slopes); PCA over the patches with the component images shown; a "where does it
   matter" map (per pixel of the mean structure, the correlation of its gray level with a csv
   feature). The last is never computed against TEM on the rows a model is validated on.

## The owner, 2026-12-16 (third round): confirmed

"The coordinate is the structure's centre; GLR is gray-level related; do 1 to 5 first. Generate
matching SEM images to test with."

- A csv position is the **centre** of its structure: a placed marker sits on the structure's centre,
  the ROI of the placement score is centred there, and ROIs of the features are kept as boxes
  against that centre.
- The `GLR_*` features are gray-level quantities: the check feature of the placement score is
  proposed among them first.
- Decision D-51 and points 1 to 5 of the feature proposal are the owner's now; point 6 (profiles,
  PCA of patches, the "where does it matter" map) is not built until asked.

## Part D in full, qa: images that match the csv (first in order; everything else is proved on it)

The fixtures' images must be images of the csv they stand beside, so that a placement has a truth:

1. Per site one image per channel (`Internal`, `Topography1` to `4`), **larger than the extent of
   the site's positions**, with a structure drawn at every csv position of the site, its centre on
   the position under a placement known to `truth.json` (pixels per csv unit, turn, flip, offset;
   per care area; one or two sites with a shift of their own of a few pixels, as a stage would
   give).
2. The gray level of each drawn structure follows the csv: a `GLR_*` feature of that row sets the
   brightness of a part of the structure (say which part and by which rule in `truth.json`), with
   noise, so that the right placement scores high against that feature and a placement one pitch
   off, flipped or turned scores at chance. At least one feature that cannot tell neighbours apart
   (a smooth trend over the die), to prove the tab says so.
3. Each image has its own brightness and contrast (a gain and an offset per image, in
   `truth.json`), and a background region of known level, so that "raw" gray levels jump between
   sites and the reference-ROI and ratio choices do not.
4. The four Topography images of a site are aligned and differ (a left, right, up, down shading),
   so that sumExternal is a real mean and not a copy.
5. Variants among the wafers: csv positions in um and in mm; 1 nm and 0.5 nm per pixel; a pixel
   size in the tiff's tags on some files and none on others; a turn of 90 and a flip on one wafer;
   two care areas in one folder told apart by site.
6. Sizes that keep the suite fast (say the pixels and the bytes); 8-bit and 16-bit tiff both
   present.
7. **`sample_data` regenerated with these images** (the owner tries by hand: "generate matching SEM
   images to test with"): the same csv as today, the images replaced by matching ones; say in the
   hand-off the command, the counts and what the owner should see when the placement is right
   (scale, turn, flip, offset per wafer, in a short table main can pass on).
8. Tests in tests/e2e that hold the fixture's own truth (a structure's centre at the placed pixel;
   the planted correlation there and its absence one pitch off), without the product code that
   does not exist yet.

Check: `checks/qa.py` green; nothing shows a window. The other roles' tests must not break on the
new images: run their test folders once on the new preset and report (do not edit them).

## What qa's fixture gives (W8-qa-image-fixture, integrated): the numbers the later parts must meet

The preset `placed` (`python -m tools.synth.make_fixtures --out <folder> --preset placed`; it is
also `sample_data/placed/`): four csv with matching images, the truth under key `placed` of
`truth.json` (per csv and care area `matrix`, `px_per_unit`, `turn_deg`, `flip`, `offset_px`,
`site_shift_px`; per site `centre` (the middle of the extent of its positions), `centre_px`,
`positions_px`; `scale_candidates`; `scores`). The arithmetic of the truth: pixel = A (p - c) +
image centre + offset + shift. `tests/e2e/test_placed_fixture.py` holds the fixture's own truth.

| csv | csv unit | pixel size | px per unit | turn | flip | tiff tag | image |
|---|---|---|---|---|---|---|---|
| LOT05_W01 | um | 1 nm | 1000 | 0 | none | FEI, every file | 224 px, 16-bit |
| LOT05_W02 | mm | 0.5 nm | 2,000,000 | 0 | none | none | 448 px, 8-bit |
| LOT06_W01 | um | 0.5 nm | 2000 | 90 | x | Zeiss, odd sites | 448 px, 8-bit |
| LOT06_W02 | mm | 1 nm | 1,000,000 | 0 | none | ImageJ | 224 px, 8-bit |

LOT06_W02 has every site under both care areas (the shape the owner's data does not have, kept
for the refusal). The other three have LE500 sites 1 to 4 and LE1000 sites 101 to 104 in one folder.

- **builder-data, part A2, done when**: per csv and care area, `place()` with the truth's values
  and each site's `site_shift_px` as its own offset gives `positions_px` within 0.01 px, and the
  inverse gives the csv positions back; the proposals' candidates equal the truth's (`fits` and not
  `too_fine`: one on LOT05_W01 and LOT06_W02, two on LOT05_W02 and LOT06_W01); a tagged file gives
  the true scale alone; a typed pixel size and a chosen unit give exactly one scale; the two-point
  fit from two positions and their truth pixels gives `matrix` within 1e-6 relative;
  `site_positions` on LOT06_W02 with no care area still refuses; sumExternal of every site equals
  the mean of its four Topography files pixel for pixel.
- **A defect qa found in part A (fix it in part A2)**: on `placed`, after all four csv are
  summarised, the folders `placed/images/LOT06/W01` and `W02` are proposed for LOT05_W01 and
  LOT05_W02: the folder's wafer seems to be guessed while only LOT05's csv are known (a match on
  the wafer alone) and never guessed again. Done when
  `tests.e2e.test_placed_fixture.PlacedInTheWorkspaceTest.test_folders_proposed_their_csv` is an
  unexpected success (qa removes its mark). Do not edit tests/e2e.
- **builder-ml, the placement score, done when**: with GLR_FSW_L0 and the truth placement every csv
  and care area scores at least 0.70 pooled and 0.55 per site, above the shuffled chance (0.21 to
  0.31); |r| at most 0.35 one pitch off, flipped, turned and at the other scale; the offset map has
  one peak at the truth's offset for GLR_FSW_L0, and for GLR_TCD_L0 peaks one pitch apart within
  0.2 of each other, said as "cannot tell neighbours apart"; GLR_HGT_L0 (not an image feature) at most 0.35 at the truth and at every wrong placement tried
  (measured: 0.254 at most), and across the offset map never above the map's own chance (measured:
  0.36 to 0.44 by search on noise against a chance of 0.44 to 0.48; a fixed 0.35 does not hold over
  a search of that many offsets); the
  per-site shift finds the four shifted sites within 1 px and no other; the mean structure shows
  the two dots toward +x and +y.
- **builder-ui, the viewer, done when**: with the table's placement typed in, the markers sit on
  the pad centres of every site; LOT06_W01 needs turn 90 and flip x (its large dot points down, its
  small dot left); the coverage line of each placed folder reads 5 channels, 8 sites, none lacking.

## Decision D-52 (the owner, 2026-12-17): the positions are placed by profiles

The owner: "set a ROI -> draw the y projection -> pick the starting position on the profile ->
click the matching position in the physical plot drawn from the csv (row / col) as this
position's y -> then the x projection, the same choice. After one starting point is chosen, the
other positions can be found from the csv's x and y spacing."

This becomes the main way to place (part B point 3 of this brief is changed by it). Drag, turn
90, flip, the numeric fields and two points stay as the other ways; the placement stored is the
same record (`set_placement`, `set_site_offset`), and D-51's score still proves it before any
feature is taken.

What is the owner's, as said: the ROI; the two projections; the pick of one peak on each; the
click on the csv's row and column in the position plot; the rest from the csv's spacing.

What the main session adds (the owner may overturn each):

1. **The profile gives the scale.** The spacing of the profile's peaks in pixels over the csv's
   row (or column) pitch is the pixels per csv unit. So um or mm and 1 or 0.5 nm/px need no
   guess: the tab says "pitch 28.0 px; csv pitch 0.028 -> 1000 px per unit (csv in um at
   1 nm/px)", and a typed pixel size is only a check against it. Where the profile has no
   repeating peaks (one row only), the scale comes from the other axis or from the candidates.
2. **The csv is drawn on the profile.** After the pick, every csv row is a tick on the y profile
   and every column a tick on the x profile, and the tab says how well they sit: "24 rows, each
   within 0.6 px of a peak". That is a proof of the scale and of a tilt that needs no csv
   feature. A tick that sits off its peak by more than a fraction of the pitch is marked.
3. **Both profiles at once**, the y profile beside the image sharing its y axis and the x profile
   under it sharing its x axis, the position plot of the csv beside them: one screen, no wizard.
   A pick is a click on a peak (it snaps to the peak's centre, to a fraction of a pixel) and a
   click on a row or column of the position plot; the arrow keys then move the comb one peak at
   a time.
4. **Structures darker or brighter than the ground.** The peak finder takes either; a choice
   "bright | dark" with the program's guess preset.
5. **The other sites follow.** The comb of the first site is fitted to the profiles of every
   other site of the csv and care area within half a pitch, in a job; the result is each site's
   own offset, listed with how well it sits. The user steps through them; none needs a pick
   unless it is listed as off.
6. **Turn and flip.** With rows on the image's x axis the y profile shows the csv's rows; when
   its peak spacing fits the column pitch and not the row pitch, the tab proposes turn 90. A
   flip cannot be told from an evenly spaced grid by its geometry: where the csv's spacing is
   uneven (a gap, a missing row) the comb fits one way only and the tab says which; else the
   D-51 score of the two ways decides, or the user.
7. **The ROI** starts as the whole image without its data bar (`crop_bottom`); the user draws a
   box to leave out an edge or a label. Profiles are means over the ROI of the channel shown
   (sumExternal included).

What it needs of the images, to be said in the tab when it does not hold: the rows of structures
run along the image's axes (a tilt blurs the peaks; point 2 shows it), and the structures of one
row line up (staggered rows give a comb of half the pitch; the csv's own positions say whether
they do).

### Who builds what

- **builder-ml, W8-ml-profiles (before the score).** Plain functions and one job, tested on qa's
  `placed` preset against its truth:
  - `roi_profiles(image, roi)`: the two mean profiles;
  - `profile_peaks(profile, polarity)`: peak centres to a fraction of a pixel, the pitch in
    pixels and how regular it is;
  - `comb_fit(profile, csv_coords, scale=None)`: the offset (and the scale when not given) that
    puts the csv's coordinates on the peaks, every candidate one pitch apart with its fit, and
    the distance of each coordinate from its peak;
  - `pin(peak_px, csv_coord, scale)`: the offset from the user's pick;
  - the job that fits the other sites.
  Done when, on every csv and care area of `placed`: the pitch gives the truth's `px_per_unit`
  within 0.5 %; with the truth's peak pinned to its row and column the placement equals the
  truth's within 0.5 px at every position; the other sites' offsets equal `site_shift_px` within
  1 px; LOT06_W01 (turned 90, flipped x) is proposed its turn, and its flip is decided as point
  6 says (and the hand-back says which way: by the fit or by the score); a profile of an image
  with no structure says so and proposes nothing. Budgets: profiles and peaks of a 2048 px image
  under 50 ms or in a job; the fit of 8 sites as a job of under 2 s.
- **builder-ui, W8-ui-image-positions (part B point 3 rewritten).** The screen of point 3 above;
  the pick; the ticks and the sentence of point 2; the other ways behind "Adjust by hand".
- **qa, W8-qa-image-acceptance.** The walk: ROI, a pick on each profile, the rows and columns
  on their peaks, the other sites listed, the placement stored equal to the truth; and a fixture
  case that a comb cannot place by geometry alone (an even grid, flipped), to prove the tab
  says so and does not choose.

## The owner, 2026-12-17 (on D-52): no tilt; the csv position is approximate; decision D-53

"Usually there is no tilt; they are periodic grid structures along the horizontal and vertical
directions. But one very important point: the position the csv gives is only an approximate
position; in fact we need to find the best point again at that position (the next step)."

What it changes in D-52:

- A tilt is not searched for. The profiles assume rows and columns along the image's axes; the
  tab says when the peaks are blurred and offers two points.
- **The csv is matched to the image by order, not by distance.** The csv's rows and columns are
  counted (the position grid of contracts 1.6 gives each position its row and column); the pick
  pins one csv row to one peak and one column to one peak, and row k of the csv is then the k-th
  peak from it. The csv's spacing only says how many peaks lie between two csv rows (a gap in
  the csv skips peaks). So an error of the csv position does not move a position to a
  neighbour, whatever its size below one pitch.
- Point 2 of D-52 (the ticks) keeps its sentence but the number is no proof of the csv any more:
  "24 rows; the csv sits 0 to 6 px from the peaks (pitch 28 px)" is said as what the csv's
  positions are worth, and the peaks are what is used.

### Decision D-53 (the main session's answer; the owner may overturn it): every position is refined on the image before anything is read there

Three levels, each a correction of the one before, all bounded so that no point can reach a
neighbouring structure:

1. **Placement** (D-52): the csv's grid on the image, from the user's pick.
2. **The grid of the image**: the position of row i and column j is where the i-th row peak and
   the j-th column peak cross. This takes out what the csv has wrong row by row and column by
   column, and each site's shift.
3. **The structure itself**: around that crossing, in a window of less than half a pitch, the
   place where the image looks most like the **mean structure** (the average of all patches of
   the care area and channel at level 2; D-51 already shows it), by normalised correlation, to a
   fraction of a pixel. The mean structure is built again from the refined places and the search
   repeated until the places stop moving (two or three rounds).

**The best point is the owner's to name, once.** The mean structure is shown large; the user
clicks the point of the structure that counts (its centre by default: the owner said the
coordinate is the structure's centre). Every position's refined point is that same point of its
own structure. The ROIs of the features (point 1 of the feature proposal) are drawn on the same
picture, relative to that point.

What the tab shows, so the user can judge it: the refined points on the image over the csv's own
(two marker styles, a line between them); the list of positions with how far each moved and how
well it matched; the positions that matched badly (a missing or damaged structure, an edge)
marked, kept at level 2 and left out of the features unless the user takes them in; the
distribution of the moves ("600 positions: median 1.8 px, 4 over 6 px, 2 not found").

What is kept: per csv, care area, site and position the refined pixel, the move from the csv's
position (dx, dy, in pixels and in csv units), the match, and the channel and best point it was
found with. The moves are offered as csv-like features too (`IMG_DX`, `IMG_DY`): where the
structure sits against where the csv says may itself say something.

The placement score of D-51 is computed on the refined points (and, for the offset map, with the
refinement off: the map asks about the placement).

### Who builds what

- **builder-ml, W8-ml-refine (after W8-ml-profiles, before the score).** `grid_points` (level
  2), `mean_structure`, `refine_positions` (level 3, the rounds, the bound, the match), as a job
  in the process pool; the best point as an argument. Done when, on qa's `placed` preset: the
  refined points equal the truth's `positions_px` within 0.5 px at every position where the
  structure is whole, for every csv and care area; with the csv's positions disturbed by up to
  a third of a pitch (a seeded copy of the csv, made in the test) the refined points are the
  same within 0.5 px; a structure wiped from the image is reported as not found and never
  placed on a neighbour; 600 positions on a 2048 px image refine in under 2 s as a job.
- **builder-data**: where the refined points are kept (a table of the workspace or the cache);
  builder-ml asks for it by a request with the fields above.
- **qa**: the truth of `placed` gains per-position true centres that differ from the csv's
  positions by a known, seeded error (the fixture's csv positions are exact today, which the
  owner says the real ones are not), and one wiped structure per wafer.
- **builder-ui**: the picture of the mean structure with the best point; the two marker styles;
  the list; inside W8-ui-image-positions.

### The owner, 2026-12-17: D-53 confirmed

"The best point is the geometric point, yes; the error is under one pitch, even under half."

- The best point is a point of the structure's geometry: named once on the mean structure,
  found as the same point on every structure. Not the brightest or darkest pixel, and not the
  place that correlates best with a csv feature.
- The csv's error is under half a pitch as a rule, under one pitch at most. The search window of
  level 3 (under half a pitch around the level-2 crossing) is enough; matching by order stays.
- qa's fixture (W8-qa-fixture-approx): the seeded error of the csv positions is spread up to
  half a pitch (most under a third), and one wafer has a whole row off by more than half a pitch
  and under one, the case that only matching by order places.

### The owner, 2026-12-17: the turn of a square pitch is told by the counts

builder-ml's W8-ml-profiles (integrated) proposes the turn of 90 from the pitches alone, and says
"cannot tell" where the csv's rows and columns share one pitch (LOT06_W01 LE1000, 28 x 28; it
takes the turn of the csv's other care area). The owner: "But row has 30 while col has 20."

So, first part of W8-ml-refine, in `propose_orientation`:

- When the pitches do not decide, the counts do: the csv has R rows and C columns (R != C); the
  profile that holds R peaks is the rows' profile. With the y profile holding C peaks and the x
  profile R, the turn is 90; with R and C, 0.
- The image may be larger than the csv's positions and hold more structures than the csv names
  (the owner: "the image is usually larger"). Then both profiles hold more peaks than the csv
  has rows or columns and the counts alone do not decide; the extents may: the y profile's
  peaks span more pitches than the x profile's, or fewer, as the csv's rows do against its
  columns. Where neither count nor extent decides, the words say so as today, and the other
  care area or the user decides.
- The count also checks a pick: a csv of 30 rows pinned so that its last row falls where no peak
  is, is said ("row 30 of the csv has no peak: the pick is 2 peaks too low?").
- A flip is not told by counts; that stays with the uneven spacing, the D-51 score or the user.

Done when: LOT06_W01 LE1000 is proposed turn 90 by itself where its rows and columns differ in
number (say what the fixture's counts are; if they are equal there, a seeded case in the test
and a request to qa for a care area of 30 x 20 with one pitch); a square pitch with equal counts
still says it cannot tell; a pick that leaves csv rows without peaks is said.
