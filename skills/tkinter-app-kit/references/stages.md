# Stages, templates and exit gates

The application is built in eleven stages, 0 to 10. Each stage has its purpose, its inputs, the
template files it fills (paths in the scaffolded project), the commands it uses, an **exit gate**
that a script can run, what a **person** must confirm, and the mistakes it prevents. A stage is
done when its gate passes. The next stage does not start before that: a later stage built on an
unfinished one is where the rework came from.

The source is `docs/stages.json` in the project (assets/project/docs/stages.json in the skill).
This file's section "The stages" is its output (`python checks/stage.py --markdown`); when the two
differ, the json is right.

Contents

1. The commands
2. What a gate is: the types
3. Window gates
4. What a person confirms, and what an agent may not do
5. progress.json
6. Changing a stage or a gate
7. Replacing the example
8. The stages

## 1. The commands

All from the project root.

```
python checks/stage.py --status               the table of all stages: done / current / not started,
                                              what blocks the current one and what to do; writes docs/progress.json
python checks/stage.py --stage 3              the gates of stage 3 and of every stage before it, one line each:
                                              PASS / FAIL / SKIP with the reason in words; exit 1 on a FAIL
python checks/check.py --stage 3              the same, through the one command
python checks/stage.py --confirm 3 "words"    record what a person said, dated
python checks/stage.py --stage 8 --windows    also run the gates that open (invisible) Tk windows
```

`--status` has two parts that answer two questions. The table stops at the first stage that is not
done: that one is `current`, later stages are "not started" in the table and in `docs/progress.json`,
whatever their files look like. Below it, every stage's gates are run (windows only up to the current
stage) and each stage gets a line, so that a project whose stages 1 to 5 pass and only wait for the
owner's words is not read as "stage 0":

```
stage 0 Requirements: gates passed 1 of 2; waiting for: requirements-confirmed
stage 1 Scaffold: gates passed 1 of 2; window gates not run: baseline-green
stage 3 UI spec: gates passed 5 of 6; waiting for: spec-confirmed
stage 4 Simulated data: gates passed 4 of 6; waiting for: data-confirmed; failing: sizes-estimated
furthest stage whose automatic gates all pass: 3 (window gates not run: 3; --windows runs them); blocked by confirmations: stage 0 requirements-confirmed, stage 2 wireframe-approved, stage 3 spec-confirmed
```

"Waiting for" are the gates only a person can pass (`confirmed`, `wireframe_approved`); "failing" are
the automatic ones that failed; a window gate not run is named and is not a failure. The summary counts
stages in order and stops at the first one with a failing automatic gate. `--stage N` runs all gates up
to N and does not stop at the first failure, so one run names everything that is missing. All write
`docs/progress.json` (`current` keeps its meaning).

## 2. What a gate is: the types

A gate is a check a script can run. It never asks "is it good"; it asks one of these.

| type | passes when |
|---|---|
| `exists` | every path exists (a glob may match) |
| `filled` | the file is not the untouched template (`docs/.seal.json` holds the hash of each document and each section as scaffolded), holds no placeholder line (`TODO`, `YYYY-MM-DD`, "Paste the first request here", "(list them)"), and each named section has enough words |
| `table_rows` | a section's table has rows whose given column is filled |
| `json_file` | the file is JSON with the keys |
| `grep` | a pattern is in at least one file of the globs (or in none, with `absent`) |
| `command` | the command exits 0, and opens no window |
| `window` | the command exits 0; it is one of the existing check parts and opens invisible Tk windows |
| `wireframe_valid`, `wireframe_answered`, `wireframe_density`, `wireframe_approved` | the latest round of each screen set validates, every earlier comment is answered, no page is over the density thresholds, the owner approved (or said to go on without) |
| `spec_density` | `docs/spec/ui.md` carries every page and region of the approved wireframe, states per page the controls and the main object, and is under the thresholds (`tools/wireframe/spec_density.py`) |
| `acceptance_proofs`, `acceptance_closed` | each acceptance line names a proof that exists; no line is `open` |
| `example_stripped` | no marker of the scaffold's example is left (`tools/scaffold/strip_example.py`), except what `keep_example` in `checks/config.json` keeps with a reason; a scan of comments, no window |
| `confirmed` | a person's words are recorded for the stage |

A failing gate prints its reason in words and a "to do" line. Placeholders belong in the template
files; guidance that should survive filling goes in an HTML comment or a fenced block (a gate does
not read those).

