---
name: tkinter-app-kit
description: Build a high-quality, low-latency tkinter desktop application step by step, with the code to do it bundled - a vendorable kit (tkkit) of design tokens, widgets and their variants, layout blocks, Canvas charts with correct legend placement and tick/legend sizes, a background job system, plus automated checks (tests that never show a window, a layout-stability probe, chart rule checks, timing budgets, source scans), a simulated dataset generator with truth, and an HTML walk-through report. Use this skill whenever the task is to create, extend, restyle, test or debug a tkinter / ttk GUI - a data tool, dashboard, experiment recorder, viewer, internal desktop app - especially when the user says tkinter, Tk, ttk, Canvas chart, "no matplotlib / no Qt", "standard library only", GUI 延遲, 卡頓, 版面跳動, layout shift, legend 蓋住圖, 字太小, tick labels overlap, 切 tab 很慢, 測試視窗跳到前景, or asks for a GUI in Python under package limits. Use it before writing the first widget, not after the problems show.
---

# tkinter-app-kit

A tkinter application goes wrong in the same few ways every time: the window freezes while work
runs, panels jump when data arrives, legends cover the data, text is cut or tiny on a scaled
display, tests pop windows over the user's work, and nobody notices until a person looks. This
skill is the method and the code that came out of building one such application and meeting
all of them. Follow the steps in order; each step ends with a check that runs unattended.

What is bundled (copied into the project by step 1):

| piece | where | what it gives |
|---|---|---|
| design template | `tkkit/theme.py`, `references/design-template.md` | one dpi scale, fonts, colours, spacing, chart sizes as tokens |
| modules and variants | `tkkit/widgets/` | Card, Slot, FixedLabel, Segmented, VirtualTable, StatusBar, ... each with variants |
| blocks | `tkkit/blocks/` | the app shell with a tab stack, TabBase, five panel templates |
| charts | `tkkit/plot/` | scatter, line, bar, box, histogram, heatmap on Canvas; legend outside; thinned ticks |
| job system | `tkkit/runtime/` | threads + process pool, latest-wins keys, cancel, progress, stall monitor |
| automated checks | `tkkit/testing/`, `checks/check.py` | invisible test windows, window watcher, layout probe, chart rules, timing judge, scans |
| simulated data | `tools/synth/` | datasets at real scale with `truth.json` |
| walk-through report | `tools/walk/` | every tab in every state, captured and measured, as one HTML page |
| wireframe review loop | `tools/wireframe/` | gray-box HTML wireframe, comments and marks, rounds, approval, spec skeleton (no tkinter, no display) |
| project template | `assets/project/` | the repository layout, an example app, tests, docs templates |

Read `references/problems.md` once before the first project: it is the catalogue of what went
wrong (symptom, cause, rule, which check catches it). The rules below are its summary.

## The seven rules

1. **The Tk thread never waits.** Work over one frame goes to a job; results are polled with a
   time budget; long draws are sliced. Budgets: stall p99 under 50 ms and never over 100 ms.
2. **A layout does not move when data comes in.** Same geometry when empty, loading, loaded and
   in error. Reserve room; cut text with an ellipsis and a tooltip; notices go in slots or
   overlays; size table columns once.
3. **Nothing lies over a plot.** Legend, colour bar, title, caption and messages have their own
   bands. Tick labels never overlap. Below a minimum size the chart says "Too small".
4. **Sizes come from tokens.** No pixel or point number inside a widget; one scale for dpi.
5. **Busy never changes geometry.** The busy words have their place in the card's title line;
   progress has a slot that is there from the start.
6. **Hidden tabs cost nothing.** Tabs are frames raised in a stack; a hidden tab marks itself
   stale and draws when shown.
7. **Every check runs unattended, in the background, and leaves numbers.** No test window is
   ever visible. A person reads the HTML report, not a log.

The reason for each, with the measurements, is in `references/problems.md`. When a rule seems
to cost too much in some place, read its entry before bending it: most were bent once already.

