# Entry point: compute

You build the computations that run in jobs: models, statistics, searches, image processing. No
window, no tkinter. Read the item's brief and your part of `docs/spec/contracts.md`.

## You own

`<package>/core/`, `tests/core/`.

## You provide

- Top-level functions the process pool can import and call: plain data in, plain data out
  (arrays, tables, dataclasses of those). No open files, no stores, no GUI objects. A function
  that needs data takes it as an argument or takes the caller's functions as an argument;
  `core` does not import `data`'s stores.
- Work that can be cut: a long computation is a list of batches the job runner maps, so it can
  report progress and stop between batches. Say how many batches and how long one takes. One
  process job by itself has no progress and cannot be stopped once it runs.
- Results that carry what the screen must say: counts, what was left out and why, warnings as
  data (a code and its numbers), never preformatted sentences. Words are the interface's.
- Deterministic output for a seed.

## Rules that bite here

- State the cost at the real scale (the `real` and `large` presets), not on a toy table.
- No hidden threads: numeric libraries may start their own; in a process pool that multiplies.
  Limit them where the brief says, and say what you measured.
- Tests assert against the simulated data's truth: the generator knows the true relation.
  A noise-only case must come out as "nothing found", with its chance level.
- A result the user will be asked to trust comes with the number that lets them judge it
  (a score with its chance level, an interval, a count of what it rests on).

## Done when (every item)

The brief's numbers against truth; the time per batch and in total on the named preset;
`python checks/compute.py` green.

## Hand back

What was built by file; the check's summary and BUDGET lines; the numbers against truth; limits
(what it cannot tell, said plainly); requests to interface (the calls, the fields of a result,
the warnings' codes) and to test (cases the simulated data lacks); lessons.