## 3. Window gates

Layout, latency, charts, the walk and the tests themselves need a window. A gate with
`"window": true` (type `window`) holds the command of the existing check part: `check.py --quick`,
`check.py --only layout`, `check.py --only tests`, `check.py --only walk`, `interface.py` (latency),
`charts.py`, `check.py` (all). Without `--windows` they are `SKIP`: printed with the command, not
run, and the stage stays "current" with "window gates not run". It is done only after they have
passed once. Run them in the background and wait; they take minutes, and nothing else may run
timing-sensitive tests on the machine meanwhile (`references/testing.md`).

Gates that need no window run every time and are cheap: files, text, the wireframe tools, the
source scans (`check.py --only scans`), the generator, a seeded test.

## 4. What a person confirms, and what an agent may not do

A `confirmed` gate passes only when `--confirm N "words"` recorded what a person said. The words are
theirs, in their language, not the agent's summary; they are stored with the date in
`docs/progress.json` and, when they decide something, copied to `docs/decisions.md`. An agent
that confirms for the person defeats the gate: the script cannot tell, so the rule is written here
and in `SKILL.md`. When nobody is there to ask, the stage stays open and the report says so.

## 5. progress.json

```json
{"schema": 1, "updated": "2026-03-02", "current": 3,
 "stages": {"0": {"title": "Requirements", "status": "done", "date": "2026-02-20",
                  "passed": ["requirements-filled", "requirements-confirmed"], "failed": [], "skipped": [],
                  "confirmed": [{"date": "2026-02-20", "words": "Yes, those are the tasks, in that order."}]},
            "3": {"title": "UI spec", "status": "current", "date": "", "passed": ["ui-filled"],
                  "failed": ["spec-carries-wireframe"], "skipped": [], "confirmed": []}}}
```

`status` is `done`, `current` or `not started`. `date` is the day the stage first passed. `confirmed`
survives every rerun. The file is committed: it is the project's memory of where it stands.

## 6. Changing a stage or a gate

Edit `docs/stages.json` only; `python checks/stage.py --markdown` gives the text for this
reference. A gate is added when a mistake happened that a script could have caught (put the
mistake in the stage's `prevents`). `tests/kit/test_testing_stage.py` holds that every gate has a
known type, a reason and a fix, and that the sections it names exist in the templates. That test
builds its fixture from a pristine copy of the template documents, `tkkit/testing/fixtures/template_docs/`,
and never reads the project's live `docs/`: filling the requirements, a wireframe round and the spec
does not turn it red. When you change a template document or `stages.json` in the skill's template,
copy the file there too (in the template itself the test fails when the copy differs).

## 7. Replacing the example

The scaffold's application (Data, Explore, Fit and Batch tabs on a simulated table of entities, groups
and features) is there to be read and then replaced. Left in place, it is what a reviewer meets first:
four tabs nobody asked for beside the product's own, and a context bar saying "No data yet - choose a
folder in the Data tab". It also shows in the tests: a project that changes the data format must
rewrite the generator and everything that reads it, and the kit's tests must not break on it.

What is the kit's and stays as it is: `tkkit/` and `tests/kit/` (every test there builds its own fixture;
`tests/kit/test_testing_synth.py` holds only the helpers that do not depend on the example's columns,
and `test_testing_stage.py` works on pristine template documents kept in
`tkkit/testing/fixtures/template_docs/`, never on the project's live `docs/`). Do not edit them to make a
project pass; a kit test that fails on a project's content is a defect of the kit.

What holds the example's data format, in the order to replace it:

