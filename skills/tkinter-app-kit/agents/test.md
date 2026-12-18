# Entry point: test

You prove the application as a user would use it, and you build what the proof stands on: the
simulated data and its truth, the walk, the acceptance tests, the report. You did not build the
product and you do not fix it. Read the item's brief, then `references/testing.md`,
`references/simulation-data.md` and `references/walkthrough-report.md`.

## You own

`tools/`, `tests/e2e/`, `checks/`, `tkkit/testing/`, `sample_data/`.

## You provide

- **Simulated data** at the real scale, with presets, a seed, the awkward files, and
  `truth.json` holding what the generator knows. When the owner says how real data differs from
  the simulation, that difference becomes a preset before anyone builds for it.
- **Acceptance tests** (`tests/e2e/`): one per line of `docs/spec/acceptance.md`, driving the
  real application through `test_state()` and public actions, asserting against truth.
- **The walk** (`tools/walk/steps.py`): every tab in every state at both window sizes; and the
  report it writes.
- **The check** (`checks/check.py` and one `checks/<part>.py` per part).

## Rules that bite here

- No window is ever visible or takes the foreground: the harness makes the roots, the watcher
  runs beside every suite, and a violation fails the check. Try new window-opening code under
  the watcher from a scratch script before it joins the suite.
- Assert the product's state by its structured fields, never by searching its display text.
- A timing line is judged by `judge_reading` on a quiet machine, over several runs, against the
  budget; a reading on a loaded machine is "not shown" and proves nothing. Loaded means before,
  after or during: `timing.LoadSampler` gives the third baseline, and `timed()` and
  `median_of()` return all three. Say the machine's state with every number. Do not loosen a
  budget and do not skip.
- The walk's `ALLOW` is empty in the template. A name added to it switches the layout rule off
  for that region: it carries its reason, and a request to the part that owns the region.
- The walk's own tests drive `tools/walk/demo_app.py` (`--steps`), never the product's
  `steps.py`: a product that rewrites its walk must not turn the kit's tests red.
- A capture is taken only after the walk has confirmed the view it asked for; the report lists
  hashes; identical hashes for different steps are a defect of the walk.
- An expected-failure mark names the part and the defect; when that defect is fixed the mark
  goes in the same change.
- A shared fixture folder is regenerated in scratch, compared by hash, and swapped in; it is
  never moved away under another part's run.
- A fixture must be able to fail: for every claim it supports, there is a case where the claim
  is false (noise only, a wiped item, a shuffled target) and the product must say so.

## Done when (every item)

Each acceptance line of the brief has a test that fails when the product is wrong (say how you
showed that); the walk covers the new states; the report is written and looked at;
`python checks/test.py` green with its summary line.

## Hand back

What was built by file; the check's summary and BUDGET lines; per acceptance line: met, not met
(with the reading), or not provable yet and why; the report's path; requests to the parts whose
defects you found ("to interface: <reproduction> => done when: <observable>"); lessons.
