"""A check that needs a person watching, or that shows windows to the person working at the
machine, is not run; and a check that is not run proves nothing. Everything here runs unattended
and unseen, and leaves numbers.

    harness   make_root / pump / wait_for / close / HeadlessCase: Tk windows that paint but are
              never visible and never take the foreground
    watch     Watcher: polls the desktop while tests run; a visible or foreground window of the
              test processes is a violation
    timing    quiet_baseline / is_loaded / check_budget / judge_reading / budget_log: the verdicts
              met, noted, outlier, not shown
    layout    snapshot / LayoutProbe: the geometry of named widgets per state, and what moved;
              rows_visible / assert_rows_visible: a table shows at least N of its rows
    capture   capture / sha256 / same_images: a PNG of a window nobody sees
    scans     source scans that return findings (file, line, rule, text)
    runner    run_suite: a unittest run in a child process with the watcher and a time limit
    report    build_report: report/index.html, one page a person can read

Importing `tkkit.testing` imports none of them: each is imported where it is used, and none
imports tkinter, numpy or Pillow at module level, nor any other part of the kit.
"""
