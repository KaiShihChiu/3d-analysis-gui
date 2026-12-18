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
7. The stages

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

`--status` stops at the first stage that is not done: later stages are "not started", whatever
their files look like. `--stage N` runs all gates up to N and does not stop at the first failure, so
one run names everything that is missing. Both write `docs/progress.json`.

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
known type, a reason and a fix, and that the sections it names exist in the templates.

## 7. The stages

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
- **Commands:** `python -m <package>`; `python -m tkkit.gallery`; `python checks/check.py --only layout`
- **Exit gate:**
  - `tabs-exist` (exists): the shell and its tab modules exist
  - `probe-widgets` (grep): tabs declare the named containers whose geometry must not move
  - `scans-clean` (command): the source scans find no tkinter in data/core, no stray window, no literal size
  - `layout-stable` (window) (needs a window): no named widget moved between states at either window size
  - `captures-stage-5` (exists): the screens of this stage are kept for the person to look at
  - `tabs-confirmed` (confirmed): a person looked at the captures
- **A person confirms:** The owner looks at the captures of the stage in docs/captures/stage-5 and says the tabs are what the wireframe promised.
- **Mistakes it prevents:**
  - A tab built from a one-off widget instead of a block, which is where the next layout move comes from.
  - Controls shown and hidden by grid() so that the layout jumps.
  - A tab with no probe widgets, so the layout test sees nothing.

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

