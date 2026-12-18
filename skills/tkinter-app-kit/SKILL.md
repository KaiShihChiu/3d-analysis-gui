---
name: tkinter-app-kit
description: Lead someone stage by stage, each stage with its template and its exit gate, from a requirement to a complete, well-organised tkinter desktop application, with the code bundled - a vendorable kit (tkkit) of design tokens, widgets and their variants, layout blocks, Canvas charts with correct legend placement and tick/legend sizes, a background job system, pure helpers (settings fingerprint, batch result), plus automated checks (tests that never show a window, a layout-stability probe, chart rule checks, timing budgets, source scans, a stage-gate runner that writes progress.json), a simulated dataset generator with truth and a seed variable, a wireframe review loop, and an HTML walk-through report. Use this skill whenever the task is to create, extend, restyle, test or debug a tkinter / ttk GUI - a data tool, dashboard, experiment recorder, viewer, internal desktop app - especially when the user says tkinter, Tk, ttk, Canvas chart, "no matplotlib / no Qt", "standard library only", GUI 延遲, 卡頓, 版面跳動, layout shift, legend 蓋住圖, 字太小, tick labels overlap, 切 tab 很慢, 測試視窗跳到前景, or asks for a GUI in Python under package limits. Use it before writing the first widget, not after the problems show.
---

# tkinter-app-kit

A tkinter application goes wrong in the same few ways every time: the window freezes while work
runs, panels jump when data arrives, legends cover the data, text is cut or tiny on a scaled
display, tests pop windows over the user's work, a page grows forty controls, and nobody notices
until a person looks. This skill is the method and the code that came out of building one such
application and meeting all of them. The work goes in **eleven stages, 0 to 10**; each has a
template to fill and an **exit gate** that a script runs. Do not start a stage before the one
before it passes its gate.

What is bundled (copied into the project by stage 1):

| piece | where | what it gives |
|---|---|---|
| stages and gates | `docs/stages.json`, `checks/stage.py`, `references/stages.md` | the stages, their templates and exit gates; `--status`, `--stage N`, `--confirm`; `docs/progress.json` |
| design template | `tkkit/theme.py`, `references/design-template.md`, `references/layout-rules.md` | tokens for scale, fonts, colours, spacing, chart sizes; the layout rules with how each is checked |
| modules and variants | `tkkit/widgets/` | Card, Slot, FixedLabel, Segmented, VirtualTable, StatusBar, ... each with variants |
| blocks | `tkkit/blocks/` | the app shell with a tab stack, TabBase, five panel templates |
| charts | `tkkit/plot/` | scatter, line, bar, box, histogram, heatmap on Canvas; legend outside; thinned ticks |
| job system | `tkkit/runtime/` | threads + process pool, latest-wins keys, cancel, progress, stall monitor |
| pure patterns | `tkkit/core/` | settings fingerprint, batch result model (no Tk) |
| automated checks | `tkkit/testing/`, `checks/check.py` | invisible test windows, window watcher, layout probe, chart rules, timing judge, scans |
| simulated data | `tools/synth/` | datasets at real scale with `truth.json`; the seed from `APP_SEED` |
| walk-through report | `tools/walk/` | every tab in every state, captured and measured, as one HTML page |
| wireframe review loop | `tools/wireframe/` | gray-box HTML wireframe, comments, rounds, approval, spec skeleton, density of wireframe and spec |
| collaboration folders | `docs/` | requirements, wireframes, spec, briefs, decisions, captures, progress |

Read `references/problems.md` once before the first project: it is the catalogue of what went
wrong (symptom, cause, rule, which check catches it). The rules below are its summary.

## The seven rules

1. **The Tk thread never waits.** Work over one frame goes to a job; results are polled with a
   time budget; long draws are sliced. Budgets: stall p99 under 50 ms and never over 100 ms.
2. **A layout does not move when data comes in.** Same geometry when empty, loading, loaded and
   in error, and when a step changes or a job runs. Reserve room; cut text with an ellipsis and a
   tooltip; notices go in slots or overlays; size table columns once.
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

## The stages

```
python checks/stage.py --status              where the project is (`current`), what blocks it; per stage "gates passed n of m; waiting for: ..."; how far the automatic gates reach; writes docs/progress.json
python checks/stage.py --stage N             the gates of stage N and every stage before it: PASS / FAIL / SKIP, each with its reason
python checks/stage.py --confirm N "words"   record what a person said, in their words
python checks/stage.py --stage N --windows   also the gates that need a window (the existing check parts; minutes)
```

