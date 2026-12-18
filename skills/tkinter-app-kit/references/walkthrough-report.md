# The walk-through and its HTML report

`tools/walk` drives the application through every tab and state at every window size and dpi,
unseen, and writes one page a person can read. Read this when writing walk steps (stage 9) and
when reading a report.

Contents

1. What the walk is for
2. Running it
3. The steps file
4. A step, key by key
5. What the application must offer
6. What is recorded per step
7. The report, top to bottom
8. Reading a report
9. Writing good steps
10. Showing the report to the owner

## 1. What the walk is for

Tests check what somebody thought of. The defects of a window are what nobody thought of: a
column too narrow, a row of controls crowded at the small size, a panel that jumps when the data
arrives. A person finds those by looking, but nobody looks at twenty tabs in six states at two
sizes and two scales after every change.

The walk does the looking that can be done by a machine (geometry, chart rules, cut texts,
stalls, identical pictures) and lays out the rest for a person: each state's picture beside its
numbers, on one page. The owner does not read test logs; the report is what they are shown.

## 2. Running it

```
python tools/walk/walk.py                    steps from tools/walk/steps.py -> report/index.html
python tools/walk/walk.py --quick            the first size and dpi only
python tools/walk/walk.py --no-capture       layout and chart rules only (no pictures)
python tools/walk/walk.py --steps my_steps.py --out out/report --sizes 1280x775,2048x1152 --dpi 96,120
python tools/walk/walk.py --steps tools/walk/demo_app.py --out report/demo     the kit's own demo window
```

`python checks/check.py` runs it as its `walk` part, in a child process with the window watcher
beside it, and merges its results with the tests, the timings and the scans into the same
report. No window is visible at any time. Exit code 0 when nothing failed.

It prints one line per step:

```
OK   1280x775@120 04 Chart/loaded: capture 58ca7807; layout 5 widget(s), 0 moved; charts 1, 0 violation(s); stall p99 6.2 ms
layout: 24 step(s), 0 widget(s) moved, 0 outside their parent, 0 text(s) cut, 0 chart rule violation(s), 0 identical capture(s), 0 error(s) in 7.5 s
```

## 3. The steps file

`tools/walk/steps.py` is the walk, written down: plain Python with

| name | what |
|---|---|
| `make_app(root)` | builds the application on the root the walk made (never visible) and returns what the walk drives |
| `STEPS` | a list of dicts, in order |
| `SIZES` | window sizes, default `[(1280, 775), (2048, 1152)]`: the smallest supported and the owner's display |
| `DPIS` | default `[96, 120]`: 100 % and 125 % |
| `ALLOW` | names of probe widgets that may change between states, each with a reason in a comment. Empty in the template (below) |
| `TITLE` | the report's title |

```python
from myapp.ui.app import build_app

SIZES = [(1280, 775), (2048, 1152)]
DPIS = [96, 120]

def make_app(root):
    return build_app(root, data=None)      # the steps load what they show

STEPS = [
    {"tab": "data", "state": "empty", "expect": {"data.rows": 0}},
    {"call": lambda app: app.tab("data").test_action("load"), "timeout": 60,
     "state": "loaded", "expect": {"data.rows": 60000, "data.groups": 12}},
    {"set": {"group": "group_03"}, "state": "one group", "expect": {"data.rows": 5000}},
    {"call": lambda app: app.tab("data").test_action("load", folder="sample_data/awkward"),
     "state": "notice", "expect": {"data.notice": "4 files could not be read"}},
    {"tab": "fit", "state": "empty"},
    ...
]
```

`ALLOW` is empty in the template: `ALLOW = []`. No region may move there, and no chart's plot
rectangle either, because every chart is reserved (by its `ChartPanel`, or with `reserve=` where
the tab makes it). A name in `ALLOW` (exact, or a pattern such as `"fit.*.plot"`) means: this
probe may differ from the tab's first state, the report shows the difference, and the walk and
`tests/ui/test_layout.py` (which reads the same list) do not fail on it. So each name is a
place where the layout rule is switched off; it needs its reason in a comment beside it, and
the first thing to try is to make it unnecessary.

`tools/walk/steps.py` is the product's walk; in a new project it walks the template's
application. The kit also has a demo that belongs to no product: `tools/walk/demo_app.py`, a
two-tab window in plain tkinter (`DemoApp`) with a steps file's names at its end (`TITLE`,
`make_app(root)`, `STEPS`). Run it with `--steps tools/walk/demo_app.py`. It is what the walk's
own tests drive, so they do not change when a project rewrites `steps.py`, and it is a walk
that works before the product has a window.

