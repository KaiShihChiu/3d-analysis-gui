## as of
- run 20261215-063243-f341f1 (written by the hook at the hand-back)
- 2026-12-15 (the hook writes the run id at hand-back)
## did
- W3-data-channel-case (D-37: an image channel name is one name whatever its case): **done**. Tests are in `tests/data/test_channel_case.py`.
- **The rule as built.** A name equal, case ignored, to a built-in name (`internal`, `topo<N>`: `topo0`, `topo1`, ..., no leading zero) is spelled as the built-in. When the pattern names no detector, the name also takes the built-in's detector: `topo<N>` is SE, `internal` is BSE. A pattern's own detector is kept. Any other name keeps the first spelling registered.
- **Where the fold happens.** Every reader gets one spelling and does not fold again itself.
  - `images._apply` (used by `parse_image_name` and `preview_image_patterns`) folds a built-in name always.
    - Other names fold through `_ChannelSpelling`. It is seeded with the registered spellings (new optional keyword `channels=()`), then with the patterns' fixed channel names (no `{k}`) in pattern order.
    - The preview then registers names in path order as it meets them.
  - The pattern's channel name: a fixed `TOPO1` or `Internal` gives `topo1` or `internal` through the same `_apply`.
  - The store:
    - `scan_source` and `save_image_patterns` pass `Workspace._image_channels()` to the parser: the spellings in the image table, the lowest image id first.
    - Both then end their write with `_fold_image_channels(con)`. It replaces a second spelling in the image table by the first, and fills the detector on rows folded to a built-in name.
    - `images(channel=...)` filters with `COLLATE NOCASE`.
  - The detector mapping: see above. A `TOPO1` row stored with `''` becomes `topo1` / `SE`.
- **Public names and shapes.**
  - New: `semlab.data.fold_channel(name, first=())`.
  - New optional keyword `channels=()` on `parse_image_name` and `preview_image_patterns`.
  - No return shape changed. The values changed:
    - `ImageName.channel` / `detector`: `S012_INT` with pattern `("S{site}_INT", "internal")` now gives detector `BSE`, not `''`.
    - `{channel}` captures of `TOPO1` give `topo1`.
- **A workspace that already holds both spellings.** No folder is walked again:
  - A "Save" of Image names re-reads every registered row and folds it (`n_changed` counts the folded rows).
  - A rescan folds the rows of unchanged files too, through the closing `_fold_image_channels`, with `n_new`/`n_changed` 0.
  - Until one of the two runs, `images()` still shows both spellings. Opening the workspace does not write.
  - `SCHEMA_VERSION` stays "5": no table or CHECK changed, only values.
