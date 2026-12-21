# W15: what the owner found while testing (2026-12-21)

The owner ran the program on real data (only the owner can) and reported four things. Their words, translated:

1. "image contrast adjustment"
2. "image folder -> csv assignment: can it be done in the Registry?"
3. "rows x cols is 30 x 20 when chosen in Features, which is right; in Image features one more row appears near the
   centre. It looks as if the FOV average is counted as well, so the alignment may go wrong."
4. "With the y projection on the right: going from Place to Proof and back gives a different projection. One looks as
   if every y is in it, one looks at the ROI. Besides, the ROI projection and the whole-y projection differ: one
   looks to have a trend, one not. This must be solved."

Standing rules hold: Python 3.8 and the allowed packages only; the layout does not move (D-55) and is judged at
1920x1080 and 2048x1152; no test or probe window may come to the foreground; nothing here is proved on real images
(say what is unproved).

## A. The grid of the placement is the structure's, not every row of the site (builder-data; point 3)

What main read in the code (a hypothesis to prove or refute, not a finding):
`Workspace.site_positions(dataset_id, site, carearea)` gives every csv row of the site in the care area. A csv holds
features of different physical positions; a site-average ("FOV average") feature has its own position, near the
site's centre. The Place page (`semlab/ui/placing_jobs.py` `site_job`, `_site_inputs`, `lines_book_job`,
`lines_build_job`, `posfeat_jobs`, `profile_save`, `recipe_jobs`) takes these rows whole, so the site-average point
can be counted as one more row of the comb.

Wanted:
1. A test that shows it first: a synthetic csv with a 30 x 20 structure group and a site-average feature whose
   position is at the site's centre, between two rows. Show what `site_positions` and what the ml side (the lines
   fit, the grid fit, the refinement) count as rows and columns today.
2. The fix where it belongs: the positions used for placing, refining, proof and the position features are those of
   one location group with a grid (a structure group). A site-average group is never a row or column of the comb.
   When the care area holds more than one structure group, the default is the one with the most points and the
   call takes the group's key so the UI can offer the choice.
3. Stored refined points are kept in `site_positions`' row order (store.py, `align`). Do not break what is stored:
   say plainly how an older stored set behaves after the change (still read, or declared stale with a sentence),
   and move `SCHEMA_VERSION` only if it must.
4. Write in the hand-back the exact call builder-ui must use (name, arguments, what the frame holds), and whether
   builder-ml has to change anything (name the function and why). Do not edit `semlab/ui` or `semlab/ml`.

## B. The profile on screen is one function of what is on screen (builder-ui; point 4)

What main read (hypothesis): Place, Refine and Proof are one page; `ImageFeaturesTab.act_step` calls
`act_set_page("place")`, whose `on_show` opens the csv again when nothing is unsaved: `_carearea_changed` runs
`_lines_reset` (both ROIs None), starts `_lines_open` (a job) and `load_site()` at once, so `site_job` reads the
profiles with no ROI (the whole image); a ROI drawn but not stored is lost. `_lines_opened` then sets the stored
ROIs, perhaps without the profiles being read again. Also possible: the grid kind's profile (`d["profiles"].y`,
`roi_profiles`) is drawn where the lines kind's (`fl.y_profile` over the gap columns of `roi_y`) was.

Wanted:
1. Reproduce in a test first: lines kind, ROI y drawn (once stored, once not stored), step to Proof and back, to
   Refine and back; record the y profile's start, length and values before and after. Find the cause; do not paper
   over it.
2. After the fix: the profile drawn is the same before and after any change of step; a ROI in force stays in force
   (drawn and not stored included) until the csv, care area or folder changes; a step change does not read the csv's
   book again when the csv and care area are the same.
3. The trend. Say what each path draws today (raw mean, or the linear trend removed) and why the two looked
   different to the owner. One rule for both: the curve on screen is the raw mean of the pixels it says it reads,
   over the ROI in force, on its own scale; the read-on curve (detrended) is only in the saved PNG, where it is
   named. If the whole-image curve has a trend because of the image itself (shading, the data bar), say so in the
   hand-back with the numbers, and the profile's note line names the range read ("y 412 to 1630 of 2000").