| order | files | what is in them | what to do |
|---|---|---|---|
| 1 | `docs/requirements.md`, `docs/spec/contracts.md` | the owner's files and what the layers say to each other | write the real format here first; nothing below is changed before it is written |
| 2 | `tools/synth/generate.py`, `verify.py`, `make_dataset.py` | the generator, its `truth.json`, the awkward files, the presets, `verify` | rewrite for the product's files (`simulation-data.md`); keep the seed variable and `map_keys`, `read_table`, `is_missing`, `sha256`, `list_files` (generic) |
| 3 | `tests/data/test_example_dataset.py` | the tests of the example's generator, truth and `verify` | rewrite beside the generator, named for the product's dataset (`test_<product>_dataset.py`), or delete; the kit's generic helper tests stay in `tests/kit/test_testing_synth.py` |
| 4 | `<package>/data/table.py`, `scan.py`, `store.py`, `<package>/errors.py` | the reader: columns, the missing value, the file kinds, the store | rewrite for the real format; `data/` and `core/` never import tkinter |
| 5 | `tests/data/test_table.py`, `test_store.py`, `test_imports.py`, `fixtures.py`, `test_seeded.py` | the reader's tests against the example's truth | rewrite against the new truth; `test_seeded.py` keeps taking its seed from the variable |
| 6 | `<package>/core/fit.py`, `summary.py`, `tests/core/` | the example's computations and their tests | replace by the product's computations, or delete |
| 7 | `<package>/ui/words.py` | the sentences (the example's are one marked block; the helpers `number`, `percent`, `count`, `folder_name` are generic) | write the product's sentences; the block goes with `strip_example.py` |
| 8 | `<package>/ui/tabs/`, `<package>/ui/jobs/`, `<package>/ui/app.py`, `tools/walk/steps.py`, `tests/ui/test_tabs.py`, `test_batch.py`, `test_latency.py`, `tests/e2e/test_acceptance.py` | the example's window, its work off the Tk thread, its walk, its tests | build the first tab of your own, then `python tools/scaffold/strip_example.py --apply` |

Steps 1 to 7 are stages 0, 3 and 4 and the first tab's data; step 8 is the exit gate of stage 5.

### Stripping the example

```
python tools/scaffold/strip_example.py            a look: what would go (nothing is changed)
python tools/scaffold/strip_example.py --apply    do it; exit 0 when nothing of the example remains
python <skill>/scripts/scaffold.py <folder> --name <package> --strip-example     scaffold and strip at once
```

Every part of the example carries a marker comment: `# tkkit-example: file` at the top of a file that is the
example's as a whole, `# tkkit-example: begin [tab <name>]` ... `# tkkit-example: end` around a block inside a file
of yours (the registration of a tab, the example's sentences in `words.py`, its walk steps and fixtures
in `steps.py`, the chart list of `test_charts.py`). Lines `#| text` after `# tkkit-example: instead` are what
takes a block's place when it is removed (`instead if no own tab`: only when the project has no tab of its
own, so that the window always has one). Register your own tab in `tab_specs` above the marked blocks and
put your own walk steps above theirs.

- A whole file is deleted only while it is byte for byte what the scaffold wrote (`tools/scaffold/example.seal.json`).
  A file you changed is left alone, named (`LEFT ...`) and its registration stays; the exit code is 1 until you
  remove it or keep it.
- With no tab of your own left, a skeleton `<package>/ui/tabs/main.py` is written (one card, one message
  place, the four states in one room), registered and walked, so the window, the walk and `check.py` still
  have a tab. `ui/app.py` becomes a plain shell (no session, no group field, no folder menu); the example's
  data layer (`data/`, `core/`, `tools/synth`, `tests/data`, `tests/core`) is not touched: it is steps 2 to 6
  above, which are yours to replace.
- `tests/ui/test_latency.py` of the example is removed with the rest. The product writes its own
  (`testing.md` section 5 shows its shape; `latency.md` the budgets).
- The test files `test_layout.py` and `test_charts.py` are generic: every tab of the strip must be walked (at
  least `MIN_STATES` states), and `OWN_CHARTS` names your charts.

**Kept on purpose.** An example part that is the product's own now (the Data tab adapted, say) is named in
`checks/config.json` with the reason, which the gate prints:

```json
{"keep_example": {"data": "the product's table of runs is the Data tab, adapted",
                  "wafermeas/ui/jobs/loading.py": "the Data tab's load job"}}
```

A key is a tab's name (its module, its registration and its walk steps) or a path; the reason is at least
three words. When a tab is kept, what it shares (the session, jobs, words, tests) stays with it, and the tests of
the tabs that went may need an edit by hand: the example is one program, and a partial strip is yours to finish.

**The gate.** Stage 5 has the gate `example-stripped` (a scan, no window). It fails while any marker is left and
is not kept, and says which: "the example is still registered next to the product's own tab wafer:
...", or, when no tab of the product's own is there yet, "only the example's tabs and sentences are there".
It passes when nothing is left, or everything left is kept with a reason.

## 8. The stages

### Stage 0: Requirements

Write down what the owner asked for, in their words, with the screen, the data scale and the limits, before anything is made.