## 4. A step, key by key

The keys of a step are done in this order:

| key | does |
|---|---|
| `"tab": name` | select the tab |
| `"set": {key: value}` | set context values |
| `"call": name` | call a named action of the app with `"args"` and `"kwargs"`; a dotted name reaches into the app; a callable is called with the app |
| `"wait"` | `True` (the default after any action): until the app is idle; a number: milliseconds to pump; a callable(app): waited for |
| `"timeout": 30` | seconds the wait may take |
| `"expect": {key: value}` | the values the state must show, read from `app.test_state()` before the capture; `"table.rows"` reaches into nested dicts. A callable(app) instead: False or a text means the state was not reached |
| `"state": name` | record the step under this name: capture, layout, charts, stall |
| `"allow": [names]` | probe widgets that may differ from the tab's first state in this step |
| `"may_repeat": True` | this step's picture may equal another's |

Only a step with `"state"` is recorded; a step without it is a move between states.

## 5. What the application must offer

All duck-typed; `AppShell` offers them.

| call | for |
|---|---|
| `app.select(name)`, `app.current_tab()` | the shown tab is checked before every capture |
| `app.set_context(key, value)` | `"set"` |
| `app.is_idle()` | `"wait"`: no job running, nothing pending, nothing left to draw |
| `app.probe_widgets()` | `{name: widget}`: the regions whose geometry is recorded |
| `app.charts()` | `{name: chart}`: the charts whose rules are checked |
| `app.test_state()` | what `"expect"` reads |
| `app.monitor` | a stall monitor with `start()` and `stop()` |
| `app.close()` | at the end of each size and dpi |

A tab offers its states to the walk through `test_action` (`modules.md` section 5). A state that
cannot be reached by a call cannot be walked, tested or shown: making every state reachable is
part of building the tab.

## 6. What is recorded per step

- the capture: a PNG of the unseen window, its size and SHA-256;
- the layout snapshot of every probe widget, and its difference from the first state of the
  same tab (moved, resized, appeared, disappeared, column widths);
- children that end outside their parent; texts that are not whole;
- the charts' rule check (`charts.md` section 11);
- the Tk thread's lateness during the step (p50, p95, p99, max, ticks over 50 and 100 ms), with
  the number of samples;
- every exception raised inside a Tk callback during the step;
- the expected values against what was read;
- `settled_ms`: how long the window took to come to rest after the capture (in the step's
  record in `results.json`).

Then, per size and dpi: captures that are byte-identical (the view did not change between two
steps that claim to differ).

The stall line is the step's own. The monitor runs from the step's first action until its wait
is over, and stops before the layout is read and the picture taken. Reading the layout and
taking the capture leave work for the Tk thread: the window is painted for the picture, and Tk
then redisplays what the paint touched. That work belongs to no step, so the walk waits it out
with `settle(root)` before the next step starts its monitor: it pumps the loop until three turns
of 10 ms in a row came back on time (2 s at most) and records the time as `settled_ms`. It also
settles once after `make_app`. Without it each step's reading held the repaint of the capture
before it: over 60 steps of the template's application the median p99 of a step was 27.6 ms and
33 steps read over 25 ms; with it the median is 11.3 ms and the 6 steps over 25 ms are the ones
that load or compute. The walk pays for it in time: 28.8 s for those 60 steps instead of 20.6 s,
about 0.14 s a step.

A probe that cannot read a state is an error of the step, not a silence: when
`LayoutProbe.record` raises `ProbeError` (a table whose column widths cannot be read), the step
says "the layout probe could not read this state" and fails.

A capture is taken only after the step's preconditions held: the tab asked is the one shown, a
probe widget is on the window, every expected value was read back. A picture of the wrong view
is worse than none, so a step that fails them has no capture and says why.

Captures are evidence and are never overwritten: each run writes into
`<out>/captures/<run id>/`, with the size, dpi, step number, tab and state in each file name.
Delete old run folders by hand when they are no longer wanted. `report/` is git-ignored.

## 7. The report, top to bottom

`report/index.html` is one file with its style inline and no network request; the captures are
PNG files beside it, referenced by relative path, so the folder can be opened from disk, zipped
or attached. Light and dark follow the viewer's setting. `results.json` holds the same data.

