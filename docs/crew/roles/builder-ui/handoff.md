## as of
- run 20261218-065618-a2f19f (written by the hook at the hand-back)
- 2026-12-18

## did
- W11-ui-split (D-59): the Images tab is split. Images (viewer, Feature sets, Extract) stays; the new main tab "Image features" (after Images, Ctrl+5; eight tabs, Ctrl+1..8) holds Place, Refine, Proof and Position features behind one step bar (`widgets/stepbar.py` `StepBar`). A step not yet open is disabled with its reason as tooltip (Refine and Proof: "Store a placement first ..."; Position features: "Accept a placement proof first ..."). The folder list is one `FolderPane` (`tabs/folderpane.py`) on both tabs, the same selection (bus event "folders"). Tabs stay lazy. No empty "Recipe and batch" step; a step is one more entry in `imgfeat.STEPS` (+ a page) to add.
- Place pane: one step's controls at a time (`Place.step()`, `act_goto`, `step_states`, `summaries`); a finished step is one clickable line above (`side_sum`, two fixed lines, `view_seg` Controls | csv plot only in a short window). In the Lines kind the grid rows are hidden; "Adjust by hand" brings them back.
- One of each: Flip in Lines only the csv y/x Same|Opposite; Bright/Dark one pair per projection (in the ROI rows); ONE channel name function `images_jobs.channel_label` (internal=BSE, topoN=SE N, sumExternal=SumEx; stored names unchanged) used by the Place title, mean-structure title, viewer, drop-downs, `posfeat_page.short_name` (IMG_<channel>_...); the stored words and the proof words are two lines (`stored_label`, `proof_line`); conclusions (columns, direction and how, counts, stored, proof) are in the normal colour, explanations stay gray, refusals red. Position features tables (Correlations, Against TEM, Jumps): fixed content-based widths (name 230 px), no stretch column, the table is as wide as its columns (no empty half).
- W11-ui-sumex (E-568, E-569, E-574, E-575): the registry scan passes `sum_external=True`; progress says "making SumEx of site N"; the finished status says "SumEx made for N sites" and the first `summary.warnings` (all in `Tab.scan_warnings`). Label "SumEx" everywhere; its tooltip names the file (`channel_tip(channel, path)`, path from `site_channels()["path"]`; `placing_jobs.site_channels_job` now gives that path, so the viewer reads SumEx_Site_<N>.tiff as any image).
- Measured:
  - Image area (image + profiles) at 1920x1080: before 961 x 637, after 1125 x 682 (image 1043 x 620); 2048x1152: before 1089 x 709, after 1253 x 754; 1280x775: before 510 x 332, after 545 x 371.
  - First show: Images tab build 34-51 ms (was 218 ms with the Place and Position pages inside), Image features 122-168 ms.
  - Viewer site change on SumEx: file read 18-24 ms each (sample images), site change plus channel switch 90-147 ms wall in the probe, Tk stall max 22 ms; the brief's 0.06-0.08 s for 2000x2000 is also under 100 ms. NO array cache built (none needed; not measured on a real 2000x2000 file: no such fixture, tifffile absent).
  - Stalls: budget log of the full check shows only the earlier "noted" ones (stall_demo_jobs, latency_model_run, outside tab changes of mine).
- Controls moved (nothing lost):
  - Folders card: now on both tabs (compact on Image features, 185 px).
  - Extract card, viewer, Feature sets: Images only.
  - Place, Refine, Proof, Position features pages: Image features tab; the page buttons and the `csv|Sites|Lines|Refine|Proof` segment are the step bar + the summary lines + (short window) `view_seg`.
  - Sites pane = Place step of the grid kind; Lines pane = Place step of the lines kind.
  - Lines kind, behind "Adjust by hand": Draw ROI, Whole, Flip, Turn 0 ok, Drag, px/um, Turn 90, Flip x, Flip y, Offset, Apply, Two points. The grid Bright/Dark pair is gone from the lines kind (the per-projection pairs are in the ROI rows).
- Captures: docs/crew/roles/builder-ui/captures/W11-split/ (each step, lines and grid kind, Images viewer and Feature sets, 1920x1080 and 2048x1152; `before/` holds the old probe shots).
- Tests: new tests/ui/test_imgfeat.py (10 tests); updated test_placing, test_placing_lines, test_lines_rest, test_placing_approx, test_app, test_images, test_layout_stable, layout_geometry for the new tab.

## checks
- checks/builder-ui.py: OK (349 tests, 715 s; background poller 0 violations in 11461 polls; desktop scan 0, shadow scan 0, groupby scan 0).

## left
- The Model tab's feature columns still show raw IMG_<channel> names (stored names unchanged); only the Position features tables convert them.
- The 1280x775 walk is covered by test_layout_stable and test_lines_rest (green); no separate 96 dpi walk beyond them. The chart cell in the lines Place pane at 1920x1080 is 201 px (limit 200): tight.
- The W11-ui-recipe step (Recipe and batch) is not built (not asked).
- Refine and Proof captures show those panes with the state of the fixture, not a finished run.

## Discovered
- New files: semlab/ui/tabs/imgfeat.py (the tab, `STEPS`, `act_step`, `steps_refresh`), semlab/ui/tabs/folderpane.py (`FolderPane`), semlab/ui/widgets/stepbar.py (`StepBar`).
- placing.py: `step`, `act_goto`, `step_states`, `summaries`, `_steps_changed`, `side_sum`, `view_seg`, `csv_view`, `grid_row` / `grid_bits`, `stored_label` + `proof_line`; placing_lines.py `_grid_rows_shown`; SIDE_WIDE_MIN 415; `copy_label` and `cols_label` are 3 lines.
- images_jobs.py `channel_label` / `channel_tip(channel, path)` / `channel_order` (SumEx); registry.py `_scan` (sum_external), `_scan_progress`, `_scanned`, `scan_warnings`; tests/ui/layout_geometry.py FIXED has "images" and "imgfeat".

## Requests
- none

## Lessons
- A narrower side column to give the image 1100 px cut the sentences and the chart cell (test_lines_rest) => rule: when moving width between columns, run test_lines_rest and test_layout_stable at once, and give the sentences lines (3) rather than width.
- The first SumEx test expected the derived key but the scan had written the file => rule: after a scan option changes what files exist, re-read every test that names a path.
- A test read `sum_shown` (empty at the Place step) as the summaries => rule: test the model method (`summaries()`) for what is finished, the page state for what is shown.