- **Inputs:** the owner's first request; the display and its scaling; the real scale of the data; the package limits and Python version
- **Fill:** `docs/requirements.md`
- **Commands:** none
- **Exit gate:**
  - `requirements-filled` (filled): the request, the limits (display, data scale, packages) and the tasks are written, not the template's placeholders
  - `requirements-confirmed` (confirmed): the owner agreed the task list
- **A person confirms:** The owner reads the tasks in section 5 and says they are the tasks, in the order they do them.
- **Mistakes it prevents:**
  - A GUI built on ten rows hides every problem of the real scale.
  - The owner's request is replaced by the agent's summary and then built.
  - Tests run at a display size the owner does not use.

### Stage 1: Scaffold

Copy the project template so that the folder structure, the kit, the checks and the collaboration folders exist and the first check is green before anything is changed.

- **Inputs:** the package name; the window title
- **Fill:** `docs/stages.json`, `docs/progress.json`, `docs/decisions.md`, `docs/briefs/_template.md`
- **Commands:** `python <skill>/scripts/scaffold.py <folder> --name <package> --title "<title>"`; `python checks/check.py --quick`; `python checks/stage.py --status`
- **Exit gate:**
  - `structure` (exists): the kit, the checks and the collaboration folders are in place
  - `baseline-green` (window) (needs a window): the scaffolded project passes its own quick check before any change
- **A person confirms:** nothing (the gates are enough)
- **Mistakes it prevents:**
  - A project started by copying files by hand begins with a missing folder and a stale import.
  - Changes made on a red baseline: nobody knows which failure is new.

### Stage 2: Wireframe

Settle structure, flow and density with the owner on a gray-box page, round by round, before the UI spec is written.

- **Inputs:** docs/requirements.md; the tasks in the order the owner does them
- **Fill:** `docs/wireframes/<set>/round-N/wireframe.json`, `docs/wireframes/<set>/round-N/feedback.json`, `docs/wireframes/<set>/round-N/changes.md`
- **Commands:** `python -m tools.wireframe.render docs/wireframes/<set>`; `python -m tools.wireframe.serve docs/wireframes/<set>`; `python -m tools.wireframe.density <wireframe.json>`; `python -m tools.wireframe.next docs/wireframes/<set>`
- **Exit gate:**
  - `wireframe-valid` (wireframe_valid): the latest wireframe.json of every set follows the schema
  - `wireframe-answered` (wireframe_answered): every comment of an earlier round is answered done / not done, with the reason
  - `wireframe-density` (wireframe_density): no page is over the density thresholds (controls, depth, main object share, duplicate labels)
  - `wireframe-approved` (wireframe_approved): the owner approved the latest round, or said to go on without
- **A person confirms:** The owner approves the round in the page (recorded in feedback.json), or says in words to go on without a wireframe (recorded with --confirm 2).
- **Mistakes it prevents:**
  - A wrong structure found after the tkinter code is written.
  - A comment on the page that the next round silently ignores.
  - A page with forty controls approved because nobody counted.

### Stage 3: UI spec

Write what the window shows in every state, the design tokens, the acceptance lines and the contracts, with the approved wireframe's regions merged in, so that no part is built against a guess.

- **Inputs:** the approved wireframe.json; docs/requirements.md; references/design-template.md; references/layout-rules.md
- **Fill:** `docs/spec/ui.md`, `docs/spec/design.md`, `docs/spec/contracts.md`, `docs/spec/acceptance.md`
- **Commands:** `python -m tools.wireframe.to_spec <approved wireframe.json>`; `python -m tools.wireframe.spec_density <approved wireframe.json> docs/spec/ui.md`
- **Exit gate:**
  - `ui-filled` (filled): the tabs section is written, with the four states of every region
  - `design-filled` (filled): the density per tab at the smallest window is designed, and every threshold set on simulated data is listed as not yet shown on real data
  - `contracts-filled` (filled): the calls between data, computation and interface are written
  - `acceptance-written` (table_rows): each task of the requirements has at least one acceptance line
  - `spec-carries-wireframe` (spec_density): the spec has every page and region of the approved wireframe, states per page the controls and the main object, and stays under the density thresholds
  - `spec-confirmed` (confirmed): the owner agreed the spec