4. Captures at 1920x1080 before and after the step change, same site, in
   `docs/crew/roles/builder-ui/captures/W15-findings/`.

## C. Contrast on the pages that show the site's image (builder-ui; point 1)

The Images page's viewer has a contrast range slider (1 to 99 % by default, `images_jobs.stretch`, a thread job).
The Place page (Place, Refine, Proof) and the Position features page draw the image at a fixed 1 to 99 %.

Wanted: the same range slider on the Place page and on the Position features page, in a row that is already there
(no widget moves, the image keeps its 1100 px at 1920x1080); the stretch off the window's thread, debounced; the
choice kept while the site changes; it changes the picture only (profiles, fits and features read the array, never
the display). A 16-bit image must work (the sample `sample_data/fsw_recipe_16bit` when present). Reset by a double
click on the slider if the widget allows it, else a small "1-99" button in the same row.

## D. The folder's csv in the Registry (builder-ui; point 2)

Today a folder is linked to its csv only in Image features > Folders (`folderpane.act_set_csv`, `pj.link_job`). The
Registry's details of an image folder offer Lot and Wafer only.

Wanted: the Registry's image-folder details show the csv the folder is linked to and let the user set it there (the
same choices and the same job as the Folders pane: a csv, none, the path's guess), and the folder's row in the
Registry's list says the csv. Both places show the same thing after a change in either (the bus). The details pane
keeps its height rule.

## E. A large view of the image and its two projections (builder-ui; added by the owner the same day)

The owner: "The projections are small icons now. I want them larger, or an optional pop-out window to see the image
and the two projections."

