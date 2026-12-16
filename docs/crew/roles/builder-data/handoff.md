## as of
- run 20261216-223036-2840e2 (written by the hook at the hand-back)
- 2026-12-16 (the hook writes the run id at hand-back)

## did
- **W8-data-placement (D-50 part A2, `docs/briefs/W8-image-positions.md`).** All six parts are done, and `checks/builder-data.py` passes.
- **.1 (done): the placement is stored, read and cleared, with a per-site offset. Schema 10.**
  - There are two new tables, made by CREATE TABLE IF NOT EXISTS (an older workspace gains them on open).
    - `placement` is keyed by (dataset_id, carearea). It holds scale_x and scale_y (pixels per csv unit), rotation (degrees), flip ('none', 'x' or 'y'), offset_x and offset_y, set_by and set_at.
    - `placement_site` is keyed by (dataset_id, carearea, site). It holds offset_x and offset_y, set_by and set_at.
  - The calls are `set_placement`, `placement`, `placements`, `clear_placement` (this also clears the sites' own offsets), `set_site_offset` (it needs a stored placement), `clear_site_offset` and `site_offsets`.
  - `placed_site(dataset_id, site, ...)` returns `site_positions` plus the columns `image_x` and `image_y`.
  - The arithmetic is in the new module `semlab/data/placement.py`, as plain functions with no workspace: `place`, `unplace`, `site_centre`, `placement_matrix` and `Placement.matrix()`.
    - pixel = A (p - c) + image centre + offset + site offset, where A = turn @ flip @ [[sx, 0], [0, -sy]]. This is the same formula as the truth's.
  - **Reference point:** c is the middle of the extent of the site's positions in that care area, which is the truth's point. It does not move when an inner position is missing; it does move when an outer row is missing (see `## left`).
  - **Offset:** measured from the image centre ((W-1)/2, (H-1)/2), so the proposal's offset is (0, 0).
- **.2 (done): scale candidates with their reasons, and the two-point fit.**
  - `scale_candidates(positions, image_size, pixel_size=, nm_per_px=, unit=)` returns a `ScaleProposal`:
    - `candidates`: the kept ones, likeliest first, meaning the one that fills the image most.
    - `dropped`: each with a `why`.
    - Each `ScaleCandidate` carries its unit, nm_per_px, pixel_source, its placement (offset 0), extent_px, pitch_px, fits, too_fine and words, for example "csv in um, 1 nm per pixel (the FEI tag): positions 27.85 nm apart = 27.85 px; the site spans 112.2 x 112.4 px of the 224 x 224 image".
  - **"fits" means extent plus one pitch fits inside the image, either way round.**
    - Without the pitch margin, LOT05_W01's LE1000 site (224 px at 0.5 nm on a 224 px image) would be kept. The truth drops it because it uses the wafer's larger extent.
    - The pitch is the median nearest-neighbour distance of the positions. too_fine means a pitch under 2 px.
  - `Workspace.propose_scales(dataset_id, site, carearea=None, image=None, nm_per_px=None, unit=None)` reads the site's files in the csv's folders. It takes the first file whose tags give a pixel size (else the first file), reads the header for the size, and reads no pixels. It stores nothing.
  - `fit_two_points(positions, pixels, image_size, centre, flip, site_offset=None)` returns a Placement with one scale, any angle (snapped to a multiple of 90 within `SNAP_DEG` 1e-3 degrees) and the offset.
- **.3 (done): sumExternal, a derived channel that is cached.**
  - `read_channel(site, channel, dataset_id= | folder=, crop_bottom=0)` reads a file channel (through `load_image_array`) and sumExternal with one call.
  - sumExternal is computed on the first read with `images.mean_of_images`.
    - It is kept as `cache/derived/<sha1>.npy`. The key holds the channel, `images.DERIVED_VERSION` "1", and each of the four files' path, size and mtime_ns. The file is written to a temp file, then os.replace.
  - **dtype: float32, in the files' own gray units (0..255 or 0..65535), the same as a file channel.** The mean of four integers is a multiple of 0.25 below 2^16. float32 holds that exactly, for 16-bit too. Rounding back to uint8 or uint16 would lose the quarters.
  - Files of mixed size or pixel mode raise a DataError.
  - `image_channels(dataset_id= | folder=)` lists the file channels in D-15 order, then `sumExternal`.
  - `site_channels(site, ...)` gives columns channel, path, derived, available, cached, missing and note. A site that lacks a Topography image has available False, and `missing` and the note name the channel ("lacks topo3").
  - `build_sum_external(...)` precomputes the mean for every site, as a job.
  - `SUM_EXTERNAL_OF` is built from the built-in SE pattern's `topo{k}`, so semlab/data still spells no channel name (`test_names.NothingNamesAChannelTest`).
- **.4 (done): contract words and calls.** They are under `## Requests`.
- **.5 (done): a typed pixel size with a chosen unit gives exactly one scale.** It is kept even when it does not fit, and its words then say why.
- **.6 (done): the folder proposal defect is fixed.**
  - The cause: `_reguess_folders` only guessed folders that had 'none'. A guess made from the wafer alone, while only LOT05 was known, stayed.
  - It now guesses a 'path' folder again when its stored lot is not part of its path, and the guess made now differs. That guess may also be none, when the wafer is now ambiguous.
  - It skips a folder whose path names both the lot and the wafer, and a folder whose image names give the lot and wafer through a pattern.
  - `tests.e2e.test_placed_fixture...test_folders_proposed_their_csv` is now an unexpected success.

## checks
- `.venv/Scripts/python.exe checks/builder-data.py` (Python 3.8.20, pandas 2.0.3, numpy 1.24.4, Pillow 10.4.0): exit 0, `OK (builder-data)`, "Ran 375 tests in 394.255s" against the 540 s limit.
  - The machine was loaded while it ran (builder-ui's runs; baseline CPU 40-80 %). The last run took 303 s.
  - All six cache versions are unchanged, and the groupby scan has 0 findings.
  - Log: `<scratch>/check.log`.
- `tests.data.test_placement`: 15 tests OK, under .venv (3.9 s) and under py -3.12 (4.2 s). Numbers on qa's `placed`:
  - `[W8 place]` 780 positions: the worst |place - truth positions_px| is 0.00005 px against the 0.01 bar, and `unplace(place)` returns the positions exactly.
  - `[W8 two points]` from two corners and their truth pixels: the worst |A - truth| / scale is 4.47e-07 against the 1e-6 bar, and the worst offset is 0.00005 px. Rotation and flip equal the truth's.
  - `[W8 placed_site]` (stored placement plus site offsets, through the Workspace) 780 positions: the worst is 0.00005 px. Rows are the truth's SRCROW. LOT06_W02 without a care area raises DataError.
  - **Scale candidates:** with no tag, every site gets the truth's set (1, 2, 2, 1), with the true one first. A tagged file gives the true scale alone (FEI, Zeiss odd sites, ImageJ). Typed plus chosen gives one.
  - `[W8 sumExternal]` 28 sites, each equal to the float64 mean of its four files pixel for pixel (8-bit and 16-bit). First reads took 0.34 s; a warm build of 8 sites took 0.04 s.
- `tests.e2e.test_placed_fixture` (run, not edited): 14 tests, and the only non-pass is the unexpected success of `test_folders_proposed_their_csv`, which is the done-when.
- Touched modules together, under .venv (placement, image_link, store, channel_case, csv_label, main_feature, names, wafer_by, collections, images): 116 tests before the channel-name fix, with 1 failure (test_names' grep), fixed, then the check above.
- **Old workspace:** `OldWorkspaceTest.test_schema_9_opens` drops both tables and sets the version to '9'. On reopen the version is '10' and `placements()` is empty.
- No old cache layout changed, so no warm-over-old proof was needed. The derived folder is new, and its key holds `DERIVED_VERSION`.

## left
- **The reference point moves when a site lacks a whole outer row or column of positions.** It is the middle of the extent. The fixture always has full grids. A grid-anchored centre would need the group's grid; not built.
- **A csv of several wafers** can repeat a site number across wafers. Site offsets are keyed by (csv, care area, site), and `read_channel(dataset_id=)` then refuses two files of one channel ("name the folder").
- **The nearest-neighbour pitch reads slightly low under jitter.** It gives 27.85 against 28 nm on `placed`. It is only used for the words, the fit margin and too_fine.
- **The two-point fit takes one scale (scale_x = scale_y).** A non-square pixel from a tag reaches only the candidates.

## Discovered
- semlab/data/placement.py (new): Placement, placement_matrix, positions_xy, site_centre, image_centre, place, unplace, ScaleCandidate, ScaleProposal, position_pitch, scale_candidates, fit_two_points, and the constants FLIPS, NM_PER_UNIT, DEFAULT_NM_PER_PX, MIN_PITCH_PX and SNAP_DEG.
- semlab/data/images.py, placed before `thumbnail_key`: SUM_EXTERNAL, SUM_EXTERNAL_OF, DERIVED_CHANNELS, DERIVED_VERSION, channel_order, derived_key and mean_of_images.
- semlab/data/store.py:
  - The constants PLACEMENT_TABLE, PLACEMENT_SITE_TABLE, DERIVED_FOLDER and PLACED_COLUMNS, placed after LISTED_SITES. SCHEMA_VERSION is "10".
  - `_reguess_folders` is rewritten.
  - After `_site_book`: `_csv_carearea`, `_site_carearea`, the placement calls, `_site_offset`, `placed_site`, `_image_size`, `propose_scales`, `_site_files`, `image_channels`, `site_channels`, `_sum_external_files`, `_derived_path`, `_sum_external`, `read_channel` and `build_sum_external`.
- semlab/data/__init__.py exports the placement module and SUM_EXTERNAL, SUM_EXTERNAL_OF, channel_order and mean_of_images.
- tests/data/test_placement.py is new. The schema literal "9" became "10" in 8 test files.
- On Windows, Pillow memory-maps an uncompressed tiff, and the map lives as long as the Image object. A test that writes over a file it has read must `del` the image first.

## Requests
- to main: contracts 1.7 and 1.8 lack D-50 step 2 => done when: contracts.md 1.7 lists `semlab.data.placement` (`Placement` with its fields and `matrix()`; `place`, `unplace`, `site_centre`, `image_centre`, `placement_matrix`; the formula pixel = A (p - c) + image centre + offset + site offset with A = turn @ flip @ [[sx,0],[0,-sy]], c the middle of the extent of the site's positions in its care area; `scale_candidates` -> ScaleProposal/ScaleCandidate with the fit rule "extent plus one pitch inside the image either way round" and too_fine under 2 px; `fit_two_points`), `SUM_EXTERNAL`, `channel_order`, `mean_of_images` (float32, file gray units); and 1.8 lists schema 10's `placement` and `placement_site` tables, `set_placement`/`placement`/`placements`/`clear_placement`, `set_site_offset`/`clear_site_offset`/`site_offsets`, `placed_site` (columns image_x, image_y; attrs placement, site_offset, centre, image_size), `propose_scales`, `image_channels`, `site_channels`, `read_channel`, `build_sum_external`, cache/derived keyed by the four files' path, size, mtime and DERIVED_VERSION, and that `_reguess_folders` guesses a wafer-only guess again.
- to builder-ui: the viewer's calls as built (semlab/data/store.py and placement.py docstrings) => done when: the viewer lists channels with `ws.image_channels(dataset_id=)` (sumExternal last), reads every channel with `ws.read_channel(site, channel, dataset_id=, crop_bottom=)` in a job (a first sumExternal reads four files; `site_channels` says `cached` and what is `missing`), offers `ws.propose_scales(did, site, carearea, nm_per_px=, unit=)` (candidates' `words`, `placement`), draws markers from `placement.place(pos, placement, image.size, site_centre(pos), site_offset)` on the unsaved placement while dragging, fits two points with `fit_two_points`, and stores with `set_placement(did, carearea, placement)` and `set_site_offset(did, site, (dx, dy))`.
- to builder-ml: the placement score's calls as built => done when: the score reads a channel of a site as an array with `ws.read_channel(site, channel, dataset_id=)` (float32, file gray units; sumExternal included), the positions and their pixels with `ws.placed_site(did, site, carearea=, features=[...], placement=<candidate or stored>)` (or `site_positions` + `placement.place(pos, placement, image_size, site_centre(pos), site_offset)` for the offset map's shifted placements, with `centre` the whole site's), and the stored placements with `ws.placement(did, carearea)` and `ws.site_offsets(did, carearea)`.

## Lessons
- `NothingNamesAChannelTest` greps semlab/data for channel literals, and D-50 answer 4 names the four Topography channels. My first `SUM_EXTERNAL_OF` failed the grep, and that showed only in the module batch => rule: when a decision names a channel or feature, derive its names from the built-in pattern or constant that owns them, and run test_names with the first module batch.
- A test that wrote over a tiff it had just read failed with Errno 22 on Windows, because Pillow maps uncompressed tiffs and the map lives with the Image object => rule: in tests and code that write a file they read with Pillow, drop the Image object (`del`) before the write.
