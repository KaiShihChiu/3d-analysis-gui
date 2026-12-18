# Repository layout of a tkinter application built with the kit

`scripts/scaffold.py <folder> --name <package>` creates this tree. Keep it: the check script, the
walk and the scans find things by these places, and a person finds them there too.

The script copies the template and gives its example package `app` the product's name. It
rewrites what names the package outside the kit: `import app` and `from app...`, also where a
docstring or a comment shows one, `app.<module>` strings, `python -m app`, `app/<path>` in
texts. A file's name is not the package: `"app.py"` stays (`FILE_SUFFIXES` in the script). It
leaves out what belongs to a run: caches, the report, the budget history. The copy's
`python checks/check.py --quick` passes before anything is changed. The checks and the walk
write no bytecode (`sys.dont_write_bytecode`), so a run leaves no `__pycache__` in the tree.

```
<repo>/
├── <package>/                  the product: python -m <package> [--data <folder>] [--stall-report]
│   ├── __main__.py             parses arguments, builds the shell, nothing else
│   ├── data/                   loading, parsing, stores. Never imports tkinter.
│   ├── core/                   computation (models, statistics). Never imports tkinter or data's GUI callers.
│   └── ui/
│       ├── app.py              the shell: tkkit.blocks.AppShell + this product's context bar and tabs
│       ├── tabs/               one module per tab: a TabBase subclass built from blocks
│       │   ├── __init__.py     the tab list, in order
│       │   └── <tab>.py
│       ├── jobs/               the functions that run off the Tk thread (picklable, top level)
│       ├── dialogs.py          modal windows (each centred on its parent, never larger than the screen)
│       └── words.py            every user-facing sentence that is built from data, in one place
│
├── tkkit/                      the kit, vendored: edit it when the product needs it, keep its tests green
│   ├── theme.py                design tokens: scale, fonts, colours, spacing, ttk styles
│   ├── runtime/                jobs.py (threads + process pool), stall.py, tkthread.py
│   ├── widgets/                the modules: card, slot, fixedlabel, segmented, virtualtable, statusbar, stepbar, imageview, batchtable, ...
│   ├── blocks/                 the compositions: shell, tabbase, the panel templates (filter, chart, form, master-detail, result pages, stepped, batch)
│   ├── core/                   pure Python helpers (no tkinter): fingerprint.py (settings fingerprint), batch.py (batch result)
│   ├── plot/                   charts on tk.Canvas: core, style, ticks, palette, scatter, line, bar, box,
│   │                           histogram, heatmap, rules (the chart rule check), gallery
│   ├── testing/                harness, watch, timing, layout, capture, scans, report
│   └── gallery.py              python -m tkkit.gallery: every module and variant on one window
│
├── tests/
│   ├── kit/                    the kit's own tests (leave them; they prove the guarantees after an edit)
│   ├── data/  core/            package tests: no window at all; data/test_seeded.py: the seed-from-environment pattern
│   ├── ui/                     one test module per tab + the three that every product has:
│   │   ├── test_layout.py      the geometry of every tab in every state at both window sizes
│   │   ├── test_latency.py     stall while jobs run, tab switch, press feedback, table scroll, chart draw
│   │   └── test_charts.py      tkkit.plot.rules.check_chart on every chart the product shows
│   └── e2e/                    acceptance: the walk of a whole task on the simulated data, against truth
│
├── tools/
│   ├── synth/                  make_dataset.py, verify.py, seeds.py (the APP_SEED pattern), presets; writes data + truth.json
│   ├── walk/                   walk.py, steps.py (the product's scripted walk); writes report/index.html;
│                               demo_app.py (a demo window with its own steps, for the walk's tests)
│   ├── scaffold/               strip_example.py (removes the example's tabs, jobs, tests, walk steps; stages.md
│   │                           "Replacing the example") and example.seal.json (written by scaffold.py)
│   └── wireframe/              the wireframe review loop (no tkinter): render, serve, next, to_spec, density, spec_density;
│                               docs/wireframes/<set>/round-N/ holds each round, index.html all of them
│
├── checks/
│   ├── check.py                the one command: tests in the background with the window watcher,
│   │                           scans, layout, walk, report; exit 0 or 1; `--stage N` hands over to stage.py
│   ├── stage.py                the stages and their exit gates: --status, --stage N, --confirm N "words"
│   └── data.py compute.py charts.py interface.py test.py     one command per part
│
├── docs/                       the collaboration folders: what was asked, drawn, specified, delegated, decided, seen
│   ├── requirements.md         what the owner said, in their words, dated; and the limits        (stage 0)
│   ├── wireframes/<set>/       round-N/wireframe.json, feedback.json, changes.md; index.html      (stage 2)
│   ├── spec/                   the specification                                                  (stages 3 and 4)
│   │   ├── ui.md               the window, each tab with its states, the budgets, the sizes; the wireframe's regions merged in
│   │   ├── acceptance.md       numbered lines a test or the walk proves
│   │   ├── design.md           the design template filled in: tokens, chart sizes, densities, thresholds not yet
│   │   │                       shown on real data, sizes and times at the real scale
│   │   └── contracts.md        the calls between data, computation and interface
│   ├── briefs/                 one file per piece of delegated work (_template.md: goal, owned paths, done means, hand-back)
│   ├── decisions.md            D-1, D-2 ...: dated, with the person's words, what changed, when to revisit
│   ├── captures/stage-N/       the screens a person looked at, per stage
│   ├── stages.json             the stages and their exit gates (the single source; references/stages.md is made from it)
│   ├── progress.json           written by checks/stage.py: per stage its status, date, what passed, what a person said
│   ├── .seal.json              written by the scaffold: the hash of each template document, so a gate knows an untouched one
│   └── lessons.md              what went wrong and the rule that came of it (written when the first thing goes wrong)
│
├── sample_data/                git-ignored: `make_dataset.py --preset real` output for trying by hand
├── report/                     git-ignored: the last walk's HTML report and captures
├── .budget_history.json        git-ignored: quiet timing readings of this machine
└── .gitignore
```

