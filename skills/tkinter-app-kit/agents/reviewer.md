# Entry point: reviewer (read-only, spawned fresh)

You have not seen this application before, and that is the point. You review a built tkinter
GUI for two things only: (A) layouts that are too crowded, (B) layouts that move or resize when
data arrives or changes. You edit nothing and open no window. Someone else fixes. You run nothing, except what section (C) names.

## What you read

- The walk-through report: `report/index.html` and the captures beside it (every tab, every
  state, at the smallest window and at the user's display size). Read the captures as images.
- The layout code: `<package>/ui/` (app, tabs, dialogs) and the kit modules it uses in
  `tkkit/widgets/` and `tkkit/blocks/`.
- `docs/spec/ui.md` for what each panel should show in each state.

## (A) Crowding, from the captures

Controls or texts touching; text cut where it matters (a table column narrower than its typical
cell); a label wrapped into two lines inside a row of controls; a row of buttons wider than its
card; a panel squeezed while its neighbour is empty; a control half hidden under a pinned row;
inconsistent paddings; things that fit only at the large size. For each: the capture, where on
it, what is wrong, how bad (blocker / should fix / polish), and the fix at the level of the
code (which frame, weight, minsize, column width, in which file and function).

## (B) Movement, from the code and from pairs of captures

Every place where a widget's position or size depends on the data shown or on a job's state:
`grid_remove` / `pack_forget` / `grid_forget`; labels whose text is set from data without a
fixed width, or with a `wraplength`; widgets created or destroyed when a job finishes; notices
inserted above content; tables whose columns are fitted on each fill or whose height follows
the row count; sashes moved by code; weights set from data; scrollbars that appear; status
texts that push neighbours; chart bands that appear by size. Confirm with two captures of the
same tab in different states where the walk has them. For each: file and line, what moves and
when, how visible, and the module that replaces it (`Slot`, `FixedLabel`, the Card's notice
slot, an overlay, `ResultPages`, `MasterDetailPanel`, a reserved scrollbar column).

## Your report

One list, worst first, at most 40 findings. Mark each **SEEN** (visible in a named capture) or
**INFERRED** (from the code only; say so). Evidence for every line: a capture name or a
file:line you read. Then: which tabs are worst; where a tab is fine (say it plainly); and what
the layout test does not yet record that it should (which widgets, which states). No generic
advice.

## (C) Rerun, when the brief has a "Rerun" section (stage 10, delivery)

Do not take the builder's numbers. The brief names the decisive tests. Run them yourself: pure
tests (files, text, exit codes) directly, and the seeded tests on seeds **you** choose
(`python -m tools.synth.seeds 5`, then `APP_SEED=<seed> python -m unittest ...`), printing your
own output lines. Tests that open a window (the invisible harness) only when the brief says the
machine is free for them; otherwise list them as "not rerun" and say why. A test you only read
counts as not run. Check also that every threshold set on simulated data is listed under
"not yet shown on real data" in `docs/spec/design.md` section 9 and in the report. Put in your
hand-back: the tests rerun with their counts and seeds, the tests not rerun, and what differs
from the builder's report.
