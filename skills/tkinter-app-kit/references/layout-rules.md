# Layout rules learned on a built application

Rules for what the user sees and how it is arranged, learned on the project this skill came from
(a lab data application built with this kit, over many rounds with its owner). `design-template.md`
says how big and what colour; `layout-stability.md` says how a panel keeps its room; this file says
**what goes where, and how much**. Each rule has its reason (what went wrong) and how it is checked.

How a rule is checked, three levels, said honestly for each:

- **gate**: a script fails a stage's exit gate (`docs/stages.json`);
- **test**: a pattern to put in the product's tests; the kit has the pieces, the product writes the test;
- **look**: only a person looking at the walk's captures finds it. Write it into the walk
  (`tools/walk/steps.py`) so that the capture exists, and into `docs/spec/acceptance.md` so that the
  look is a numbered line.

Contents

1. Structure of the window: rules 1 to 4
2. What is on the page: rules 5 to 8
3. What the words and colours say: rules 9 to 11
4. Sizes that stay: rules 12 to 15
5. Room for what comes later: rule 16
6. Density of the spec, and the thresholds

## 1. Structure of the window

**1. A sequence of work is a step bar, one step's controls at a time.** When the user does A, then B,
then C on the same object (choose, place, run, check), the page is a step bar with the steps in
order, and only the current step's controls are on the page. *Why:* with every step's controls on one page the
count grows past what can be read, the order of the work is not visible, and a control can be used
before the step it depends on. *Incident:* a placing page held about 45 controls for a five-step sequence and the image was about a fifth of the window; rebuilt as a step bar with one step's controls at a time (`StepBar`, `StepPane`), the image area went from 961 x 637 to 1125 x 682 px at 1920 x 1080. *Checked:* **gate** for
the count (`wireframe_density`, `spec_density`: over 30 controls on a page is flagged); the step
bar is the `steps` key of the wireframe (drawn numbered), so a sequence drawn as one page is
visible in the wireframe round; **look** for "a sequence that was not made into steps".

**2. Navigation is at most three levels deep** (tab, step or sub-page, a switch inside it). *Why:*
below three levels a person no longer knows where they are, and the window has to say it in words. *Incident:* navigation went four levels deep (tab, page, kind, segment); one level was removed by promoting a workflow to a main tab. *Checked:* **gate**:
`density` and `spec_density` flag a page whose depth is over 3 (`MAX_DEPTH`).

**3. The main object takes at least 35 % of the window.** The table, the image, the chart the page
exists for. *Why:* panels added around it, one by one, shrink it until the thing the page is for is smaller than its own controls.
*Incident:* a comparison page put into half a tab cut its table and showed "3 of 5 folds" until it was given the full width the wireframe had drawn.
*Checked:* **gate**: `density` computes the main object's share from the layout at each preview size
and `spec_density` makes the spec state it (`Main object share of the window`); under 35 % at any
size is flagged. Name the main object of every page (`main` in the wireframe).

**4. A side panel only on the pages it belongs to.** A panel (filters, the job list, details) is on
the pages whose objects it filters or details, not on every page of the tab. *Why:* a panel shown
on a page whose objects it does not act on reads as broken, and it costs width the main object needs.
*Incident:* an "Extract features" panel sat beside pages it had nothing to do with.
*Checked:* **gate** in part: each page of the wireframe lists its own regions and `spec_density`
fails a page whose section lacks one of them (the opposite, a panel added to a page in the code, is
not found by a script); **look** at each page's capture for a panel that acts on nothing there.

## 2. What is on the page

**5. Controls that are disabled in a mode are not shown in that mode.** If a mode makes a control
meaningless, the control is not on the page in that mode; a grayed control is for "not yet" (needs a
choice first), never for "not here". *Why:* a page with half its controls gray makes the user ask, every time, why this one is off. *Incident:* two rows of another mode's controls were shown disabled; they were put behind "Adjust by hand". *How without moving the layout:* the control's room is
reserved (a slot) or the mode changes the whole row's content with the row's size fixed; see
`layout-stability.md`. *Checked:* **test**: for each mode, `test_state()` of the tab lists the visible
controls; assert none is disabled in a mode that disables it for good. **look** at each mode's
capture.

**6. One control per concept.** The same concept (the folder, the threshold, the unit) is set in
one place; a second control that sets it again is removed or turned into a read-only display.
*Why:* two inputs for the same threshold can disagree, and then the result depends on which was touched
last. *Incident:* flip had two controls, and bright/dark three pairs, on one page. *Checked:* **gate** in part: `density` flags duplicate control labels on a page; across pages
**test**: collect the shown labels of all tabs (through `ui/words.py`) and assert no concept key is
set by two controls.

**7. One shown name per thing, and one function gives it.** A wafer, a file, a recipe has one name on
screen, built by one function in `ui/words.py`; every table, tooltip, status line and chart title
calls that function. *Why:* when one thing is "W03" in one tab, "wafer 3" in another and "03" in a third, a user cannot tell
whether it is one thing. *Incident:* a channel was called "internal" in a title, "BSE" in a drop-down and "sumExternal" in a list, until one function gave the shown name. *Checked:* **test**: a test feeds one object through every
place that shows it and asserts the shown text is equal.