- **An image feature set extracted before** (builder-ml's store, not touched) keeps its `IMG_TOPO1_*` columns. A new extraction names them `IMG_topo1_*`. So a model trained on the old set finds no `IMG_TOPO1_*` column in a new set, and the user must extract again and train again. Request below.
- **What is NOT folded:**
  - `INT` is not `internal`. It is another word: the user names it with the pattern `S{site}_INT` and Channel name `internal`.
  - `Tilt` and `Tilts` stay two channels.
  - `TOPO01` is not `topo1` (not equal without case). It stays its own name.
- **Old asserts fixed (R-6):** `tests/data/test_names.py` `test_renamed_names` (detector `BSE`) and `test_suggest` (`topo%d`). I grepped all of tests/: `tests/ui/test_images.py:380` already compares `.upper()`, and its `channel_labels` test (591) is builder-ui's helper with literal input, so it is not affected.
- **Proposed text for contracts 1.7** (main puts it in): "A channel name is one name whatever its case (D-37). A name equal, case ignored, to a built-in name (`internal`, `topo<N>`) is spelled as the built-in and, when its pattern names no detector, takes the built-in's detector (`topo<N>` SE, `internal` BSE). Any other name keeps the first spelling registered in the workspace (the image table's earliest row, then the project patterns' channel names in order, then files in walk order). `parse_image_name(..., channels=())` and `preview_image_patterns(..., channels=())` take the registered spellings first; `fold_channel(name, first=())` gives the one spelling of a name. A scan and a Save of the patterns bring rows already stored in two spellings to one without walking a folder; `images(channel=)` ignores case. Words that differ by more than case are different channels: `INT` is not `internal` (name it in the pattern's Channel name)."
## checks
- `py -3.12 -I checks\builder-data.py`: "Ran 256 tests in 57.558s", "OK", "[background] 930 window poll(s), 0 violation(s)", "OK (builder-data)", "OK cache fields unchanged (LOADER_VERSION '6')", "OK groupby scan: 13 file(s), 0 finding(s)".
- `.venv\Scripts\python.exe -B -m unittest discover -s tests/data -t .`: "Ran 256 tests in 59.364s", "OK".
- `.venv` test_channel_case + test_names + test_images + test_store: "Ran 44 tests", OK. "[names] save_image_patterns on 5000 registered image files: 0.116 s (budget 1 s)".
- Not run: tests/ui and tests/e2e (they may open windows; builder-ui is working there).
## left
- An old workspace shows both spellings until its first rescan or Save. Folding on open would need a write at open; not built.
- `COLLATE NOCASE` folds ASCII only. A non-ASCII project word in two cases is folded in Python by `.lower()` but not matched by the filter.
- Open from earlier runs:
  - The D-35 design-vs-holes decision (Request to main).
  - builder-ui's resolve_spec/place_label request (E-140).
  - The collection-only groups of a member file (E-155).
## Discovered
- semlab/data/images.py:
  - `_BUILTIN_CHANNEL`, `_builtin_channel`, `_ChannelSpelling`, `fold_channel`, `_fixed_channels` (after DEFAULT_IMAGE_PATTERNS).
  - `_apply(..., spell)` folds the channel and fills the detector.
- semlab/data/store.py:
  - `Workspace._image_channels`, `_fold_image_channels` (before `_classify`).
  - `_classify(..., channels)`.
  - The fold at the end of `scan_source` and `save_image_patterns`.
- tests/data/test_channel_case.py: `FoldTest`, `WorkspaceFoldTest` (both spellings planted by raw sqlite, then Save and rescan).
## Requests
- to main: contracts 1.7 needs the D-37 sentences in this handoff's `## did` ("Proposed text for contracts 1.7"), plus `fold_channel` and the `channels=()` keyword in the API list => done when: contracts.md says the same
- to qa: D-37 needs an acceptance line under F4 / B11: "renamed images `S012_TOPO2.tif` with the pattern `S{site}_{channel}` beside built-in `Topography2_Site_12` files give one channel `topo2` (SE) holding both folders' sites; the Image names preview counts it as one channel; image feature columns are `IMG_topo2_*` for both folders; `S001_INT.tif` stays channel `INT` unless the pattern names it `internal`" => done when: acceptance.md holds the line and an e2e test checks it on tools/synth/renamed.py output
- to builder-ml: an image feature set saved before D-37 may hold `IMG_TOPO1_*` columns, while a new extraction gives `IMG_topo1_*`. A model trained on one then finds no columns in the other => done when: loading or predicting with such a set either matches IMG_ columns case-insensitively, or says "this image feature set was extracted before channel names were unified (D-37): extract it again"
- to builder-ui: the Images tab may keep a stored `images.channel` setting `TOPO1`. `images(channel=)` now ignores case, but the channel list holds only `topo1`. Also, `channel_labels` no longer needs to tell `SE 1 (topo1)` from `SE 1 (TOPO1)` for data from semlab.data; the optional `channels=` keyword of `preview_image_patterns` takes the workspace's spellings (`ws.images()["channel"].unique()`) so the preview matches what Save stores => done when: the tab folds a stored setting with `fold_channel` and the preview passes `channels=`
## Lessons
- The new rule changed two old asserts (detector `''` and `TOPO%d` in test_names) that I found by grepping tests/ before running => rule: when a value rule changes (not a column), grep tests/ for literal values of the old rule too, not only names
