# W3-ui-tabs-d (builder-ui): the Images tab

The owner's second goal is "unsupervised feature extraction from images". Below the window it is
built and tested (`semlab/data/images.py`, `semlab/ml/imgfeat.py`, `semlab/plot/imageview.py`, the
workspace's image tables and `save_image_features`). In the window the fifth tab is still the
placeholder (`TAB_SPECS` has `module=None` for `images`) and the Model tab cannot take an image
feature set. This run builds the tab whole: ui.md section 7, contracts 1.7 (images), 2.4 (image
features), 3.3 (`ImageView`), acceptance F1 to F4 and B11, B11a.

What comes after this run, so you need not fit it in: W3-ui-tabs-e (the csv **Names...** dialog, View >
Plot size and Interface size with E-66, the stall test with three jobs, the walk of all seven tabs).

## First: small things main saw in your walk5 (W3-ui-experiments)

1. **Two numbers called "coefficient" for one feature.** The bars of the Result page and of the
   Experiments Features page read 3.37 / 1.14 / 0.624 under the title "Selected features
   (coefficient; share of folds)", and the Models formula reads 2.478 / 0.847 / 1.524 for the same
   model. The bars are `coef_std` (per one standard deviation of the feature), the formula is
   `coef`. Name the bars for what they are in the title, and let the hover and the Features table
   give both. The same fault as the two "R2 here": one word, two quantities.
2. **The exported JSON is not JSON.** `experiment_1_....json` of your walk holds `"spread": NaN` and
   `"outside": NaN` (under `cross`). A strict reader refuses the file. Write `null` for every
   non-finite number, wherever it sits, and let a test read each exported file with
   `json.loads(text, parse_constant=<raise>)`.
3. **Folds table**: the headers are the frame's column names (`n_train`, `n_test_dies`, `rmse`,
   `train_rmse`) and "pruned" is cut at 2048x1100 while the table has free width in the middle.
   Headers in words, and the four D-34 columns in view at 2048 without a scroll.
