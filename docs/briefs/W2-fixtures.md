# qa W2-fixtures: Build the synthetic fixture generator and the acceptance test skeleton

Read, in this order: `docs/requirements.md`, `docs/spec/data-formats.md` (section 4 is your
specification), `docs/spec/acceptance.md` (what you will prove once the product exists),
`docs/spec/contracts.md` (the calls your tests will make).

No real SEM or TEM file exists in this repository. Everything the four builders and you test against
comes from your generator, so its `truth.json` is the project's ground truth: when a test of the
alignment search or of the model fails, the first question is whether the fixture is right. Make the
generator simple enough to read in one sitting, and test it on its own terms.

## What matters most

The fixtures must make the right answer identifiable. The profile along a row has a shape that is
neither monotonic nor symmetric (`data-formats.md`, "The relation to recover"): otherwise forward and
reversed alignments score the same R2 and no search could be judged. Verify with plain numpy, without
any `semlab` code, that for each TEM file the true pairing has the highest within-die correlation and
that the runner-up is clearly below it, and store those numbers in `truth.json`.

## Rules of the area

- You own `tools/` and `tests/e2e/`. Python 3.8 and the pinned packages; `unittest`; run with
  `.venv/Scripts/python.exe`. `tools/` and `tests/e2e/` are packages (add `__init__.py`).
- The generator imports nothing of `semlab`: it must be right independently of the code it will test.
- Generated data is never committed: tests build it in a temporary folder; a developer copy goes to
  `sample_data/` (ignored by git).
- The acceptance tests are written against `contracts.md` now, while the packages are being built by
  others. A test whose package is not importable yet is skipped with a reason that names the package;
  your check prints how many were skipped. In the acceptance run that follows, none may skip.

## Items

1. `tools/synth/`: `make_fixtures(out, preset="small", seed=7) -> dict` and the command line of
   `data-formats.md` section 4: the three presets, the SEM csv files, the seven TEM files, the images,
   the awkward cases, `truth.json`.
2. `tests/e2e/test_fixtures.py`: the generator is deterministic for a seed; the counts in `truth.json`
   match the files; the independent numpy check of each TEM file's true alignment described above; the
   RidgeCV relation is recoverable (plain sklearn on the true pairs gives R2 above 0.9).
3. `tests/e2e/`: test modules for sections A to F of `acceptance.md`, one test per line, named by the
   line (`test_B1_scan_finds_everything`), written against the contracts and skipped while the package
   under test is missing.
4. `tools/bench/`: the latency bench of `acceptance.md` section G as a script
   `python -m tools.bench [--preset medium]` that prints one line per scenario with its numbers and
   exits 1 when a budget of `ui.md` section 9 is broken. In this run: the scenarios that need only
   `semlab.runtime` and `semlab.plot` if they are there, the rest as named stubs that print "not
   measured yet: needs <package>".
5. Generate `sample_data/` with the `medium` preset so the owner and the builders can open the
   application on it.

## Done when

- `checks/qa.py` passes (static scan of `tools/` and `tests/e2e`, and the tests).
- `python -m tools.synth.make_fixtures --out <tmp> --preset large` finishes in under 60 s and writes a
  csv of at least 200,000 rows; a test prints the time.
- Your handoff lists, per line of `acceptance.md`, whether its test is written, skipped for a missing
  package, or not written and why; and every place where `data-formats.md` was unclear or wrong.
