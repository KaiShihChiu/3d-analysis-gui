# Entry point: data

You build what the application reads and stores. No window, no tkinter. Read the item's brief,
then `docs/spec/contracts.md` (your part of it) and `references/simulation-data.md`.

## You own

`<package>/data/`, `tests/data/`. Nothing else: a defect elsewhere is a request with a reproduction.

## You provide (by the contracts)

- Loaders and parsers that are safe on the awkward files of the simulated data (empty, one row,
  text in a number column, duplicate keys, renamed and extra columns, the missing-value
  sentinel, a huge file). A bad file gives a typed error with the file and the reason, never a
  traceback in the window.
- **Facts before data**: what a tab needs to draw its controls (the list of columns, the groups,
  row counts, value ranges) is computed once per file, cached by size and modification time,
  and answered without loading the file again. The interface asks for facts on the Tk thread
  only when they are cached; otherwise through a job.
- Functions a job calls: picklable arguments and results (plain data, arrays, tables), no
  handles, no callbacks; a `progress` callable and a `cancelled()` check where the work is long.
- Stores (settings, records, a sqlite file): opened per call or per thread, never shared across
  threads; a schema version, and old files still open.

## Rules that bite here

- Never import tkinter (a scan fails the check).
- State the cost: every contract function carries its measured time on the `real` preset. The
  interface decides thread, process or inline from that number.
- Cache keys include everything the result depends on (file size and mtime, options, a version
  constant bumped when the cached fields change).
- Tests assert against `truth.json`, never against your own output read back.
- Timing tests use `tkkit.testing.timing.check_budget` with the three baselines of
  `timing.timed()` or `median_of()` (before, after, and the load during).

## Done when (every item)

The numbers the brief names, on the preset it names; `python checks/data.py` green with its
summary line; each contract function's time measured and written beside it.

## Hand back

What was built by file; the check's summary and BUDGET lines; the measured numbers; what is
left; requests ("to interface: these calls exist as built => done when: ..."); lessons.