4. **Model tab at 1280x775, LODO**: the parity plot is about 100 px wide beside a legend of 21 dies.
   When the legend would leave the plot under 200 px, the legend folds to one line ("21 dies, one
   colour each") and the plot takes the width; hover still names the die.

## Then: the tab. Build in this order, each whole before the next

1. **The tab and its Folders card.** The image folders of the workspace with lot, wafer and count; a
   guessed wafer in italics; Lot, Wafer, **Set** for the selected folders (several at once); the
   context's wafer selected when it has a folder; the empty states of ui.md 7, word for word. Every
   section is a Card (D-24). The tab is built when first shown and reads the store in a job.
2. **Thumbnails.** A virtualised grid: only the cells on screen exist. Thumbnails come from the
   process pool (`make_thumbnail`, the workspace's cache folder), the visible cells first, a neutral
   placeholder until one arrives, and a scroll never waits: the request for cells that left the
   screen is dropped or passed over. The channel filter is built from the channels the registered
   images have (D-15: **BSE** for `Internal`, **SE 1**... for `Topography<N>`, the file's word in the
   tooltip, then the project's own; over seven a drop-down). The Size slider re-lays the grid
   without re-reading files that are cached at that size. A cell shows the site number; a failed
   image shows a mark and its reason on hover, and stops nothing.
   - A `PhotoImage` is made on the Tk thread only, a few per `after` slice (the stall budget), and a
     reference is kept only for cells on screen plus a bounded recent set: 20,000 images must not
     hold 20,000 photos.
3. **Viewer.** The selected site at full resolution in `ImageView`, loaded in a thread job (a newer
   selection replaces a pending load: no queue of stale images), Fit and 1:1, wheel zoom and drag,
   the two-ended contrast slider (percentiles; the stretch is recomputed off the Tk thread or on a
   reduced copy when the image is large, say which), the channel switch of that site, Left and
   Right to the neighbouring site, and the line of what the csv knows: die in the owner's form
   (D-23), the current feature's value, TEM when the die is aligned, or "No SEM row for site 12 of
   LOT01 W03" when the csv has none.
4. **Extract.** Statistics and texture, PCA with its component count, channels, Crop bottom, Name.
   A process map with progress and Cancel that returns at once, then `save_image_features`. The
   result line: images, columns, failed (with a "Show" that lists them and the reason). The PC1
   against PC2 scatter: hover shows the thumbnail, click opens the image in the viewer. A name
   already used asks: replace or keep both. Saved sets are listed with their date, counts and
   settings; Delete asks once and names the experiments that used the set.
5. **Image names...** (ui.md section 3, "Image names..."; the same dialog opens from the Registry's
   button, which today is only a sentence): the project's patterns above the built-in ones, the
   unmatched files with their count, **Add from an example** (`suggest_image_pattern`,
   `check_image_pattern`, `preview_image_patterns`: "matches 310 of 320; 10 unmatched", per channel
   the count of sites, the reason when a template cannot be used), Save re-reads the registered
   names in a job with no folder walked again.
6. **Image features in the Model tab.** A saved set can be ticked beside the SEM features: its
   columns enter the pool as `IMG_<channel>_<feature>` with "Enters as: one value per site", join by
   lot, wafer and site (`site_feature_table`, `join_site_features`), and follow every rule the SEM
   features do (care area, the main feature kept, auto selection, the record: the run's Data page
   names the set and its settings; Load settings restores the tick or names the set that is gone).
   The readiness list says how many training dies have images and what happens to the others.
   Predict on a csv whose sites have no images of that set: the rows are refused with the count and
   the reason, never filled silently.
7. Remembered per workspace: the channel filter, the thumbnail size, the extraction settings, the
   selected folder.

## Evidence

- Tests in `tests/ui` (a new `test_images.py`) for each of 1 to 6, on the `small` and `real`
  fixtures and on qa's `renamed/images` for 5 (qa's `tools/synth/renamed.py`; generate into scratch,
  do not touch `sample_data`). Include:
  - F1 in the window: a second pass over the thumbnails creates no file;
  - `broken.tiff` and `Internal_Site_x_.tiff` of `sample_data/awkward` are shown as failed or
    unmatched and stop nothing;
  - scrolling the grid over 20,000 registered names (rows written straight into a scratch
    workspace; the files need not exist: the placeholder path) with no Tk gap over 50 ms and a
    bounded photo count: say the count;
  - Extract cancelled halfway leaves no feature set and no half-written file;
  - a model run with an image set ticked finishes and is reopened from the record with the set
    named (F3), and the same on the renamed images (F4).
- The walk, cloaked, at 1280x775 and 2048x1100, on `sample_data`: folders, thumbnails per channel,
  the viewer at Fit and 1:1 with the contrast moved, Extract of the BSE images, the PC plot with a
  hover, Image names on the renamed files, the Model tab with the set ticked and its Result.
  Expected numbers written before the walk (images per folder, columns of the set, failed count).
- Numbers for ui.md section 9 that this tab owns: first thumbnails on screen after the tab is first
  shown, the longest Tk gap while 250 thumbnails are made and while Extract runs, the viewer's load
  of one image. Under load say so; qa times them again on a quiet machine.

## Limits

- No visible window, nothing in the foreground (D-18). The owner's display is 2048x1152 at 125 %;
  no chart or image area may read "Too small" at 1280x775 (your rule R-49).
- Only tkinter, Pillow, numpy and the standard library in the window; images are read through
  `semlab.data.images`, never opened on the Tk thread.
- A request to another role goes in Requests with its done-when; do not edit `semlab/data`,
  `semlab/ml` or `semlab/plot`.
- Before a scripted or multi-place edit: copy the file to scratch.
- Results from `.venv` (Python 3.8.20, pandas 2.0.3).
- `py -3.12 -I checks\builder-ui.py` ends OK with every scan OK.
- If context runs short: 1 to 4 whole, then 6, then 5; name what is left.
