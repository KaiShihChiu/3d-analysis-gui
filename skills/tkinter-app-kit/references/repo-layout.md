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
│   ├── widgets/                the modules: card, slot, fixedlabel, segmented, virtualtable, statusbar, ...
│   ├── blocks/                 the compositions: shell, tabbase, the panel templates
│   ├── plot/                   charts on tk.Canvas: core, style, ticks, palette, scatter, line, bar, box,
│   │                           histogram, heatmap, rules (the chart rule check), gallery
│   ├── testing/                harness, watch, timing, layout, capture, scans, report
│   └── gallery.py              python -m tkkit.gallery: every module and variant on one window
│
├── tests/
│   ├── kit/                    the kit's own tests (leave them; they prove the guarantees after an edit)
│   ├── data/  core/            package tests: no window at all
│   ├── ui/                     one test module per tab + the three that every product has:
│   │   ├── test_layout.py      the geometry of every tab in every state at both window sizes
│   │   ├── test_latency.py     stall while jobs run, tab switch, press feedback, table scroll, chart draw
│   │   └── test_charts.py      tkkit.plot.rules.check_chart on every chart the product shows
│   └── e2e/                    acceptance: the walk of a whole task on the simulated data, against truth
│
├── tools/
│   ├── synth/                  make_dataset.py, verify.py, presets; writes data + truth.json
│   ├── walk/                   walk.py, steps.py (the product's scripted walk); writes report/index.html;
│                               demo_app.py (a demo window with its own steps, for the walk's tests)
│   └── wireframe/              the wireframe review loop (no tkinter): render, serve, next, to_spec, density;
│                               docs/wireframes/<set>/round-N/ holds each round, index.html all of them
│
├── checks/
│   ├── check.py                the one command: tests in the background with the window watcher,
│   │                           scans, layout, walk, report; exit 0 or 1
│   └── data.py compute.py charts.py interface.py test.py     one command per part
│
├── docs/
│   ├── requirements.md         what the owner said, in their words, dated; and the limits
│   ├── spec/
│   │   ├── ui.md               the window, each tab with its states, the budgets, the sizes
│   │   ├── acceptance.md       numbered lines a test or the walk proves
│   │   └── design.md           the design template filled in: tokens chosen, chart sizes, densities
│   ├── wireframes/<set>/       the wireframe rounds (round-N/wireframe.json, feedback.json, changes.md) and index.html
│   └── lessons.md              what went wrong and the rule that came of it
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
| `docs/spec`, `docs/requirements.md`, `docs/wireframes` | the lead | - |

A defect found in another owner's path is a request to that owner with a reproduction, not an
edit. Each owner's hand-back carries the check's summary line and the numbers it measured.