**8. Conclusions in the normal text colour, explanations in gray.** What the user must read ("3 of 12
sites refused") is in the body colour; the reasons and how-it-works lines are in the muted colour and
smaller. *Why:* with explanations in the body colour the conclusion is one line among many of equal
weight, and it is missed. *Checked:* **test**: the theme tokens (`text`, `muted`) are the only text
colours (the token scan); contrast of both is held by `tests/kit/test_widgets_theme.py`; **look** at
which sentence is gray.

## 3. What the words and colours say

**9. No sentence is cut.** A label, a status line or a message that does not fit is shortened by
design (an ellipsis and a tooltip with the whole text), never clipped in the middle, and a sentence
the user must read to act is not shortened at all: its room is made. *Why:* a message cut as "The fit failed because
the image has no..." hides the one word that says what to do. *Incident:* "3 of 5 folds improved." was cut to "3 of 5 ..." only in the whole-suite run, because it shared a row with a switch; it got its own row. *Checked:* **test**: feed the longest
plausible value (`ui/words.py` tests) and assert the text fits its `FixedLabel` or is ellipsized with
a tooltip; chart text by `check_chart`; **look** at the loaded-extreme capture.

**10. Table column widths by content.** Each column is as wide as its longest value up to a cap,
fitted once (not on every fill), so numeric columns are never hidden behind a long text column.
*Why:* a free-text column that takes half the table clips the numbers (`problems.md` P-CRW-4, P-MOV-14).
*Checked:* **test** with `VirtualTable`'s column fit; **look**: only a person sees a column too narrow
for its content, so the walk's capture of the table with the longest values is a numbered line.

**11. A word that means a state means it everywhere.** Colour for state only (error, warning, ok); an
accent is for the one primary action. *Why:* an accent used for decoration makes the primary action look like any other control. *Checked:* **test**: theme tokens; **look**.

## 4. Sizes that stay

**12. Nothing changes size or position when data arrives.** The panel, the table, the image area
and the status line have the same geometry when empty, loading, loaded and in error. *Checked:*
**test**: `LayoutProbe.assert_stable` over the tab's `probe_widgets()` (`tests/ui/test_layout.py`;
shown red once on a deliberate move).
*Incident:* a chart was squashed flat when an "Advanced" row opened beside it; the row was given the same cell with a switch instead, and the chart's box is a probe.
*Incident:* the batch table showed 0 of 3000 rows at 1280 x 775 while every no-cut and no-shift test passed: the form card above and the sub-item table below kept their asked size and the items, the one stretching row, were squeezed to nothing, and a table with no rows moves nothing and cuts no text. *Checked:* **test**: `layout.assert_rows_visible(test, table, N)` fails when a table holding N rows or more shows fewer than N (`tests/ui/test_batch.py`, `tests/kit/test_blocks_stepped.py` at 1280 x 775 and 1920 x 1080); the main table of a tab asks `min_rows` of `VirtualTable`, so a window short of height takes the room from the rows beside it first.

**13. Nothing changes size or position when a step changes.** Going from step 2 to step 3 of a step
bar leaves the step bar, the main object and the status line where they were; only the controls of
the step change, inside a region whose size is fixed or weighted, never "as large as its content".
*Why:* if the main object moves at every step the person loses the point they were looking at. *Incident:* after the step-bar rebuild the image still moved 18 px between two steps, because each step sized the side column itself; it was found only by looking at two captures, then pinned by a test that compares the geometry across steps (`tests/kit/test_widgets_stepbar.py`, `test_blocks_stepped.py`). *Checked:* **test**: the probe over every step of every step bar; the step bar widget
(`StepPane`, `SteppedPanel`) keeps one container for the controls, of one fixed size.

**14. Nothing changes size or position when a job runs.** The busy words go in the card's title
line, progress in its slot. *Checked:* **test**: the probe while a held job runs; stall
monitor for the thread.

**15. Reserve for the longest, not the current.** Sizes are for the longest name, the most rows, the
most series the limits allow (the "loaded, extreme" state of the UI spec). *Checked:* **test**: the
layout test's extreme state.

## 5. Room for what comes later

**16. At the spec, ask "what comes later" for every page and keep room for it.** For each page: what
will the user want here next month (another column, a second image, a compare view, a batch)? Write the
answer in `docs/spec/design.md` section 5 and keep the room: a slot, a region with weight, a tab
position, a column in the table. *Why:* a feature added later without room kept for it moves the main object, and each move is a new layout
regression. *Checked:* **gate**: `design-filled`
needs section 5 filled and `spec_density` needs the per-page numbers; the owner's answer to "what
comes later" is recorded with `--confirm 3`.

## 6. Density of the spec, and the thresholds

The same thresholds apply to the wireframe (`tools/wireframe/density.py`) and to the spec
(`tools/wireframe/spec_density.py`, stage 3's gate):

| threshold | value | flagged as |
|---|---|---|
| controls on one page | 30 | `over 30 controls` |
| navigation depth | 3 | `navigation deeper than 3 levels` |
| main object's share of the window | 35 % | `main object under 35% at <size>` |
| a label used twice on a page | 1 | `duplicate labels: ...` |
| a page with no main object | | `no main object named` |

These are first guesses from one project, not findings: **not yet shown on real data** in the sense
of `working-method.md` section 3. They point at pages to look at again; when the owner accepts a flagged
page, the words go to `--confirm 2` and `docs/decisions.md`.

The spec must carry the approved wireframe's regions: `python -m tools.wireframe.to_spec <wireframe.json>`
writes, per page, the main object, `Controls on the page: N`, `Main object share of the window: ...` and
the regions (id in backticks), their size rules, controls and four states. Merge it into
`docs/spec/ui.md` section 3 and fill the purpose lines. The gate then checks:

- every page of the wireframe has its section (heading = the page's path of titles);
- every region id is in its page's section;
- the main object is named and the share is stated;
- the stated number of controls equals the number listed in the section's table (a control added in the
  spec and not counted is found), and is not over the limit;
- no density flag of the wireframe is crossed again by the spec.

A spec that grows a page beyond the wireframe's controls fails here, before the code is written.

*Incident:* at a count of controls, the main object's share and the depth, the wireframe of the next screen was checked before any code; five pages were flagged and fixed on paper.
