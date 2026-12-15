# W5-ui-registry: the Registry says where a file is and lets every column's role be picked in place

For builder-ui. Plan item `W5-ui-registry`; it answers E-331. Owner, 2026-12-15 (requirements.md
section 2, the last bullet, lines 6 and 7; decision D-44). ui.md section 3 has the text: the bullets
"The Files table has a Path column", "Details, SEM csv" and "Details, collection".

The owner's G2/G3 item (W4-ui-stall) is paused by the owner's own order. Do not work on it here.

## 1. A Path column in the Files table

"Some datasets have the same name and a different path, and the user cannot tell them apart."

- After Folder: the full path of the file's folder. Narrow column: cut in the middle, the drive and
  the last folders stay; whole in the tooltip. It sorts and filters as the other columns do.
- The members list of the Group dialog and of Edit members shows the path beside each name.
- Done when: two csv of one name in two folders (register `sample_data` twice from two copies, or
  two small folders of your own) are told apart in the table and in the Group dialog, in a capture
  at 1280 by 775 and one at 2048 by 1152 at 125 %; the table's paint and sort budgets still hold.

## 2. The role of every column in a drop-down of its own, for one csv

Today: a tree, one combobox beside it for the selected line, Apply roles. The owner wants to change
it directly, with a drop-down list (metadata, feature and so on).

- ui.md's bullet "Details, SEM csv" is the specification: the drop-down opens in place on the role
  (click, F2, or F / M / I on the selected lines), several lines take one role at once, a key role
  moves and the line that lost it says so, changed lines are marked, Apply roles and Revert, a
  filter box and the count per role, a virtual list (400 columns scroll as 20 do).
- `set_sem_roles` and the reload after it are as they are now. Nothing is stored before Apply.
- The same list serves "Treat as SEM csv..." if that costs nothing; say if it does not.

## 3. The same list for a collection

- ui.md's bullet "Details, collection": selecting a collection shows one line per column name of
  its members together, "18 of 20", the role or `mixed`; a role picked goes to every member that
  has the column, in one job with progress; a member where it cannot hold is left as it was and
  named.
- Only public calls of `semlab.data`. If reading the roles of 20 members needs a call that does
  not exist (the collection facts hold `roles` and `columns`), ask builder-data in Requests and say
  what you used meanwhile. Reading the members' rows to show the list is not acceptable: at 20
  csv of 237,780 rows the list must be there in under 0.5 s warm.
- Done when: on sample_data's collection a feature column is made Metadata for every member with
  one pick and one Apply, the Features tab and the Model tab no longer list it, and making it a
  Feature again brings it back; the 20 x 238k set shows the list in under 0.5 s warm (quote it).

## 4. Two things carried

- E-331: `AlignmentRoomTest` asks the chart whether it drew through `chart.shown`
  (`semlab.plot.Shown`; builder-plot's W3-plot-drew), not through canvas items.
- From W4-ui-stall part 3: the walk of W3-ui-align-large trained a 2-feature STR model (training
  RMSE 2.22) where qa's same flow gives 3 features and 0.30. Say which settings gave it and whether
  Auto can leave out a true feature. A finding is enough; a fix is its own item.

## Standing

No window of a test or a probe may be seen or take the foreground (the check fails on the
`[background] ... took the foreground` line). Python 3.8, tkinter only. Captures of every new state
at 1280 by 775 at 100 % and at 2048 by 1152 at 125 %, in your scratch, named in the hand-back.
What comes next for you (do not start it): the wafer choice of a collection, the TEM Dataset
column, the Series option's "Rows only / Columns only" and the Model tab's Rows line, each after
builder-data's part.