- **A person confirms:** The owner reads the spec's page list (each page's main object and what comes later) and says it is what they want built.
- **Mistakes it prevents:**
  - The spec drifts from the wireframe the owner approved, and the built app is crowded.
  - A panel whose four states cannot be written in the same room moves when data arrives.
  - Two parts built against each other's guess, with no contract written.
  - A threshold chosen on simulated data presented as a finding.

### Stage 4: Simulated data

Make data at the real scale, with its truth, awkward files and a seed that can be changed, and estimate sizes and times at the real scale before a storage format is chosen.

- **Inputs:** the data scale of docs/requirements.md; the real image size, rows and sites the owner gave
- **Fill:** `tools/synth/generate.py`, `tools/synth/seeds.py`, `tests/data/test_seeded.py`, `docs/spec/design.md`
- **Commands:** `python tools/synth/make_dataset.py --out sample_data --preset real --seed 1`; `python tools/synth/verify.py sample_data`; `APP_SEED=<a seed nobody looked at> python -m unittest tests.data.test_seeded`
- **Exit gate:**
  - `seed-variable` (grep): the generator takes its seed from an environment variable
  - `synth-runs` (command): the generator writes a dataset and reads it back against its truth
  - `seeded-test` (grep): at least one test takes its seed from the variable
  - `seeded-test-passes` (command): the example seeded test passes
  - `sizes-estimated` (filled): the sizes and times are estimated at the real scale (real image size x rows x sites) before a storage format is chosen
  - `data-confirmed` (confirmed): the owner said what the simulation gets wrong
- **A person confirms:** The owner says what the real data looks like that the simulation gets wrong; each answer becomes a preset or a line in the spec.
- **Mistakes it prevents:**
  - Tests pass on the seed the author looked at and nowhere else.
  - A storage format chosen before anybody multiplied the real image size by the real count.
  - Tests that assert against the application's own output agree with a wrong application.
  - A derived file written into the user's data folder.

### Stage 5: Shell and tabs

Build the application shell and each tab from the kit's blocks, one tab at a time, each with its states and its probe widgets.

- **Inputs:** docs/spec/ui.md; docs/spec/contracts.md; references/modules.md
- **Fill:** `{package}/ui/app.py`, `{package}/ui/tabs/<tab>.py`, `{package}/ui/words.py`, `tools/walk/steps.py`
- **Commands:** `python -m <package>`; `python -m tkkit.gallery`; `python tools/scaffold/strip_example.py [--apply]`; `python checks/check.py --only layout`
- **Exit gate:**
  - `tabs-exist` (exists): the shell and its tab modules exist
  - `probe-widgets` (grep): tabs declare the named containers whose geometry must not move
  - `scans-clean` (command): the source scans find no tkinter in data/core, no stray window, no literal size
  - `example-stripped` (example_stripped): the example tabs and the example's context sentences are not left beside the product's own tabs
  - `layout-stable` (window) (needs a window): no named widget moved between states at either window size
  - `captures-stage-5` (exists): the screens of this stage are kept for the person to look at
  - `tabs-confirmed` (confirmed): a person looked at the captures
- **A person confirms:** The owner looks at the captures of the stage in docs/captures/stage-5 and says the tabs are what the wireframe promised.
- **Mistakes it prevents:**
  - A tab built from a one-off widget instead of a block, which is where the next layout move comes from.
  - Controls shown and hidden by grid() so that the layout jumps.
  - A tab with no probe widgets, so the layout test sees nothing.
  - The scaffold's example tabs left beside the product's own, and a context bar saying 'No data yet - choose a folder in the Data tab' over a product that has no Data tab.

### Stage 6: Background jobs

Move every action over one frame off the Tk thread, with a key so the latest wins, progress, cancel and a press feedback, and prove the stall budget.

- **Inputs:** the slowest computations of docs/requirements.md; references/latency.md
- **Fill:** `{package}/ui/jobs/<job>.py`, `tests/ui/test_latency.py`
- **Commands:** `python checks/interface.py`
- **Exit gate:**
  - `jobs-exist` (exists): jobs and the latency test exist
  - `jobs-use-keys` (grep): jobs are submitted with a key so that the latest request wins
  - `latency-budget` (window) (needs a window): stall p99 under 50 ms and never over 100 ms while real jobs run
- **A person confirms:** nothing (the gates are enough)
- **Mistakes it prevents:**
  - The window freezes while a file is read or a fit runs.
  - A job function that cannot be pickled, found when the process pool is first used.
  - A budget loosened to pass instead of the cause found.