| stage | name | fills | exit gate (summary) | a person confirms |
|---|---|---|---|---|
| 0 | requirements | `docs/requirements.md` | request, limits and tasks written, not the template | the task list |
| 1 | scaffold | the project folder | structure present; `check.py --quick` green | |
| 2 | wireframe | `docs/wireframes/<set>/round-N/` | valid, every comment answered, density under thresholds, approved | approval |
| 3 | UI spec | `docs/spec/` (ui, design, contracts, acceptance) | spec carries the wireframe's regions, per page controls and main object, under thresholds | the page list |
| 4 | simulated data | `tools/synth`, `tests/data/` | generator and verify run; seed variable; sizes estimated at real scale | what the simulation gets wrong |
| 5 | shell and tabs | `<package>/ui/` | tabs with `probe_widgets`, scans clean, the example's tabs gone or kept with a reason, layout stable | the captures |
| 6 | background jobs | `<package>/ui/jobs/` | jobs with keys; stall budget | |
| 7 | charts | `tests/ui/test_charts.py` | chart rules clean | the captures |
| 8 | tests | `tests/` | the three tests; harness only; every acceptance line proved; seeded | |
| 9 | walk and report | `tools/walk/steps.py`, `report/` | walk passes; no acceptance line open | looked at every capture |
| 10 | delivery and review | `docs/briefs/review-N.md`, `docs/decisions.md` | review reran the tests; decisions recorded; `check.py` green | the owner accepts |

Every stage's purpose, inputs, files, commands, gates (with the reason of each), what a person
confirms and the mistakes it prevents are in `references/stages.md` (made from `docs/stages.json`,
the single source). **A person's confirmation is theirs**: record their words with `--confirm`;
never record your own. When nobody can be asked, the stage stays open and the report says so.
Each piece of delegated work gets a brief (`docs/briefs/_template.md`); each decision the owner
makes goes into `docs/decisions.md` with their words.

### Stage 0: ask before building

Ask the user (once, together) what cannot be found in the repository:

- The display: resolution and scaling (for example 2048x1152 at 125 %), the smallest window.
- The scale of the data, **real**: rows per table, points per chart, files per folder, image size,
  sites per wafer, how long the slowest computation takes. A GUI built on ten rows hides every problem.
- The package limits (often: tkinter, the standard library, numpy, pandas, Pillow) and the Python version.
  The kit itself needs only the standard library.
- Whether the user works on the same machine while tests run (then nothing may take the foreground).

Write the answers into `docs/requirements.md` in the user's words.

### Stage 1: scaffold

```
python <skill>/scripts/scaffold.py <target folder> --name <package> --title "<window title>"
python checks/check.py --quick        # in the target: must be green before anything is changed
python checks/stage.py --status
```

`scaffold.py ... --strip-example` also removes the example's tabs at once (a skeleton tab is left); otherwise
build your first tab above the marked example blocks and run `python tools/scaffold/strip_example.py --apply`
(stage 5 has a gate for it). The kit's tests never read the project's `docs/` or the example's columns, so
filling the docs or changing the data format does not turn them red; what holds the example's format and the
order to replace it is in `references/stages.md`, "Replacing the example".

The layout, the collaboration folders and why they are cut that way: `references/repo-layout.md`.
Keep `data/` and `core/` free of tkinter; keep everything that runs off the Tk thread in `ui/jobs/`.

### Stage 2: the wireframe loop (offer it before the UI spec)

For a product with several tabs, or a tab with several panels, offer a quick HTML wireframe; the
user can say no (record their words with `--confirm 2`). It is one `wireframe.json` and a browser
page, not tkinter (method, schema and page: `references/wireframe.md`).

```
python -m tools.wireframe.render docs/wireframes/<set>     # all rounds -> one index.html to open
python -m tools.wireframe.serve  docs/wireframes/<set>     # optional: 127.0.0.1 only; Submit saves feedback.json
python -m tools.wireframe.next   docs/wireframes/<set>     # round N+1 + changes.md, after the feedback
python -m tools.wireframe.density <wireframe.json>         # controls, depth, main object's share, duplicates
```

Write `round-1/wireframe.json` from the requirements: a sequence of work is `steps`, every page names
its `main` object (rules: `references/layout-rules.md`). Round N+1 comes with `changes.md` answering
**every** comment `done` or `not done` with the reason. Nothing is built until a round is approved.

### Stage 3: write the UI spec before the UI

`python -m tools.wireframe.to_spec <approved wireframe.json>` gives the skeleton: merge it into
`docs/spec/ui.md` section 3 (each page with its main object, controls, share and regions) and fill the
purposes. Per panel, **its four states**: empty, loading, loaded, error, each saying what is shown *in
the same room*; a panel that cannot be written so will move. Then the budgets and the two window sizes.

