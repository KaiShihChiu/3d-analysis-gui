"""The latency bench of acceptance.md section G: `python -m tools.bench [--preset real] [--only G5,G7]`.

One line per measurement with its numbers and its budget (ui.md section 9, measured on `real`); exit 1
when a budget is broken on a quiet machine. A scenario whose package is missing prints "not measured
yet: needs <package>". Before each scenario the bench takes an idle baseline (an idle Tk loop under
StallMonitor, decision D-11); a line over budget while that baseline's p95 is over IDLE_P95_LOADED_MS
is reported as "not valid" (the machine was busy with other work), and the summary says so: such a run
proves nothing either way."""

BUDGETS_MS = {
    "startup": 1500.0,
    "stall_p99": 50.0,
    "stall_max": 100.0,
    "tab_paint": 50.0,
    "chart_5k": 100.0,
    "chart_200k": 150.0,
    "table_repaint": 16.0,
    "filter_keystroke": 50.0,
    "alignment": 500.0,          # one feature, 600 positions per die, all dies with TEM
    "alignment_worst": 2000.0,   # line_full: 600 against 600 over 50 dies
    "model_table": 3000.0,       # the 30,000-row modelling table
    "diemap_600": 100.0,         # position diagram, 600 points with guides
    "across_50x600": 150.0,      # Across structures, 50 dies of 600 positions
    "scatter_30k": 150.0,        # parity plot, 30,000 points (raster)
}

IDLE_P95_LOADED_MS = 15.0       # as tests/ui/helpers.py: an idle Tk loop on a quiet machine is about 6-7 ms
IDLE_SECONDS = 0.5