## Step 0: ask before building

Ask the user (once, together) what cannot be found in the repository:

- The display the application is used on: resolution and scaling (for example 2048x1152 at
  125 %), and the smallest window that must work. These set the two sizes every check runs at.
- The scale of the data: rows per table, points per chart, files per folder, how long the
  slowest computation takes. A GUI built on ten rows hides every problem.
- The package limits (often: tkinter, the standard library, numpy, pandas, Pillow) and the
  Python version. The kit itself needs only the standard library; numpy and Pillow speed up
  large charts and make captures possible.
- Whether the user works on the same machine while tests run (then nothing may take the
  foreground: the kit's harness and the watcher guarantee and prove it).

Write the answers into `docs/requirements.md` in the user's words.

## Step 1: scaffold the repository

```
python <skill>/scripts/scaffold.py <target folder> --name <package> --title "<window title>"
python checks/check.py --quick        # in the target: must be green before anything is changed
```

The layout and why it is cut that way: `references/repo-layout.md`. Keep `data/` and `core/`
free of tkinter; keep everything that runs off the Tk thread in `ui/jobs/`.

## Step 1b: the wireframe review loop (offer it before the UI spec)

For a product with several tabs, or a tab with several panels, offer a quick HTML wireframe before
writing `docs/spec/ui.md`; the user can say no. It is made from one `wireframe.json` and is a
browser page, not tkinter (full method, schema and the page's behaviour: `references/wireframe.md`).

```
python -m tools.wireframe.render docs/wireframes/<set>     # all rounds -> one index.html to open
python -m tools.wireframe.serve  docs/wireframes/<set>     # optional: 127.0.0.1 only, so Submit saves feedback.json
python -m tools.wireframe.next   docs/wireframes/<set>     # round N+1 + changes.md, after the feedback
```

Write `round-1/wireframe.json` from the requirements (tabs, steps, regions with their four states,
the main object of each page), run `python -m tools.wireframe.density <wireframe.json>` and look at
its flags, render, and tell the user what to open. Read `round-N/feedback.json` (region id, verdict,
text, marks with their view and pixels). Round N+1 must come with `changes.md` answering **every**
comment `done` or `not done` with the reason. Nothing is built in tkinter until a round is approved;
then `python -m tools.wireframe.to_spec <approved wireframe.json>` gives the skeleton for step 2.

## Step 2: write the UI spec before the UI

Fill `docs/spec/ui.md` from its template: the window (context bar, tabs, status bar), and for
**each panel of each tab its four states**: empty, loading, loaded, error. For every state say
what is shown *in the same room*. A panel whose states cannot be written this way will move;
redesign it now. Then list the budgets that apply and the two window sizes.

Fill `docs/spec/design.md` from `references/design-template.md`: the tokens chosen (or the
defaults kept), the chart sizes, and the density per tab at the smallest window (how many
controls in a row, how many rows of a table are visible). Crowding is designed out here, at
the smallest window, not fixed later at the largest.

Turn each task of the requirements into numbered lines of `docs/spec/acceptance.md` (each one
sentence that a test or a walk step proves with a number), and write the calls between data,
computation and interface into `docs/spec/contracts.md` before two parts are built against
each other.

## Step 3: simulated data first

```
python tools/synth/make_dataset.py --out sample_data --preset real --seed 1
python tools/synth/verify.py sample_data
```

Adapt `tools/synth` to the product's files (`references/simulation-data.md`): the real scale,
the awkward files (empty, one row, text in a number column, duplicate keys, renamed columns, a
huge file), and `truth.json` with what the generator knows. Tests assert against truth, never
against the application's own output. Ask the user what real data looks like that the
simulation gets wrong; each answer becomes a preset.

## Step 4: build the shell and the tabs from blocks

- The shell is `tkkit.blocks.AppShell`: menu, context bar, tab stack, status bar, the job poll
  loop. Do not use `ttk.Notebook` panes for content: mapping a pane again costs time per widget
  on every switch.
- A tab subclasses `TabBase` and is assembled from the panel templates in
  `references/modules.md` (filter + table, chart panel, form + run, master-detail, result
  pages). Pick the variant from the catalogue before writing a new widget:
  `python -m tkkit.gallery` shows every module and block in every variant, through empty, busy,
  loaded and error.
- Every tab declares `probe_widgets()`: the named containers whose geometry must not move.
  Declaring them is what makes step 6 automatic.
- Text built from data goes through `ui/words.py` and into a `FixedLabel` or a `Slot`. A notice
  goes into a Card's notice slot. Nothing is shown by `grid()` and hidden by `grid_remove()`
  outside these modules (a scan fails the check when it is).

## Step 5: move work off the Tk thread

For each action decide: under one frame (do it), I/O (thread job), CPU (process job, a
picklable top-level function in `ui/jobs/`). Use a `key` so that the latest request wins and
the older one is cancelled. Show the press at once (`Card.busy()`), the result when it comes.
Details and the measured costs: `references/latency.md`.

## Step 6: charts

Choose the chart and its variant in `references/charts.md`. The points that are decided there,
not per chart:

- Legend placement: `right` by default, `bottom` for a chart in a narrow column, `none` with a
  caption that names the series when there is one series or a reference line only. Never inside
  the plot.
- Reserve the bands of every chart (`reserve=True` or `reserve={...}`; a `ChartPanel` does it for
  its chart): the plot rectangle then depends on the canvas size only and the axes do not jump
  when data, a longer legend name or a caption arrives. A bare chart's plot moves with its data,
  and the layout test names it.
- Sizes of title, axis titles, x and y tick labels, legend text and markers: tokens of
  `ChartStyle` in points, scaled by dpi, the same physical size on every canvas size.
- Many points: above the raster threshold the chart draws an image, and above `point_cap`
  (400,000) it samples and writes "showing N of M" itself; do not thin the data by hand. Bin a
  histogram in the job (`histogram_bins`) and hand the counts to `set_counts`.
- `python -m tkkit.plot.gallery --size 1280x775 --scale 1.25` shows every chart and variant,
  the hard cases included; look at it before changing a chart token.
- Run `tkkit.plot.rules.check_chart(chart)` in `tests/ui/test_charts.py` for every chart the
  product shows, at both window sizes and both scales.

## Step 7: the three tests every product has

Write them with the first tab and extend them with every tab (`references/testing.md`):

- `tests/ui/test_layout.py`: for each tab, drive it through its states (empty, loading, loaded,
  with a notice, no rows, error, after a run, and loaded again with longer names) and call
  `LayoutProbe.assert_stable`. It must be shown red once on a deliberate move, so it is known to see.
- `tests/ui/test_latency.py`: stall while real jobs run and tabs are switched; press feedback;
  table scroll; chart draw. Verdicts go through `judge_reading`: a miss on a quiet machine is
  noted, an outlier beyond the median + 5 standard deviations of its own history fails, a
  reading on a loaded machine is "not shown". Do not loosen a budget to pass and do not skip.
- `tests/ui/test_charts.py`: step 6.

All of them use `tkkit.testing.harness`: the windows are never visible.

## Step 8: the walk and the report

Write the walk of the product in `tools/walk/steps.py` (every tab, every state, both window
sizes), then:

```
python tools/walk/walk.py            # writes report/index.html
```

Open the report and **look at every capture**. The checks prove that nothing moved and
nothing overlaps; only looking shows that a table column is too narrow for its content, that a
row of controls is crowded, or that a capture is of the wrong view. Compare the capture
hashes the report lists: identical hashes for different steps mean the view did not change.
Structure of the report and of a step: `references/walkthrough-report.md`.

## Step 9: the one command, and an independent look

```
python checks/check.py               # tests + watcher + scans + layout + walk; exit 0 or 1
```

Green means: every suite passed, the watcher saw no window, no exception was raised inside a Tk
callback, no process was left running, no scan finding, no layout move, no chart rule violation,
no timing outlier. Run it in the background and wait for it; it takes minutes. (To prove that
the watcher sees, each check shows a 4 x 4 pixel, transparent, click-through probe window for
half a second; it takes no focus.)

Before calling the work done, have someone who did not build it (a reviewer agent, read-only,
started from `agents/reviewer.md`) read the report's captures and the layout code for two
things above all: crowding, and geometry that depends on data. A finding becomes a failing
test or walk step first, then a fix by the modules; then run the check again.

## Building in parallel with subagents

The nine steps are written for one session. When subagents (or a crew of persistent role
agents) are available, the same work is cut into parts that build at the same time, each with
its own paths and a ready entry point:

| entry point | part | owns |
|---|---|---|
| `agents/lead.md` | the session that talks to the owner | `docs/`: requirements, UI spec, contracts, briefs |
| `agents/data.md` | data | `<package>/data/`, `tests/data/` |
| `agents/compute.md` | compute | `<package>/core/`, `tests/core/` |
| `agents/charts.md` | charts | `tkkit/plot/`, chart tests |
| `agents/interface.md` | interface | `<package>/ui/`, `tkkit/widgets|blocks|runtime/`, `tests/ui/` |
| `agents/test.md` | test | `tools/`, `tests/e2e/`, `checks/`, `tkkit/testing/` |
| `agents/reviewer.md` | reviewer, read-only, spawned fresh | nothing |

To dispatch a part: give the subagent the text of its entry point, the brief of the item, and
its owned paths. Steps 0 to 2 (requirements, scaffold, UI spec) and the contracts between parts
are the lead's and come first: agents can only build at the same time against something
written down. Each part proves itself alone with its own command (`python checks/data.py`,
`compute.py`, `charts.py`, `interface.py`, `test.py`), so nobody waits for, or is failed by,
another part's half-built work; the lead runs `python checks/check.py` on the whole. The waves, the shape of a hand-back, and what went wrong in parallel are in
`references/parallel.md`. With agent-crew, `python <skill>/scripts/crew_roles.py --package
<package>` prints the role commands with these owned paths.

## Working method (what kept going wrong when it was skipped)

- **Measure before changing.** A stall or a slow switch gets a probe first (the stall monitor's
  worst ticks, a per-widget cost probe); the fix is at the cause the probe shows.
- **A number without the machine's state is not a number.** Every timing reading carries the
  CPU baseline; readings on a loaded machine prove nothing either way.
- **A capture is evidence only after it is looked at** and its hash differs from its neighbours.
- **A new widget is a new module**, with its guarantee tested, added to the gallery in every
  variant. A one-off inside a tab is where the next layout move comes from.
- **When the user reports something on screen, reproduce it in the walk first**, so the report
  shows it before and after.
- **Record what the user said in their words** in `docs/requirements.md`, and what went wrong
  in `docs/lessons.md` as symptom, cause, rule.

## Reference files

| file | read it when |
|---|---|
| `references/problems.md` | before the first project; when a symptom appears (search it) |
| `references/repo-layout.md` | scaffolding; deciding where a new file goes |
| `references/wireframe.md` | step 1b: the wireframe schema, the review page, feedback files, the loop, the density thresholds, what was not tested in a browser |
| `references/design-template.md` | step 2; any question of size, font, colour, spacing |
| `references/modules.md` | choosing a widget, a variant or a block; before writing a new one |
| `references/charts.md` | any chart: type, legend placement, tick and legend sizes, many points |
| `references/latency.md` | jobs, slicing, tab switching, what each budget means |
| `references/layout-stability.md` | a panel that must show different things in the same room |
| `references/testing.md` | the harness, the watcher, the layout probe, timing verdicts, scans, what a green run can hide |
| `references/parallel.md` | building with subagents or a crew: waves, hand-backs, what went wrong |
| `references/simulation-data.md` | designing presets and truth |
| `references/walkthrough-report.md` | writing walk steps; reading the report |