1. **Verdict**: PASS or FAIL, the project, when, on which interpreter, by which command, and one
   sentence: how many tests ran, how many steps were walked, or what failed.
2. **Counts**, one tile each: steps walked, captures, tests not passed, windows seen, widgets
   moved, children outside their parent, texts cut, chart rule violations, identical captures,
   walk errors, timing outliers, scan findings, timings noted / not shown / not measured / met,
   tests skipped. A count that should be zero is there even when it is zero, so that "nothing
   moved" is a statement and not an absence. Red fails the report; amber (noted, not shown, not
   measured) does not fail it and is not green either.
3. **Tests**: each suite with what ran and how long; every FAIL and ERROR block whole; every
   skip with its reason.
4. **Timing**: every verdict line (met, noted, outlier, not shown, not measured) with its
   numbers.
5. **Scans**: files scanned and each finding with its file, line, rule and the line's text.
6. **Windows**: how often the watcher looked at the desktop and every violation.
7. **One section per walk** (a size and a dpi), with links to its steps. Per step:
   - its number, tab and state, and what was done ("call load; wait until idle");
   - the capture, with its size and hash, or why there is none;
   - "Expected before the capture": each value expected and what was read from the app;
   - the stall line with its number of samples;
   - the layout table: every probe widget with x, y, w, h, whether it is on the window, and
     "same" or the difference against the first state, in pixels;
   - children outside their parent and texts cut, when there are any;
   - "Charts": each chart with its violations and what it left out;
   - the errors of the step.

The counts are also embedded as JSON in the page (`<script id="summary">`), so a test or another
tool can read a report back.

## 8. Reading a report

Start at the counts. Then, for a changed tab, read its steps in this order:

1. **The layout table of every state after the first.** Any row that is not "same" is a region
   that moved; the row says by how much, and the first state where it differs says what made it
   move.
2. **The captures at the smallest size, 125 %.** That is where rows crowd and texts are cut.
   Look for: text touching a border; a control row that wraps; a table whose last column is cut;
   a chart smaller than its legend; a card with nothing in it.
3. **The same state at the largest size.** Look for: a column of controls stretched across the
   window; a plot the size of a stamp in a sea of white; rows of a table spread apart.
4. **Empty and error states.** Does each say what to do next, in words a user knows?
5. **The stall line of the steps that load or compute.** A p99 that rises with the data is work
   on the Tk thread.
6. **The hashes.** Two states with the same hash are one picture: the walk says so under
   "identical captures".

What the walk cannot see, a person or the reviewing agent must: whether the hierarchy is right,
whether the words are the user's, whether the chart answers the question the tab asks.

## 9. Writing good steps

- **Every tab, every state**: empty, loading, loaded, loaded with the extreme preset (longest
  names, most rows, most series), with a notice, with no rows after a filter, in error, after a
  run, cancelled. A state that is not walked is where the next defect is.
- **Give every recorded step an `"expect"`.** A picture named "loaded" of a window that never
  loaded proves the opposite of what it is filed as. With `"expect"` the step fails and takes no
  picture.
- **Capture "loading" on purpose.** A job that finishes before the capture shows "loaded" twice.
  Give the tab a test action that holds the job (for example `test_action("load", hold=True)`),
  record, then release.
- **Walk the real data scale** (`sample_data`, the `real` preset) so that tables are full and
  charts are dense; and the awkward folder for notices and errors.
- **Keep `ALLOW` empty, or short and explained.** Each name is a region whose movement the walk
  will not report as a failure. The template's list is empty; a chart's plot in it means a chart
  that was not reserved.
- **Order steps as a user would go**, so the walk is also the acceptance walk of
  `docs/requirements.md` section 5; name states after what the user sees.
- **A step that needs a file dialog** uses the dialog service's queued answer; nothing may wait
  for a click.
- When a walk step fails for a reason that is not a defect of the product (the state name is
  wrong, the expectation was stale), fix the step the same day. A report with known false
  failures is not read.

## 10. Showing the report to the owner

- Send the report (the folder: `index.html` and `captures/`), not screenshots picked by hand.
  It contains simulated data only; check that before sending anything that was run on real
  data.
- Say what to look at: "tab Fit, steps 12 to 15, at 2048 x 1152 at 125 %".
- Ask about one thing at a time, with the picture: "is this the order you expect for the
  columns?"
- Write what the owner says into `docs/requirements.md` section 2, in their words, with the
  date, and turn it into a line of `docs/spec/acceptance.md` and a walk step.
