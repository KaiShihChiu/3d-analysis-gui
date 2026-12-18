# W11-ui-split: the Images tab split in two, the Place page in steps

The owner (2026-12-18): "用skill eval一下目前的layout 有需要拆分 tab?", then, to the main's three
recommendations: "照建議". Decision D-59. Judged at 1920 x 1080 and 2048 x 1152.

## Why

The Place page shows about 45 controls for what is a sequence (ROI, Propose, Direction, Refine,
Proof); navigation is four levels deep (Images tab, Place page, Grid / Lines, csv / Sites / Lines /
Refine / Proof); the image, the main object, has about a fifth of the window; "Extract features"
(statistics, PCA) sits on the left of pages it has nothing to do with; and the recipe, the batch
result table and the per-die verdicts (D-58) are still to come and do not fit.

## 1. Two main tabs where there was one

- **Images**: the viewer and Feature sets (unsupervised extraction). The left panel "Extract
  features" belongs here and only here.
- **Image features** (new main tab, after Images): Place, Refine, Proof, Position features, and a
  place kept for "Recipe and batch" (W11-ui-recipe fills it; in this run an empty step that says
  what will come is not wanted: leave the step out and make adding it a one-line change).
  One step bar, left to right, in the order of the work. A step that cannot be entered yet (no
  placement stored, no proof) is shown, disabled, with the reason in its tooltip. The step bar
  replaces the page buttons at the top right and the segment "csv | Sites | Lines | Refine | Proof"
  where they say the same thing; one level of navigation fewer.
- The folder list stays on the left of both tabs (the same widget, the same selection: choosing a
  folder on one tab is the choice on the other). The csv, care area, site and channel chosen are
  kept across the two tabs and across steps.
- Tabs stay lazy (built on first show); the main window's tab budget and the stall tests hold.

## 2. The Place step shows one step's controls

- The right pane shows the controls of the current step only; a finished step is one line of
  summary above (what was decided, by whom or what, the number that mattered) that can be clicked
  to go back to it. The pane's size is fixed: nothing moves or changes size when data arrives or
  a step changes (the layout-stability test covers the new tab).
- In the kind "Lines between bars" the rows of controls that are the Grid kind's (Draw ROI, Whole,
  Flip, Turn 0 ok, Drag, px/um, Turn 90, Flip x, Flip y, Offset, Apply, Two points) are not shown;
  "Adjust by hand" brings them back for the user who wants them. The height goes to the image.
- The image is the largest thing on the page: at 1920 x 1080 the image area is at least 1100 px
  wide and 560 px high with the profiles beside it (measure and say what you reached).

## 3. One of each

- Flip: in the lines kind only the pane's "csv y: Same | Opposite, csv x: Same | Opposite".
- Bright / Dark: one pair per projection, labelled with its projection, where its ROI is.
- A channel has one shown name everywhere (title, drop-down, tables, words): internal is "BSE",
  topo<N> is "SE <N>", sumExternal is "SumEx" (the owner's name). The stored names do not change.
  One function gives the shown name; no page spells one itself.
- "Against TEM" and the other tables on Position features: column widths by content, numbers next
  to the names, no empty half.
- The stored-placement words and the proof words at the bottom are two lines, not one run-on.
- Conclusions (the direction and how it was told, the counts, the refusal) are in the normal text
  colour; only explanations are gray.

## With it in the same run: SumEx in the window (W11-ui-sumex)

- The registry's scan job passes `sum_external=True`; the progress says it; the job's `warnings`
  are shown.
- The label "SumEx" (point 3) and, where the words said "mean of four Topography images", the
  file is named.
- Whether the viewer needs a small cache of the last arrays (a SumEx read is 0.06 s at
  2000 x 2000): measure a site change on the viewer with such images and say; build it only if a
  site change is over 100 ms.

## Done when

- Every existing UI test passes (paths to widgets updated, no test removed without a reason said);
  new tests for: the two tabs and the kept selection; the step bar's states and reasons; one
  step's controls at a time; no size change on step change or data arrival; the grid rows hidden
  in the lines kind; one shown channel name; SumEx made at the scan.
- Captures at 1920 x 1080 and 2048 x 1152 of each step of the new tab (lines kind and grid kind)
  and of the Images tab, in docs/crew/roles/builder-ui/captures/W11-split/.
- Tests and captures in the background; no window takes the foreground.
