# W4-acceptance: prove acceptance.md A to G on the application as it is now

For qa. Plan item `W4-acceptance`; it answers E-186, E-203, E-248 and E-262.

## Why

The owner asked for a first version that is "高質量且低延遲地高效率人性化". The builders say each
piece works; nobody has yet read the whole acceptance list against the application as it stands
today. Much changed today under the same public calls: a few dies of many large csv
(`load_sem_collection(dies=, facts=)`, the collection's facts and plan, the keys file), prediction
one csv at a time (D-39), the die map's points as one image, the foreground lock of the background
mode. Your job is to say, line by line of docs/spec/acceptance.md, what is proven, what fails, and
what nobody can prove here.

The plan item lists twelve parts collected over two days. Some are done in your earlier runs (your
handoff and tests/e2e say which); do not redo them, say per part where its proof is.

## 1. The suite as it is, first

Run the whole of tests/e2e once before you change anything (in the background, under the check's
watcher; `checks/qa.py` is the way), with `SEMLAB_SLOW=1` for the large cases in a second run.
Write down every failure, error and skip with its reason. A test that fails because the product
changed by decision is reworded to the decision; a test that fails because the product is wrong is
a finding: do not weaken it.

Known to look at:
- E-262: `collection_output` in `test_e_edge` (`FeatureOrColumnTest`) still predicts on the
  stacked frame. Decision D-39 (contracts.md 1.6, the bullet "A csv predicted in a collection gets
  what it gets alone") is what the product does now: read it and make the test assert that.
- E-186 and E-248: `test_E18_budgets_collection_and_training_table` prints its median inside the
  whole suite; under 0.7 s, or the load it was taken under is named.
- E-203: decision D-37 needs its acceptance line under F4 / B11 (the text is in
  docs/crew/inbox/E-203.md) and a test. acceptance.md is main's file: write the line as proposed
  text in your handoff; write the test now.

## 2. The lines with no test

Go through acceptance.md A to G and make a table in your handoff: line, the test that proves it
(file and name), or "no test", or "cannot be proven here" with why. For each "no test" line write
the test, in the order that matters to the owner: G (latency) first, then E (model and
experiments), D (alignment), B, C, F, A.

For G: every budget goes through `tests/_timing.py` (main's module now; the same functions as in
your `tests/e2e/_support.py`: import them from there and keep one rule). A budget that is missed on
a quiet machine is a finding with its number; a budget not shown under load is said as not shown.
One role (builder-data or the steward) may be working while you run: take the baselines, and take
the final G numbers at a moment the baseline is quiet. Say plainly which G lines are met, which are
missed and by how much. Known before you start: switching tabs with three jobs running had a p99 of
75 to 92 ms on the Tk thread against 50 ms; the die map's paint is 13 to 17 ms cheaper since today.

## 3. The whole flow in the real application

The owner's order (2026-12-14): run the whole flow on generated data in the real application:
register (nested folders, two paths, same names in different paths), plot features, align every
TEM file, LOFO / LODO / LOWO, image features, reopen experiments, predict and save. Drive the
application itself (`tools/bench/app_driver.py`), cloaked, with captures main will read.

Three things nobody has proven independently:
- The saved predictions of a per_wafer run against `truth.json`, recomputed by your own code from
  the generator's formula (builder-ui reports RMSE 0.68 and 0.72 with r 0.997 on the two unseen
  wafers; check it, do not copy it).
- E26 at window level: on the 20 csv of about 238,000 rows, training in the Model tab reads the
  few dies (rows read, time, process peak), and the Alignment tab opens under 0.5 GB.
- The awkward and renamed fixtures (B9, B10, B11, F4) through the dialogs Project > Names... and
  "Treat as SEM csv", not through the data calls.

## 4. The background rule

- No window of a test, a bench or a walk shows on the owner's screen, and none takes the
  foreground. Since today the check fails on any "[background] ... took the foreground" line in
  the tests' output, given back or not; the background mode locks the foreground while it makes
  its first window (semlab/ui/background.py). Every process you launch that makes a Tk root goes
  through that mode. Report launches and takes.
- Parts 6, 8 and 10 of the plan item are about this: say per part what holds.

## What to hand back

- The table of acceptance lines (proven by, no test, cannot be proven here).
- The findings: each failing line with what you saw, the number, the log or capture, and the role
  it goes to, as requests. A finding is not softened and not fixed by you in another role's code.
- The G numbers with their baselines.
- The proposed acceptance text (E-203, and any line that a decision changed).
- What is not done and why. Twelve parts and a whole list will not all fit one run: stop at a clean
  point, say where, and the rest is the next run.

Bounds: Python 3.8, the allowed packages only. `sample_data/` in the tree is old (it has no
`renamed/`): main regenerates it after your run unless you say your tests need it now. Do not
commit.
