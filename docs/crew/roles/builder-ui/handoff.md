## as of
- run 20261222-023336-9bd451 (written by the hook at the hand-back)
2026-12-22

## did
W15-ui-more-hscroll (finish): reran the check on the tree that holds builder-ml's 1d70504. At run start the suite (447 tests) had one failure, test_recipe test_3 (builder-ml's new skip words, "30 rows" became "placed by the grid"): the test's wording updated. No scroll-bar behaviour changed. At the end test_recipe's batch counts changed too (W04 shows 120 of 120 lines now, since builder-ml counts the 2 grid-placed lines as found): the test follows.

W15-ui-pixel-value (part O): the hover on the Place page, the Images viewer and the Large view reads the file's own value, then the display value: "x 124, y 73 / value 48712 (display 255)"; one number for 8-bit when equal; NaN says "value NaN, no number in the file (display 0)"; outside says "value: outside the file's array (W x H)". Tk thread: one array element read per hover (O(1)), the array is held by reference (`MarkedImage.set_values`), never copied or scanned; nothing is moved to a thread.

W15-ui-comb-and-lines (parts M and N):
- Nothing is drawn over the image unless "Lines" is on (default off); the edge ticks are gone; image clicks do nothing when off; clicks on the two profiles always work.
- "Check" picker is now "Direction by" with a tip; the score sentence (shortened) sits in the tip and beside the picker (row 7).
- The comb is wired to `relay_lines`: an arrow, the start, the count or a leave-out re-lays at once as a thread job (view "relay"; 0.05 to 0.25 s in ml); a direction change still searches (propose). With no fit/basis or a fit running it falls back to propose.
- Per axis: arrows, "start" and "n" (count) entries beside them; the arrow tips and the few-lines sentence say the start holds on every site and an arrow is relative to each site's own proposal, so the start is the one to use when fewer lines were found than the csv has rows.
- Grid-placed rows/columns are drawn dashed blue (status 3), apart from measured; the sentence counts them ("15 lines found, 15 by the grid"); the page goes on with `positioned_all`; refinement is given `measured` so grid places are not read.
- NOT STORED YET: start, start_row and count are kept in the page only (`self.say` has 10 keys, the workspace and recipes still carry 4: `semlab.data.rois.SAY_KEYS`, `recipe_jobs.SAY_KEYS`). Closing the page or reopening a csv from the store loses them (the page keeps them across `_lines_opened` of the same csv). Recipes do not carry them.
- Also fixed (pre-existing): `_show_side` short branch gave the csv view row weight 0 after a tall to short resize with the Lines pane open ("Too small" at 1280x775).

## checks
- `checks/builder-ui.py` final run: all tests passed except test_recipe test_3 (the count 118 -> 120 above), fixed afterwards and `tests.ui.test_recipe.RecipeBatchTest` (12 tests) re-run OK. desktop_scan, shadow_scan, groupby_scan: 0 findings. `[background]` 18011 polls, 0 violations. Not re-run in full after that one test edit.
- Tests that prove (tests/ui/test_comb_lines.py, new, 14 tests; test_round4, test_profile_draw, test_structure_group DrawTest, test_images test_3_viewer extended): the 16-bit value 48712 vs display 255, 8-bit one number, NaN, outside, colour; the Images view reads the file's number; nothing drawn when Lines is off and no ticks; clicks; the arrows relay with zero propose calls and a direction change still searches; the owner's 20 columns on 18 gaps are positioned_all with 2 grid columns in their own look; start -1, count 10/all, an invalid start message, the store keeps 4 keys; the few-lines sentence; room at 1920x1080 and 2048x1152 (plot 304 px and 376 px, >= 300; views >= 1100); 1280x775 controls whole and the csv view not "Too small".
- Looked at only (captures, 1920x1080, no home path visible), docs/crew/roles/builder-ui/captures/W15-round6/: place_lines_default_off_grid_case.png, place_lines_grid_and_measured.png, place_start_and_count.png, place_pixel_value_16bit.png, place_start_and_count_1280x775.png (the pane clips the direction row/Advanced at 1280x775 as before; same request height).
- Not proved: relay timing at 90 sites inside the UI; the Tk-thread cost of refilling a 90-row sites tree after a relay; the real owner images; the multi-site counts sentence is cut to one line (tip holds it whole); the plot is 304 px, 1 px less than before.
- Launches: test Apps only, background mode; no probe window; no process left.

## left
- builder-data: store start, start_row, count in `semlab.data.rois.SAY_KEYS`; `pj.stored_keys()` and `say_merged` pick them up on their own. Then `recipe_jobs.SAY_KEYS` (4 keys) and test_profile_draw's SAY_KEYS equality need the new keys.
- Proposed lines for docs/spec/ui.md: nothing is drawn over the image unless "Lines" is on (profiles always clickable); grid-placed lines and gaps are dashed blue, measured ones solid; the arrows, start and count re-lay the comb at once, a change of direction searches again; an arrow is relative to each site's own proposal, the start holds on every site; the picker "Direction by" with its tip beside the score sentence; the pixel readout is "value <file> (display <shown>)", one array read per hover; the counts sentence says "N by the grid"; the page goes on with positioned_all.

## Discovered
- semlab/ui/widgets/placeview.py: `GRID_STATUS`, `FOUND_LOOK[3]`, `pixel_text`, `MarkedImage.set_values/values`; images.py `_restretch.done` and largeview.py `sync` call `set_values`.
- semlab/ui/tabs/placing_found.py: `_build_shift` (arrows, start, n entries), `act_set_start`, `act_set_count`, `_say_changed`, `act_relay_lines`, `_relayed`, `_hand_shown`.
- semlab/ui/placing_jobs.py: say helpers (`empty_say`, `clean_say`, `stored_keys`, `say_merged`, `say_start`, `say_counted`), `relay_job`, `refine_build_job(..., measured)`, `counts_words` (positioned_all, "by the grid").
- semlab/ui/tabs/placing_lines.py: `_check_tip`, `_few_lines_words` (second line of cols_label); theme.py styles Tight.TLabel and Compact.TCombobox.
- tests/ui/test_comb_lines.py (PixelReadoutTest, CombTest on OwnerApp).

## Requests
- to builder-data: store start, start_row and count with the csv's ROIs (SAY_KEYS) => done when: the page's 10-key say survives closing and reopening the csv, and `recipe_jobs.SAY_KEYS` carries them

## Lessons
- Adding two controls to the lines pane left the csv plot 3 px under 300 => rule: measure row heights and request widths with a temporary probe before adding a control to the side column, and take room from a free line, not new height.
- A sentence added to a fixed-line CutLabel broke the "cut" tests of three labels in turn => rule: put new words in a line that has room (cols_label's second line) and run test_lines_rest after each wording change.
- A heredoc or python script holding a backslash is refused by the hook => rule: use the Edit tool for such changes.
