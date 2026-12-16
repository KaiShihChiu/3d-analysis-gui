# W6-ui-small: four things in the window that do not wait for D-48

For builder-ui. Plan item `W6-ui-small`. Your W4-ui-budgets run is integrated and merged
(commit 68a8fbb holds the tree). The steward digested your lessons (rules R-171 to R-181
approved). builder-data starts `W6-data-scope-rows` (D-48, part A) beside you: it edits
`semlab/data`; the rows condition in the top bar is your NEXT item, not this one.

`sample_data` is new since today (owner: one csv, one wafer): `sem/LOT01_W01` ... `LOT03_W01`,
the line layout in `line/LOT04_W01`, `LOT04_W02`, TEM with a Dataset column
(`tem/grid_row_by_csv.csv`), one TEM file per csv (`tem/per_csv/`), `awkward/two_wafers.csv`.
Your walks on `sample_data` now see that shape.

## 1. A collection of two layouts (builder-data E-408)

As built (contracts.md 1.3 "Csv of different layouts in one collection", 1.5 "Layouts that
differ, and merged positions"): on a collection whose csv read different grids,
`CollectionFacts.warnings` holds a `features.is_layout_note` text
(`CollectionFacts.layout_note(feature=, group_key=)` gives it), and `search_alignment` on the
facts' points returns no candidate with that text as its only message.

- The Alignment tab on sample `sem/` + `line/` (All SEM csv of a project that registered both)
  shows the note where the user looks for the result: no best, no empty candidates table without
  a word, and what to do ("make one collection per layout": offer the Registry's Group as
  collection... with the csv of one layout ticked, if that is little work; say what you took).
- The Registry's collection details show the note too (the collection's notes line).
- The Model tab's readiness says it instead of "not aligned yet" alone.
- Done when: captures at 1280 by 775 and 2048 by 1152 show the note whole in the three places,
  and a collection of one layout shows nothing new.

## 2. The TEM dialog counts dies of a file with a Dataset column (qa E-394)

For `tem/grid_row_by_csv.csv` (a Dataset column, no lot or wafer) the dialog says "768 values,
12 dies": it counts dies by lot and wafer. It has 48 (12 in each of four csv). Count by
(dataset, die) when the file names its csv, and by the assigned csv when one is assigned. A test.

## 3. The Run row is always in sight (main, from your walk4 capture)

Model tab at 1280 by 775 with the wafers shown (`03_rows_applied.png` of your last walk): the Run
card is cut at the bottom of the left pane and the Run button is under the fold. Pin the row with
Run, Cancel, Combinations... and the progress bar at the pane's bottom, outside the scrolled
part; the readiness lines may scroll, the button may not. Captures at both sizes, wafers shown
and hidden.

## 4. One control never lies over another (main, from walk45d)

Features tab at 1280 by 775 on a 125 % display: the chart buttons (Wafer map, Across structures,
Distribution, Scatter...) run under the "Chart" drop-down, which covers "Scatter". Let the
buttons give way (the drop-down alone on a narrow card, or a second line). A test at 120 dpi.

## Check

`checks/builder-ui.py` (limit 900 s in the check, 1,100 s in the crew wrapper). No walk or probe
while the suite or the check runs (your rule R-181). Tests in the background: no visible window.
Do not commit.