### Stage 7: Charts

Draw each chart with the kit's chart classes, legend outside, bands reserved, and run the chart rules at both window sizes and scales.

- **Inputs:** references/charts.md; docs/spec/ui.md section 5
- **Fill:** `tests/ui/test_charts.py`, `{package}/ui/tabs/<tab>.py`
- **Commands:** `python checks/charts.py`; `python -m tkkit.plot.gallery --size 1280x775 --scale 1.25`
- **Exit gate:**
  - `chart-test` (grep): the chart rule check runs on every chart of the product
  - `chart-rules` (window) (needs a window): no chart rule is broken
  - `captures-stage-7` (exists): the charts' screens are kept for a person to look at
  - `charts-confirmed` (confirmed): a person looked at the charts
- **A person confirms:** A person looks at each chart's capture in docs/captures/stage-7 and says nothing lies over the data and the text is readable.
- **Mistakes it prevents:**
  - A legend or caption over the data.
  - Tick labels that overlap, or a chart that jumps when its legend gets a longer name.
  - Matplotlib imported although the limits said no.

### Stage 8: Tests

Have the three tests every product has, a test of every acceptance line, and the tests on random data rerun on seeds nobody looked at, all without a visible window.

- **Inputs:** docs/spec/acceptance.md; references/testing.md
- **Fill:** `tests/ui/test_layout.py`, `tests/ui/test_latency.py`, `tests/ui/test_charts.py`, `tests/e2e/`, `tests/data/test_seeded.py`
- **Commands:** `python checks/check.py`; `APP_SEED=<unseen> python -m unittest discover -s tests/data -t .`
- **Exit gate:**
  - `three-tests` (exists): layout, latency and chart tests exist
  - `tests-are-unseen` (grep): the window tests use the harness, so no window is visible
  - `no-bare-window` (grep): no test creates a Tk() or Toplevel() outside the harness
  - `acceptance-proofs` (acceptance_proofs): every acceptance line names a proof that exists
  - `tests-green` (window) (needs a window): every suite passes, the watcher saw no window, no timing outlier
- **A person confirms:** nothing (the gates are enough)
- **Mistakes it prevents:**
  - A test that pops a window over the user's work.
  - A layout test that was never shown red, so nobody knows it can see.
  - An acceptance line with no proof, or a proof that names a file that does not exist.

### Stage 9: Walk and report

Walk every tab in every state at both sizes, look at every capture, and close or waive every acceptance line.

- **Inputs:** tools/walk/steps.py; references/walkthrough-report.md
- **Fill:** `tools/walk/steps.py`, `report/index.html`, `docs/captures/`, `docs/spec/acceptance.md`
- **Commands:** `python tools/walk/walk.py`
- **Exit gate:**
  - `walk-runs` (window) (needs a window): every step ran, every expect held, the layout and chart rules passed
  - `report-exists` (exists): the report was written
  - `acceptance-closed` (acceptance_closed): every acceptance line is proved, noted or waived (with who decided)
  - `walk-confirmed` (confirmed): a person looked at every capture
- **A person confirms:** A person says they looked at every capture and that the hashes of different steps differ.
- **Mistakes it prevents:**
  - A capture filed as 'loaded' of a window that never loaded.
  - A table column too narrow for its content, seen by nobody.
  - An acceptance line left open at delivery.

### Stage 10: Delivery and independent review

Have someone who did not build it read the captures and the layout code, rerun the decisive tests themselves, and deliver with an honest list of what was not done or not shown on real data.

- **Inputs:** agents/reviewer.md; docs/decisions.md; docs/briefs/
- **Fill:** `docs/briefs/review-<n>.md`, `docs/decisions.md`, `README.md`
- **Commands:** `python checks/check.py`; `python checks/stage.py --status`
- **Exit gate:**
  - `review-brief` (filled): a review brief exists and names the decisive tests the reviewer reran themselves
  - `decisions-recorded` (grep): at least one dated decision with the owner's words is recorded
  - `final-check` (window) (needs a window): the one command is green
  - `delivery-confirmed` (confirmed): the owner accepted and the reviewer reran the tests
- **A person confirms:** The owner accepts the delivery, and the reviewer's words say which tests they reran.
- **Mistakes it prevents:**
  - A reviewer who read the builder's summary and not the code.
  - A decision remembered by nobody a month later.
  - A threshold set on simulated data delivered as if shown on real data.