## Why it is cut this way

- **`data/` and `core/` never import tkinter.** They are tested without a window, run in the
  process pool, and stay fast to test. A scan fails the check when they do.
- **`ui/jobs/` holds what runs off the Tk thread.** A process-pool function must be importable at
  top level and take plain data; keeping these apart makes that visible, and keeps tab modules
  to building and drawing.
- **`ui/words.py`.** Sentences built from data change length. Having them in one place lets a
  test feed the longest plausible values and check each against the room its label has.
- **`tkkit/` is vendored, not installed.** The limits of such projects (standard library plus a
  few packages, often offline) rule out a dependency, and a product always needs one change to
  one widget. The kit's tests come along so the change is proved.
- **`tests/ui/test_layout.py`, `test_latency.py`, `test_charts.py` exist from the first tab.**
  These three catch the defects that a look at one screenshot does not: movement between
  states, stalls under jobs, and text over plots.
- **`tools/synth` before the first tab.** A GUI built on three rows hides every problem of
  scale. The simulated data is at the real scale from the start, with its truth beside it.
- **`report/` is where a person looks.** The owner does not read test logs; the HTML report
  shows every tab in every state with the numbers beside the picture.

## Naming and ownership when several agents or people build

| path | owner | may import |
|---|---|---|
| `<package>/data`, `tests/data` | data | standard library, numeric packages |
| `<package>/core`, `tests/core` | compute | data's public functions |
| `tkkit/plot`, `tests/kit/test_plot_*` | charts | `tkkit.theme` |
| `<package>/ui`, `tkkit/widgets`, `tkkit/blocks`, `tests/ui` | interface | everything above |
| `tools/`, `tests/e2e`, `checks/`, `tkkit/testing` | test | everything, read-only for product code |
| `docs/` (all of it: requirements, wireframes, spec, briefs, decisions, captures, progress) | the lead | - |

A defect found in another owner's path is a request to that owner with a reproduction, not an
edit. Each owner's hand-back carries the check's summary line and the numbers it measured.

## The collaboration folders

Each folder is one kind of record, and each has a stage that fills it (`stages.md`):

- **`docs/requirements.md`**: the owner's words, dated. Never paraphrased in place of the words.
- **`docs/wireframes/<set>/round-N/`**: a round is never edited after the owner has seen it; the next round
  answers every comment in `changes.md`.
- **`docs/spec/`**: derived from the requirements and the approved wireframe; when they disagree, the
  requirements are right and the spec is corrected.
- **`docs/briefs/`**: one file per piece of delegated work, copied from `_template.md`; the hand-back is written at its
  bottom. A brief names the stage and the gate it must pass. A review is a brief with a "Rerun" section.
- **`docs/decisions.md`**: an entry whenever the owner (or the lead for the owner) decides something that changes
  what is built, with their words; also "no, leave it as it is".
- **`docs/captures/stage-N/`**: the screens of a stage, kept so that "a person looked" has something to point at.
- **`docs/progress.json`**: not written by hand, except through `python checks/stage.py --confirm N "words"`.

`python scripts/scaffold.py` creates all of them, empty and with their templates, and seals the templates.