The page's layout does not move (D-55) and the image keeps its 1100 px, so the projections are not enlarged in
place. Wanted: a button on the Place page ("Large view...", in a row that is already there) that opens a separate
window (a Toplevel, resizable, opened at about 1600 x 950 or the screen's size if smaller) with the site's image and
the y projection beside it and the x projection under it, each projection at least 240 px thick, sharing the image's
rows and columns (zoom and pan of the image move the projections with it), with the same marks as the page (ROIs,
peaks, lines found, the comb's ticks, the point in use) and value axes with ticks. It follows the page: site,
channel, ROI, polarity, contrast and step changes show in it; closing it changes nothing on the page. One such
window at a time. Nothing is computed twice: it draws what the page already holds. In tests it must never come to
the foreground (the quiet-window rule). Captures of it at 1920x1080 with the lines kind.

## F. The counts need not be equal: the user says which lines and gaps are left out (builder-ml, then builder-ui)

The owner: "It seems to be forced that cols and rows equal the csv's exactly, so the user must draw the ROI again
and again. Better: the user decides which rows or cols are removed, shown at once on the image. More flexible."

Today (`semlab/ml/fswlines.py` `propose_lines`, `_words_counts`, `LinesFit.counts_ok`; UI `pj.counts_words`): the
ROI must hold exactly as many lines as the csv has rows and as many gaps as it has columns, or the proposal is
refused. The csv's spacings stay trusted and the comb stays rigid (one offset per axis, one scale): that does not
change.

Wanted in ml (this run):
1. More lines (or gaps) found than the csv asks is no longer a refusal. The comb is laid on the found peaks as
   now; the program proposes which found lines and gaps are used (the best run under the csv's spacings) and
   reports, per site and axis, which found peaks are used and which are left out.
2. The user's say, as arguments of the job: found lines / gaps to leave out (any of them, not only at the edges),
   and a shift of the comb by whole lines / gaps (up, down, left, right). Choose a representation that holds on
   every site of the csv and care area although sites sit a little differently (less than half a pitch) and say
   why; it is stored with the ROIs later (builder-data, a follow-up), so it must be small and plain (numbers).
3. Fewer found than asked: still said plainly; the fit goes on when the user accepts it, the csv rows without a
   line get no point (not found), never a guessed one. A site that cannot be fitted is skipped as today.
4. The result says in words what was done ("30 of 32 lines used; left out: 1st and 32nd from the top (yours)").
   The placement score and the proof are computed on the used points only; say whether the chance level changes.
5. Tests on the simulated images: ROI larger than the grid by 1 and 2 lines on each side, by 2 gaps, a line left
   out in the middle by the user, a shift by one, fewer found than asked, a site shifted by a third of a pitch.
   Results with equal counts stay bit-identical to today's.
6. Hand-back: the exact arguments and result fields builder-ui will use, what builder-data must store, and the
   proposed lines for docs/spec/contracts.md (main edits the spec).

Wanted in the UI (a later run, after ml hands back): the found lines and gaps drawn on the image and on the
projections, used ones and left-out ones told apart; a click on a line or gap leaves it out or takes it back; shift
buttons; the picture and the counts sentence follow at once; the choice is kept for the csv and care area.

## G. A grid row or column that holds one value is left out (builder-data, then builder-ui; the owner, same day)

The owner: "If a row has only one value instead of every column having a value, it should be possible to filter it
out, without affecting the other operations."

This is the case `by_feature` cannot solve alone: the chosen feature itself has a value on a lone row (the FOV
average written at the site's centre: 601 values, a 31st row and a 21st column holding one point each).

Wanted in data: on the positions read for placing (`by_feature=` or `group=`), a row or column of the grid that
holds far fewer points than the others (one point where the others hold every column; state the rule exactly and
why it does not guess, e.g. a row with one point while the median row is full) is recognised. A keyword decides
(leave such rows and columns out: the default for the placing reads; keep them: on request), the frame's attrs say
what was left out ("1 position on a row of its own, between rows 14 and 15: left out") and ROW / COL are numbered
on what stays (0..29, 0..19). The same keyword on the paired reads so rows line up; stored refined points stay
readable (SRCROW). A grid that is sparse everywhere (no full row) leaves nothing out and says so. The Features tab,
the tables and the models are untouched: this is the placing reads' rule only.

Wanted in the UI (with the structure-group switch): the sentence of what was left out under the position plot, the
left-out point drawn faint, and a check box "Leave out rows / columns of one point" (on by default).

## H. Every table on the left side has a horizontal scroll bar (builder-ui; the owner, same day)

The owner: "The data tables on the left side all need a horizontal scroll bar." Real paths and names are longer
than the fixture's: the left panes cut them off ("C:\...k\live\fsw", "LOT10_W01 (guess fr").

Wanted: every list or table in a left pane of a tab (Registry: Sources; Image features and Images: Folders; the
others the same: list them all in the hand-back) gets a horizontal scroll bar under it, shown always (its room is
kept, so nothing moves when the content grows: D-55), and its columns are as wide as their longest content (measured
when the rows are set, off no thread: a font measure) so the bar has something to scroll; the pane's own width does
not change. Shift + wheel scrolls it. A test with a 180-character path. Captures at 1920x1080.

## I. The profiles are drawn too coarsely (builder-ui; the owner, same day)

The owner: "The profiles all look too rough, the small ones and the enlarged ones alike." What main sees in the
captures (W15-findings): one-pixel aliased canvas lines with stair steps, the small y profile a zigzag whose lines
cannot be told apart, no value axis on the small ones, peak marks that cannot be seen, in the Large view a bare
curve on white.

Wanted, for `ProfileView` on the page and in the Large view (one drawing code for both):
1. The curve antialiased: drawn into a Pillow image at 3x and reduced (as `semlab.plot`'s Pillow painter does;
   use it if it fits, do not copy it), line about 1.4 px, no stair steps. More samples than pixels: per screen
   pixel the minimum and maximum are drawn (an envelope), never every n-th sample; fewer samples than pixels: the
   points joined, no smoothing that moves a peak.
2. What the curve means is on it: a thin baseline and light grid lines at the value ticks; in the Large view value
   ticks with numbers and the position axis in image pixels; on the small ones the minimum and maximum value as two
   small numbers. The range outside the ROI is shaded light.
3. The marks can be seen: each found peak a small filled mark on the curve at its top (used: the accent colour;
   left out or not used: grey, hollow), the comb's ticks along the image side, the point in use a clear line across;
   the same colours as on the image.
4. It stays aligned with the image's rows and columns at every zoom and pan, and redraws within the page's budget
   (measure the redraw on a 2000-sample profile at the Large view's size; say the number). No layout change on the
   page (D-55); the small profiles keep their thickness.
5. Captures at 1920x1080 of the page and of the Large view (zoomed out and zoomed in on about five lines), put
   beside the W15-findings ones.

## J. What main saw in round 2's captures (builder-ui, with H and I)

1. The found lines over the image are too heavy: thick green lines hide the structures under them
   (`captures/W15-round2/lines_one_left_out.png`). Thin lines (1 px at 100 %, part transparent or drawn only as short
   ticks at the image's two edges plus a thin line), the three looks still told apart, and a check box "Lines" in a
   row that is there to hide them; a click still works where a line is.
2. The sentence "28 rows of the csv, 30 lines found ..." is red though it is no error now: the normal ink; red only
   when the user must act (fewer found than asked and not yet accepted).
3. A sentence longer than its two lines is cut with "...": its full text in a tooltip on the label (every sentence
   label of the Place page's right side).
4. The Place page's contrast slider is about 60 px wide: as wide as the corner cell allows (at least 110 px), the
   label under it.
5. Large view: the marks of the page on its projections (part E asked for them; only the curve is there).
6. Tests for what round 2 left untested: the "N runs fit equally" sentence, the say reaching the recipe job.

## Hand-back

For each part: the cause found (with the test that shows it), what changed, what is not proved. Captures viewed by
main before anything is accepted.

## K. Round 3's two faults the owner named, and the stall the check caught

The owner, after round 3: "the csv positions plot at the top right is squeezed far too small, and the green lines
are too many and too messy."

1. **The position plot.** Round 2 and 3 took its height for the picker rows (`captures/W15-round3/place_lines_shown.png`:
   it is about 110 px high and its points are a smudge). It is the one place where the user sees what the csv asks
   for, so it needs height: at least 300 px at 1920x1080 and at least a third of the right column. Find the room by
   moving what was put above it (the picker and the check box belong beside the ROI rows or in their own row that
   already exists), not by making the image smaller: the image area stays at least 1100 px wide. Say in the
   hand-back what moved and show it in a capture.
2. **The lines over the image.** Even thin, a line across the whole image for each of 28 rows and 20 columns, with
   the circles and points on top, hides the picture. Default: short ticks at the image's edges and the marks on the
   profiles only, no full-width lines; a "Lines" control turns the full lines on when the user wants to check them
   (keep the clicks working in both states, on the ticks and on the profiles). Three looks (used, left out, not
   used) stay told apart in both states. A capture of each state.
3. **The stall the integration check caught** (not the agent's own run): `tests.ui.test_app.StallUnderLoadTest.
   test_switching_tabs_while_jobs_run_keeps_the_tk_thread_free`, `ui.stall_demo_jobs.p99 = 110.3` against a 50 ms
   budget, and beyond median + 5 sd of its own 30 quiet readings (limit 102.7), so it is not the old W4-ui-stall
   noise. Find the cause before changing anything: the new drawing (`placeview._paint`, a Pillow picture at 3x) or
   the content-fitted trees of part H are the first suspects; measure, say which, and fix it so the check passes on
   a quiet machine. Do not raise the budget.

## L. The tables outside the left panes have no horizontal bar either (builder-ui)

The owner, looking at the Registry in the running app and pointing at the bottom right: "missing horizontal
scroll?". Part H was written as "every table in a left pane", so nine lists got the bar and these did not:

- Registry: the **Collections** table at the bottom (`registry.py` `self.colls`: Name, Members, A wafer is, Wafers,
  Dies; its Members column stretches, so a long member list is cut with no way to see it) and anything of the
  **TEM datasets** row below it that can be cut.
- The right-side trees of the Image features pages: the Place page's sites and positions trees, the Position
  features page's ROI tree.
- Any other table main or you find; list in the hand-back every table of the app and say for each whether it has
  the bar now, and why not where it has none.

Same rule as part H: the bar always shown (its room kept, nothing moves), columns as wide as their content, the
pane's own width unchanged, Shift and the wheel scrolls it. Captures at 1920x1080 of the Registry's Collections
table with a long member list and of one right-side tree.

The window the app opens at is NOT a fault: the owner was asked and answered that their screenshot's cut left and
bottom edges were their snipping tool's crop. Nothing to clamp, nothing to measure.

## M. The comb is the user's to set, and moving it must be instant (builder-ml, then builder-ui)

The owner, with the app open on the fsw sample (ROI x 107,42 to 1172,804; "30 of 30 lines used; 16 of 18 gaps used;
left out: 1st and 2nd from the left; 4 of 20 columns without a gap get no point; moved 2 ...", and in red "the csv
has 20 columns but the ROI's x profile shows 18 gaps: the comb is laid as it is, the columns without a gap are not
placed"):

- "After the ROI is drawn it still cannot be aligned to the csv. This is not good enough."
- "Why does moving it need another alignment?"
- "Is it not just plus or minus a number of rows or columns, plus moving the starting row / column, to line it up?"

The owner's model is the right one and the program must follow it. Three parts:

1. **A shift is instant (builder-ml, then builder-ui).** Today `act_shift` goes through `_say_changed` into
   `act_propose_lines`, so one arrow press runs the whole proposal over every site again. The comb is rigid: a shift
   by whole lines or gaps changes which found peak each csv row or column is matched to, nothing else. Offer a call
   that re-lays the comb on the peaks already read and returns the new placement and readings, without searching
   again and without reading an image; the page draws it at once. Say what it costs (measure on 90 sites).
2. **Rows and columns the ROI does not cover are placed by the grid, not dropped (builder-ml).** With 18 gaps for
   20 csv columns the comb's scale and offset are known, so every csv column's position is known; today 4 columns
   "get no point". Place them from the comb (the csv's own spacing), marked as placed by the grid and not measured,
   so the user sees which they are; the refinement treats them as it treats any position whose match fails and
   never invents a measured value. Keep `placed_all`, the counts sentence and the gate honest about the difference.
   Main decided this against the earlier "never a guessed point" rule, which was main's own wording: a position laid
   by the regular grid is not a guess, it is the placement, and the owner asked for it.
3. **The user sets the comb directly (builder-ml, then builder-ui).** Besides leaving single peaks out, the user
   says per axis: which found peak the first csv row / column sits on (the start), and how many are used. That is
   the owner's "plus or minus the count, plus move the start". It is stored with the say (builder-data has the four
   numbers already; add what is needed in the same place, same rules for dropping it).

## N. The lines on the image, and the Check picker (builder-ui)

- The owner: "remove the lines altogether". The edge ticks of round 4 are still too much on a real image (their
  capture: a dense green ladder down the right edge). Nothing is drawn over the image unless the user asks: the
  "Lines" control is off by default and covers the edge ticks too. Clicks keep working on the profiles, which is
  where the peaks are anyway; when the control is on, the image takes clicks as it does now.
- The owner, pointing at the "Check" picker: "what is this feature choice for?". It picks the csv feature whose
  values are scored to tell which way the csv's axes run against the image. The name says nothing: label it so it
  reads as what it does (for example "Direction by") with a tip saying how it is used and that the program picks
  it, and put the sentence that reports the score ("Told by the score against ...") where it is seen.

## O. The pixel readout shows the display value, not the file's (builder-ui)

The owner hovered over the image on the Place page and read "x 124, y 73 / value: 255", and asked whether that is a
scale error. It is not an alignment fault, but the readout is wrong to show it: both the Place page
(`placing.py` `self.img.set_image(d["display"])`) and the Images tab (`images.py`, the `stretch_job` result) give
`semlab/plot/imageview.py` the contrast-stretched 8-bit copy, so `_tip_text` reads 0 to 255 from the display, not
the file. Everything at or above the chosen upper percentile reads 255 and everything at or below the lower one
reads 0; on a 16-bit file the true value may be tens of thousands.

Wanted: the readout says the file's own value (the array both pages already hold: `d["arr"]`, `loaded["arr"]`),
with the display value after it so the stretch can still be judged - for example "x 124, y 73 / value 48712
(display 255)"; for an 8-bit file one number is enough. NaN and a pixel outside the array say so. It must not read
the array on the Tk thread if that is slow at 2000 x 2000 (one pixel is cheap, but say what you did). A test on a
16-bit array where the true value and the display value differ.