Fill `docs/spec/design.md` (`references/design-template.md`): tokens, chart sizes, density per tab at
the smallest window, **what comes later** per page (room is kept), and every threshold set on simulated
data under "not yet shown on real data". Turn each task of the requirements into numbered lines of
`docs/spec/acceptance.md` (one sentence each, proved by a test or a walk step with a number), and write the
calls between data, computation and interface into `docs/spec/contracts.md`. The gate checks the spec
against the wireframe: `python -m tools.wireframe.spec_density <wireframe.json> docs/spec/ui.md`.

### Stage 4: simulated data first

```
python tools/synth/make_dataset.py --out sample_data --preset real --seed 1
python tools/synth/verify.py sample_data
```

Adapt `tools/synth` to the product's files (`references/simulation-data.md`): the real scale, the awkward
files (empty, one row, text in a number column, duplicate keys, renamed columns, a huge file), and
`truth.json`. Tests assert against truth, never against the application's own output. Estimate sizes and
times at the real scale before a storage format is chosen (`references/working-method.md`). Ask what real
data looks like that the simulation gets wrong; each answer becomes a preset.

### Stage 5: the shell and the tabs, from blocks

- The shell is `tkkit.blocks.AppShell`: menu, context bar, tab stack, status bar, the job poll loop. No
  `ttk.Notebook` panes for content: mapping a pane again costs time per widget on every switch.
- A tab subclasses `TabBase` and is assembled from the panel templates of `references/modules.md`. Pick the
  variant from the catalogue before writing a widget: `python -m tkkit.gallery`.
- Every tab declares `probe_widgets()`: the named containers whose geometry must not move.
- Text built from data goes through `ui/words.py` into a `FixedLabel` or a `Slot`. Nothing is shown by
  `grid()` and hidden by `grid_remove()` outside these modules (a scan fails the check).
- Build one tab at a time; copy its walk captures to `docs/captures/stage-5/` and ask a person to look.
- Take the example away when the first tab of your own stands: `python tools/scaffold/strip_example.py`
  (a look) then `--apply`. A project that keeps Data, Explore, Fit and Batch beside its own tab, and a context
  bar that says "choose a folder in the Data tab", fails the stage-5 gate `example-stripped`, unless
  `keep_example` in `checks/config.json` says why a part stays.
- A status line's colour comes with its sentence: `words.status(sentence, *problems)` gives `(text, kind)`.

### Stage 6: move work off the Tk thread

Per action: under one frame (do it), I/O (thread job), CPU (process job: a picklable top-level function in
`ui/jobs/`). Use a `key` so the latest request wins and the older one is cancelled. Show the press at once
(`Card.busy()`), the result when it comes. Many items one after another: `tkkit.core.batch`.
Details and measured costs: `references/latency.md`.

### Stage 7: charts

Choose the chart and variant in `references/charts.md`. Legend `right` by default, `bottom` in a narrow
column, `none` with a caption naming the series; never inside the plot. Reserve the bands (`reserve=True`;
a `ChartPanel` does it). Sizes are `ChartStyle` tokens in points. Above the raster threshold the chart draws
an image; above `point_cap` (400,000) it samples and says "showing N of M" itself; bin a histogram in the
job. `python -m tkkit.plot.gallery --size 1280x775 --scale 1.25` shows every chart and variant. Run
`tkkit.plot.rules.check_chart(chart)` in `tests/ui/test_charts.py` at both window sizes and both scales.

### Stage 8: the tests every product has

`tests/ui/test_layout.py` (every tab through its states; `LayoutProbe.assert_stable`; shown red once on a
deliberate move), `tests/ui/test_latency.py` (stall while real jobs run and tabs switch; verdicts through
`judge_reading`; never loosen a budget to pass), `tests/ui/test_charts.py`; all through
`tkkit.testing.harness` so no window is visible (`references/testing.md`). Tests on random data take
their seed from `APP_SEED` and are rerun on seeds you did not look at. Every acceptance line names its proof.

### Stage 9: the walk and the report

Write the walk in `tools/walk/steps.py` (every tab, every state, both window sizes), then
`python tools/walk/walk.py` (writes `report/index.html`). **Look at every capture**: checks prove
nothing moved or overlaps; only looking shows a column too narrow for its content, a crowded row, a
capture of the wrong view. Identical hashes for different steps mean the view did not change.
Structure of the report: `references/walkthrough-report.md`.

### Stage 10: the one command, and an independent look

