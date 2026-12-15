# W3-ui-collections (builder-ui)

The owner said on 2026-12-14 how they work, and it is not what the tabs do today. In their words:

- "we always take dies, a different number of them, from different csv (one csv is one wafer) for
  training, and then infer on other dies, which will be dies of unseen wafers";
- "the training itself holds the dies that are already aligned, which may come from different wafers
  (csv); the training is either STR-level or DIE-level; before it, the alignment of TEM and SEM must
  be done, whether STR or DIE level";
- "when aligning or training a model, the data must be filtered by CAREAREA beforehand, because it
  stands for a different landing energy, which measures different positions; they must not be mixed";
- "a care area is usually a number";
- and they asked what G1 and G2 in the feature list mean.

Decisions D-25 (collections), D-27 (one care area), D-29 (care areas are numbers). The text is in
ui.md section 2 ("The SEM data at hand is a set of csv", "One care area at a time"), section 5
("Alignment comes before training, at both levels"), section 6 ("The training set is dies of several
csv"). The data side is built: contracts.md 1.3 (the D-27 bullet), 1.8 ("Several csv as one table" and
its "Accepted as built" block). The ml side: contracts 2.2, "Trained on some wafers, applied to
others" and its "Accepted as built" block.

## Order (the first part makes the check green again)

1. **Care area everywhere it is asked.** builder-data's Request names the call sites that pass no
   care area and now raise on `sample_data` (two care areas): `tabs/alignment.py` 108, 109, 112, 115,
   141, 269-275, 283, 284, 297; `tabs/features.py` 117, 118; `tabs/model_jobs.py` 128, 129, 204, 205;
   and the pivot frame of `project.py` 197, which the search and the builders refuse. Remove "All
   (pivot)" from the context bar; one care area is always chosen, listed by value, remembered per
   project; written "Care area 500" in sentences and `CA500` in names when it is a number. Your check
   is red until this is in: do it first and run the check before anything else.
2. **The SEM data picker over collections**: "All SEM csv (N wafers)" first and the default of a
   project with more than one csv; `ws.load_sem_collection(..., carearea=)`,
   `ws.collection_alignments`. The places that assume one csv are the ones your handoff lists
   (`app.prepared`, `readiness`, `build_tables`, `data_dict`, `Tab._ctx`, `self.pools`).
3. **Registry**: the Collections card and "Group as collection...".
4. **Alignment**: the Alignment status card (`ws.tem_coverage` plus what each wafer resolves to),
   "Align all", the row that selects a wafer for the search below; "Assign this TEM file to a
   wafer..." with `ws.guess_tem_wafer`; a TEM dataset built from several files
   (`ws.append_tem_values`).
5. **Model**: the Training dies table with its "use" ticks, the sentence each validation answers,
   the per-wafer line under LOWO (`rmse_fold_mean`, `rmse_fold_max`, `worst_group`,
   `n_test_dies`), the "Wafers needed" page (`make_wafer_curve_batches` in the pool).
   `data_dict` gets `sem_collection`, `sem_members`, `training_wafers`, `excluded_wafers`
   (contracts 2.5).
6. The walk at both sizes on `sample_data`, every screenshot read.

Predict over unseen wafers and its Output pane belong to the next run (W3-ui-tabs-c), the Models
tab to W3-ui-models.

## What main saw in your last walk (walk8), to fix on the way

- **Buttons do not look like buttons inside cards.** "Add folder", "Add files", "Rescan (F5)",
  "Remove" in Sources, "All / None / Invert / From Features" in the Model's Features card, "Cancel"
  and "Combinations..." in Run are bare text on white: nothing says they can be pressed, and a
  disabled one is told from a label only by its grey. Give secondary buttons an outline (one pixel,
  the theme's border colour, a hover fill) in the Card style, at both sizes.
- **G1, G2 explain nothing** (the owner asked). The column needs the header "Location group", and a
  tooltip on a row: "G1: 6 features measured at the same 600 positions per die; aligned to TEM (Row
  7, forward, +2)" or "not aligned"; "-" reads "one value per die". A one-line legend under the
  list is fine too. The same in the Model's feature pool.
- **The parity chart's x title "TEM" sits at the bottom of the card**, 230 px under the axis, at
  2048 (the chart keeps a square plot and leaves the rest empty). If the title's place is the
  chart's own doing it is builder-plot's: say so as a Request with the screenshot; if it is the
  height you give the chart, give the chart the height its plot uses and let the two charts of the
  Result page fill the card.
- **The parity legend writes a die as `LOT01|W01|0|1`**: use the die label, `LOT01 / W01 (0, 1)`.
- **Toasts pile up over the chart** in the Compare walk at 1280 (three at once, covering the
  coefficient bars): a new toast of the same kind replaces the one before it, and at most two show.
- Your own two leftovers at 1280: the Features pool that shrinks to its title line when the level
  note is long, and the small parity chart under the four-way table.

## The owner corrected main on 2026-12-15 (decision D-31): know it, build only its words now

Main had told the owner that only the features of the aligned group G1 can enter training, that G2
needs its own alignment, and that "-" is one value per die with no position. The owner: "not right.
As long as the CAREAREA is the same, the features can all be mixed for training. A feature may also
be a site-level average, and that can be used too." And: "that is not right either; there is still
the die's average position."

builder-data is changing the table builders now so that every feature of the care area enters
(contracts 1.6, "Inside one care area every feature enters": `report["enters"]` is `structure`,
`site` or `site_mean`). The Model pool's "Enters as" column and the new readiness wording (ui.md 6,
"Every feature of the care area is a candidate") are for your next run, when that has landed.

In this run, only the words, wherever a location group is shown: the header "Location group"; a
group reads "G1 TEM positions" when it is the aligned anchor, "G2 other positions", and "site
average" for a group with one point per site. Nothing says or implies that a site average has no
position: it is drawn at its position. And nothing in a tooltip or a note says a feature "cannot
be used" for lack of an alignment.

## Limits

- No visible window and nothing in the foreground (D-18); the walk is cloaked.
- `py -3.12 -I checks\builder-ui.py` ends OK with both scans OK.
- If your context runs short: parts 1 and 2 first, whole; then name what is left. No tab half moved.
