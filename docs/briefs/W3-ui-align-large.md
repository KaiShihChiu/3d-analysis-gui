# W3-ui-align-large: the Alignment tab and Predict on many large csv, and the look faults of the last walk

For builder-ui. Plan item `W3-ui-align-large`; it answers E-261, E-271, E-273 and E-276.

## Why

The owner (2026-12-15): a csv can be about 30 MB, there can be many, and the work takes only a few
dies of each. The Model tab already trains that way. Two paths in the window still hold every row
or read twice:

- The Alignment tab on a collection: 23.2 s and a 3.9 GB process peak on 20 csv of 237,780 rows
  (your own number, W3-ui-few-dies). builder-data's data-level path for the same work is 4.3 s at
  0.22 GB with the same results.
- Predict on a collection builds its plan in `semlab/ui/members.py` from private names of
  `semlab.data` and reads each csv twice.

Read contracts.md before code: 1.3 (the paragraph on `df.attrs['semlab_local_frame']`), 1.6 (the
D-39 bullet, its end) and 1.8 (the block "A few dies of many large csv": the collection's facts,
the collection's plan, the measured numbers).

## 1. The Alignment tab on a collection

E-261 holds builder-data's line-by-line list of what the tab can call
(`docs/crew/inbox/E-261.md`): `collection_facts`, the `dies=` load for the TEM dataset's dies,
`facts.feature_grid`, `suggest_main_feature(..., facts=facts)`, and `collection_die_rows` for a die
shown without TEM, read when that die is shown and never for all dies. A typed tolerance and a
single csv keep today's path.

Done when, on the 20 x 238k set (your `setup20.py` of W3-ui-few-dies makes it): the tab opens the
collection, searches, suggests and shows a die without TEM with a process peak under 0.5 GB, and
the time from choosing the collection to a usable tab is measured before and after. And on
`per_wafer` and `real` the tab shows the same best, candidates, chance level, disagree list and
suggestions as today's path: compare the values, not the look, before and after, and name the
count compared and the count different.

The longest gap on the Tk thread during the load and the search is measured too (G2: 100 ms).

## 2. Predict uses the public plan

E-276 (`docs/crew/inbox/E-276.md`) holds the replacement text for `members.py`, line for line;
builder-data proved 78 `_pred.csv` files byte-equal with it. After it `members.py` imports no
private name of `semlab.data`. What changes for a caller is listed there (the plan's warnings are
the load's; the error when no member loads is `WorkspaceError`): show both in words an owner can
read.

Done when: Predict on the 20 x 238k set is measured again (click to result cold and warm, process
peak, longest Tk gap; 65 s, 56 s, 0.52 GB and 93 ms before), and the saved files on `per_wafer`
and `sample_data` are byte-equal to the ones before the change.

A collection's first Predict now builds the facts once (builder-data: 20.4 s at 0.92 GB at that
size). The progress line must say what is happening during it, and Cancel must stop it.

## 3. Look faults main read in the W3-ui-tabs-g captures

1. Interface 150 % on 1280 by 775: the folded Experiments card fills the page empty and Predict is
   squeezed out. Decision D-40: that size must stay usable, not complete. A folded card gives its
   room back; the main toolbar wraps or scrolls; no control is cut with no way to it. Tables need
   not show rows there.
2. Model tab at 1280 by 775 with plot 150 %: the parity plot is about 60 px tall. Give it a
   smallest height it can be read at, and let the page scroll or fold something else.
3. Predict, Files page: the note at the right is cut. A long csv name (60 characters and more) is
   walked too: it must not push the other columns out.
4. Predict, Files page: the csv with no prediction shows "Dies 0". Say why it has none in the row
   (the words the plan's warning uses), not a zero.
5. Predict, Wafers page: the wafer with no prediction is missing from the table. Show it with the
   reason, as the Files page does.
6. A chart title cut as "...; 2...": the title must end on a whole word or number, or wrap.

## 4. Carried parts

- The per_wafer Predict walk with Save output, the saved predictions read against `truth.json`
  with the formula as `tools/synth` writes it (read the generator before the check; last time the
  formula was read wrong). If it does not agree, say so plainly: qa takes it in W4.
- D-35 on `per_wafer_edge`; the Model DIE parity at 1280 by 775 and 150 % (E-218); the Experiments
  parity names its feature (E-223).
- The Predict pages (Wafers, Files, Output, the csv list) walked with captures at 1280 by 775, at
  interface 150 % on 2048 by 1100, and at 2048 by 1100. Main reads them.

## Bounds

- No window of a test, a walk or a probe may show on the owner's screen; a window's place is set
  before it is made visible (the Names dialog showed for a moment in walk2 of the last run).
- Your check takes about 325 s; its limit is 540 s. Say so if the suite grows past 400 s.
- builder-data works at the same time on the builders reading the grid from the facts
  (`W3-data-facts-grid`). The public calls named above keep their signatures. Timings taken while
  its tests run are noisy: take the numbers you report with the CPU baseline beside them, and
  repeat one that looks wrong.
- Say what is not done and why. A number you did not measure is not written as one.