`python checks/check.py` (tests + watcher + scans + layout + walk; exit 0 or 1). Green means: every suite
passed, the watcher saw no window, no exception inside a Tk callback, no process left running, no scan
finding, no layout move, no chart rule violation, no timing outlier. Run it in the background and wait.
Then someone who did not build it (`agents/reviewer.md`, spawned fresh) reads the captures and the layout
code for crowding and data-dependent geometry, **and reruns the decisive tests on their own seeds**. A
finding becomes a failing test or walk step first, then a fix. Deliver with a list of what was not done
and what is not yet shown on real data.

## Building in parallel with subagents

When subagents (or a crew of persistent role agents) are available, the work is cut into parts that
build at the same time, each with its own paths and a ready entry point:

| entry point | part | owns |
|---|---|---|
| `agents/lead.md` | the session that talks to the owner | `docs/`: requirements, wireframes, spec, contracts, briefs, decisions |
| `agents/data.md` | data | `<package>/data/`, `tests/data/` |
| `agents/compute.md` | compute | `<package>/core/`, `tests/core/` |
| `agents/charts.md` | charts | `tkkit/plot/`, chart tests |
| `agents/interface.md` | interface | `<package>/ui/`, `tkkit/widgets|blocks|runtime/`, `tests/ui/` |
| `agents/test.md` | test | `tools/`, `tests/e2e/`, `checks/`, `tkkit/testing/` |
| `agents/reviewer.md` | reviewer, spawned fresh | nothing (reruns what its brief names) |

Stages 0 to 3 and the contracts are the lead's and come first: agents can only build at the same time
against something written down. Dispatch with the entry point's text, a brief from `docs/briefs/_template.md`
and the owned paths. Each part proves itself alone (`python checks/data.py`, `compute.py`, `charts.py`,
`interface.py`, `test.py`); the lead runs `python checks/stage.py --stage N` and `check.py` on the whole.
Waves, hand-backs and what went wrong: `references/parallel.md`. With agent-crew,
`python <skill>/scripts/crew_roles.py --package <package>` prints the role commands.

## Working method (what kept going wrong when it was skipped)

- **Measure before changing.** A stall or slow switch gets a probe first; the fix is at the cause it shows.
- **A number without the machine's state is not a number.** Every timing reading carries the CPU baseline.
- **A capture is evidence only after it is looked at** and its hash differs from its neighbours.
- **A new widget is a new module**, with its guarantee tested, in the gallery in every variant.
- **When the user reports something on screen, reproduce it in the walk first**, so the report shows before and after.
- **Record what the user said in their words** (`docs/requirements.md`, `docs/decisions.md`) and what went
  wrong in `docs/lessons.md` as symptom, cause, rule.
- **Seeds:** tests on random simulated data take the seed from `APP_SEED` (`tools/synth/seeds.py`) and are
  rerun on seeds the author did not look at.
- **Real scale first:** ask the real image size, rows and sites and multiply before a storage format is chosen.
- **Not yet shown on real data:** a threshold set on simulated data is marked so in the spec and the report.
- **Derived files** the app writes go under the workspace, never into the user's data folders.
- **Reviewers rerun** the decisive tests themselves; they do not read the builder's numbers.

Detail, patterns and checks: `references/working-method.md`.

## Reference files

| file | read it when |
|---|---|
| `references/stages.md` | any stage: its template, commands, gate, confirmation, mistakes; the gate types |
| `references/problems.md` | before the first project; when a symptom appears (search it) |
| `references/repo-layout.md` | scaffolding; where a new file goes; the collaboration folders |
| `references/wireframe.md` | stage 2: the schema, the review page, feedback files, the loop, the density thresholds |
| `references/layout-rules.md` | stages 2 and 3: what goes where and how much, each rule with why and how it is checked |
| `references/design-template.md` | stage 3; any question of size, font, colour, spacing |
| `references/working-method.md` | seeds, real-scale estimates, "not yet shown on real data", derived files, reviews |
| `references/modules.md` | choosing a widget, a variant or a block; the patterns (fingerprint, batch); the step bar, image view, batch table and their panels; places for what is not a module yet |
| `references/charts.md` | any chart: type, legend placement, tick and legend sizes, many points |
| `references/latency.md` | jobs, slicing, tab switching, what each budget means |
| `references/layout-stability.md` | a panel that must show different things in the same room |
| `references/testing.md` | the harness, the watcher, the layout probe, timing verdicts, scans, what a green run can hide |
| `references/parallel.md` | building with subagents or a crew: waves, hand-backs, what went wrong |
| `references/simulation-data.md` | designing presets and truth |
| `references/walkthrough-report.md` | writing walk steps; reading the report |
