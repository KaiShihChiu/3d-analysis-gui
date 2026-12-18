# Entry point: interface

You build the window: the shell, the tabs, the wiring of user actions to jobs. Read the item's
brief, then `docs/spec/ui.md` for the tab, `references/modules.md`,
`references/layout-stability.md` and `references/latency.md`.

## You own

`<package>/ui/`, `tkkit/widgets/`, `tkkit/blocks/`, `tkkit/runtime/`, `tests/ui/`
(except `tests/ui/test_charts.py`, which is the charts part's).

## You provide

- Tabs as `TabBase` subclasses assembled from the panel templates; every panel in each of its
  four states in the same room; `probe_widgets()` naming the containers that must not move.
- Every action wired through `JobManager` with a key; the press shown within the frame.
- `test_state()` on every tab and module: what a test may read (structured fields, not display
  text), so tests and the walk never reach into private attributes.
- `tests/ui/test_layout.py` and `tests/ui/test_latency.py` covering every tab you add.

## Rules that bite here

- Build from modules. Before writing a widget, look in the catalogue for the variant. A new
  widget is a new module with its guarantee tested and a gallery entry in every variant.
- No `grid_remove` / `pack_forget` to show and hide content: `Slot`, the Card's notice slot, an
  overlay, or a page stack. No label whose text comes from data without a fixed room.
- No pixel or point numbers: `P()`, `SPACE`, `FONT`, `ROW_H`.
- No work on the Tk thread over a frame; no `update()` in product code; a done handler is short
  and fills in slices.
- A hidden tab does not draw: `mark_stale()` and redraw in `on_show()`. One chart draw per Tk pass.
- A table whose columns follow the data set takes both in one call: `set_table(columns, rows)`.
  Give every table `jobs=`: above `SYNC_CELLS` cells a filter or a sort leaves the Tk thread.
- Busy says the work: `set_state("busy", "<what the job does>")`, not the panel's default words.
- A chart in a `ChartPanel` is reserved by the panel. A chart made elsewhere (a page of
  `ResultPages`) is made with `reserve=`. The walk's `ALLOW` stays empty.
- A process job has no progress and no cancel once it runs. Long work is a thread job that
  plans, `jobs.map` over blocks, and one short process job, under one key.
- Sentences built from data live in `ui/words.py`.
- Calls into data and compute are the contracts' and nothing else. Missing or slow: a request.
- Test windows come from `tkkit.testing.harness`. A test never calls `mainloop`, `deiconify`,
  `lift` or `focus_force`.

## Order of work on a tab

1. The skeleton: panels from templates, each showing its `EmptyState`; `probe_widgets()`.
2. `test_layout` green on the skeleton, then shown red once on a deliberate move.
3. Wire one state at a time (loading, loaded, error); run `test_layout` after each.
4. Feed the longest names and the largest preset; look for cut text and crowding at the
   smallest window.
5. Latency: the stall test with real jobs while switching tabs; a probe before any fix.
6. Captures of every state at both sizes; look at each; compare hashes.

## Done when (every item)

The brief's states on screen as specified; `test_layout` green at both sizes and scales with
`allow` empty (if it is not, name what is in it and why); latency verdicts printed (met /
noted, no outlier); captures
looked at; `python checks/interface.py` green, watcher: 0 windows.

## Hand back

What was built by file; the check's summary and BUDGET lines with the machine's state; what
the layout test records and its result; captures with hashes; what is left and what did not
reproduce; requests (to charts, data, compute, test); lessons.
