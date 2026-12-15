# builder-data W2f-data-names: Read csv files and images whose names differ from the defaults

Your W2d run was integrated and passed; its departures are accepted into `docs/spec/contracts.md`
section 1.6 ("Accepted as built", W2d-data-levels). Your compaction summary is on file.

The owner asked (decision D-15, in your brief): if a feature name, or an image file name, is not like
the present defaults, what must be changed so that everything downstream still works? The answer is
that nothing downstream may depend on a name, and that what differs is told to the program once, for
the project, in the GUI.

Read first: `docs/spec/contracts.md` section 1.2, the block **Names that differ from the defaults**
(`NameMap`, `names=` on `detect_roles`, `sniff_csv`, `load_sem_csv`; `rename_features`,
`preview_names`; `SemTable.source_names`); section 1.7, **Image names that differ from the defaults**
(`ImagePattern`, `DEFAULT_IMAGE_PATTERNS`, `IMAGE_EXTENSIONS`, `parse_image_name(..., patterns,
folder)`, `check_image_pattern`, `suggest_image_pattern`, `preview_image_patterns`; `ImageName.lot`,
`.wafer`, free `channel`); section 1.8 (`name_map`, `save_name_map`, `image_patterns`,
`save_image_patterns`, `set_file_kind`, the kind `image_unmatched`); `docs/spec/data-formats.md`,
the awkward case `renamed/`; `docs/spec/acceptance.md` B9, B10, B11.

## Items

1. **`NameMap` for key columns.** Aliases per role in `detect_roles` and `sniff_csv`; a csv whose
   four required roles are found through aliases is `sem_csv`. `set_file_kind` lets the user's word
   override the scan's class, with roles. Tests: the renamed csv is `other_csv` with no map and
   `sem_csv` with it; a second file with the same headers is recognised by the scan alone.
2. **`NameMap` for features.** Rules, then exact aliases, at load: `SemTable.features` and the frame
   carry the project names, `source_names` keeps the file's. A collision raises `SemCsvError` naming
   both columns; a bad regular expression raises `DataError` naming the rule. `rename_features` and
   `preview_names` without loading the file. The table cache key takes the map's hash. Tests: with
   the map, the renamed csv gives a frame equal to the standard one (same feature names, same values,
   same location group keys), so `resolve_alignments` gives origin `project` and `build_model_table`
   the same rows; without it the names differ and nothing else breaks.
3. **Image patterns.** Templates and regular expressions as the contract says, the project's before
   the defaults, the whole name matched, case ignored, the extensions of `IMAGE_EXTENSIONS`;
   `{lot}` and `{wafer}` read from the folder path when the template has `/`. `check_image_pattern`
   says why a template cannot be used (no `{site}`, an unknown placeholder, a bad expression).
   `suggest_image_pattern` from one example. `preview_image_patterns` over a list of paths. Tests on
   the names of `data-formats.md` (`S012_INT.tif`, `S012_TOPO2.tif`, `LOT01/W01/img_0012.png`), on
   the built-in names (unchanged behaviour with `patterns=None`), and on names that must not match.
4. **The workspace.** `name_map`, `save_name_map` (the datasets it changes are marked for reload),
   `image_patterns`, `save_image_patterns` (re-reads the names of registered and `image_unmatched`
   files, walks no folder), the scan using both, unmatched image files kept. A workspace made before
   this change opens and behaves as before. Time `save_image_patterns` on 5,000 registered image
   files and print it (under 1 s).
5. **Nothing downstream names a channel or a feature.** Grep `semlab/data` for the literal channel
   names and for any feature name, and remove a dependence if you find one; say what you found.

## Not yours

The dialogs (builder-ui), the generated files under `tools/synth/` (qa; build your own small cases in
`tests/data/synth.py`), and `semlab.ml` (it names image feature columns from the channel it is given).

## Done when

- `checks/builder-data.py` passes with the new tests, inside its 300 s limit.
- The handoff lists every public name added or changed with its signature, and says plainly where you
  departed from `contracts.md` and why.
