## as of
- run 20261215-194449-cc8c80 (written by the hook at the hand-back)
- 2026-12-15

## did
- W5-ml-tests, part .1 (test_nested PerWaferTest and RepeatPassTest under D-45): done. Both read the per_wafer table the product's way under the default wafer rule. Neither pins `wafer_by="ids"`. No change to semlab/ml.
- tests/ml/test_nested.py: a new `_PerWafer` is built once per process through `per_wafer(test)`. It no longer imports `tests.e2e.test_e_per_wafer.project()`, which still joins `tem_values` by lot and wafer. The steps:
  - builder-data's `tests.data.synth.fixture_tree("per_wafer")`, read only.
  - A Workspace on the tree's `sem` folder, at the default rule (by dataset).
  - The six TEM files are loaded. A file with no lot or wafer column takes its wafer from truth.json's key, as test_anchor does.
  - `synth.on_collection` stores them as one TEM dataset and reads them back through `Workspace.tem_for` on ALL_SEM.
  - `load_sem_collection(ALL_SEM, carearea="500")`, then `add_local_coords` and `features_in_carearea`.
  - The shifted wafer's own alignment is keyed by the wafer as the collection names it: `wafer_of[csv name]`, taken from SOURCE in the SEM frame, which gives `("LOT01", "LOT01_W02")`.
- The wafer left out is now named as the collection names it: `one_die_wafer()` reads it from the frame (`LOT03|LOT03_W01`). It asserts that the csv LOT03_W01 is exactly that one wafer and that `tem_for` left no die unmatched. PerWaferTest also asserts 6 wafers. The `[e25 seeds]` and `[D-36 per_wafer]` lines print the name.
- Asserted numbers are unchanged. Probe `.../scratchpad/crew/builder-ml/20261215-194449-cc8c80/probe.py` builds the table both ways in one process:
  - The old way: `synth.by_ids` and `tem_values`.
  - The D-45 way: the default rule and `tem_for`.
  - Both give 336 rows in the same row order. The features list is equal, max |difference| over TEM and every feature is 0.0, and the NaN pattern is equal.
  - LOWO auto on 6 wafers: final [GLR_FSW_L0, GLR_BSW_L0, SITE_AVG_CD], R2 0.9942, RMSE 0.3018, kept per fold [3,3,3,3,3,3].
  - LOWO auto without the one-die wafer: the same final three, R2 0.9939, RMSE 0.3061, kept per fold [4,3,3,3,3]. This is the [4,3,3,3,3] the D-36 lessons quote.
  - `[e25 seeds]`: folds keeping a zero feature, one pass 6 against repeated 2. Folds missing a true feature 0/0, finals not the true three 0/0.
  - Both rules give the same numbers. They match the test's printed lines.
- The rest of tests/ml: no other test reads semlab.data or a collection, names a collection's wafer, or joins TEM by lot and wafer. I grepped for semlab.data, tem_values, load_sem, Workspace and tests.data/tests.e2e: the only hits are test_nested and comments in frames.py and test_categorical.
  - test_categorical, test_labels, test_unseen, test_validate and test_scale build their own in-memory frames with literal LOTID/WAFERID. None passes by luck.
- Playbook Conventions: the line on the one fixture exception now names `test_nested.per_wafer()` and the D-45 rule.

## checks
- `py -3.12 -I checks/builder-ml.py` (second run): "Ran 196 tests in 254.708s / OK (skipped=4) / OK (builder-ml)". The loop linalg scan and the groupby scan are OK. CPU baseline in that run was 24/19 %, and load was 40 % before the start.
- The first run of the same check FAILED: "tests under tests/ml did not finish in 300 s". A discover run right after took 318.8 s, OK (skipped=4), with CPU baselines from 20 to 54 % (one at 100 %). The 4th skip there is `test_permute` E17 "budget not shown ... missed on a loaded machine" (31.95 s against 30 s at 36/100 %). The check's log prints no skip names, so I cannot say which 4 were skipped in the passing run.
- What my change costs, measured in one process (`time_parts.py`, load 28 %):
  - The new build, fixture tree included: 12.2 s.
  - The old e2e `project()` build: 11.8 s.
  - The two test bodies: 1.2 s.
  - So the change is about the same cost as before. The 255 to 320 s spread is machine load.
- `-m unittest tests.ml.test_nested.RepeatPassTest tests.ml.test_nested.PerWaferTest`: Ran 3, OK. Module timings at 66 % load: test_nested 33 s and test_scale 105 s, both OK.
- tests/e2e test_e_per_wafer + test_e_edge: "Ran 30 / FAILED (failures=2, errors=22)". These are qa's files: `PerWafer.__init__` still uses `tem_values` and keys `(lot, wafer)` from truth.json. Not touched here (see Requests).

## left
- The check's margin is thin on a loaded machine: 255 s at 24/19 % baseline, over 300 s at 20 to 54 %. A third of the check is test_scale (105 s at 66 % load). If it times out again, put more SLOW behind SEMLAB_SLOW. That is a main decision, not taken here.
- Carried: labels of integer-valued floats beyond int64 (1e20) overflow in the cast. DIE 50 x 40 auto takes about 1.2 s of its 2 s budget (1.23 s this run). The six-wafer seeds keep zero features in 15/240 folds.
- Integration deferred from 20261215-172818-716054 (predict_report 164 to 24 ms) waited on this check. It is now OK.

## Discovered
- tests/ml/test_nested.py: `_PerWafer`, `per_wafer(test)`, `wafer_keys(df)`, `one_die_wafer(test, p)`, `ONE_DIE_CSV`. The per_wafer table under D-45 for tests/ml.
- `build_model_table` output has no SOURCE column. To name a wafer by its csv, map (LOTID, WAFERID) to SOURCE from the SEM frame first.
- Under D-45 the per_wafer collection names its wafers `(lot, "<lot>_<wafer>")`, e.g. `("LOT03", "LOT03_W01")`, and truth.json keeps "LOT03|W01".
- A TEM dataset created with structures in lexical order (T1, T10, T2 ...) misaligns ORD. Take the order from ORD (as `synth.on_collection` does).

## Requests
- to qa: tests/e2e/test_e_per_wafer `PerWafer` (and test_e_edge, which reads it) still joins `ws.tem_values` by lot and wafer and keys the shifted wafer's override `(lot, wafer)` from truth.json. Under D-45 that gives 0 matched wafers. Run result: test_e_per_wafer + test_e_edge "Ran 30 / FAILED (failures=2, errors=22)". `tests/ml/test_nested._PerWafer` shows a way that works: `synth.on_collection`, then `tem_for`, with wafers named from SOURCE. => done when: both files run green on the default wafer rule, and E25 `AutoPruneTest` passes.

## Lessons
- My first probe stored the TEM with `sorted()` structure names, and the old-rule table came out with R2 -0.16 against 0.994, which looked like a rule difference. The cause was ORD order, not the rule => rule: when comparing two routes to one table, build both with the same helper for every step except the one under test, and check max |difference| = 0 before reading any model number.
- The first check run timed out at 300 s with all tests passing (318.8 s under 20 to 54 % CPU load). The rerun passed at 255 s => rule: when the check times out, time the changed tests' share in one process (old against new build) before cutting anything, and quote the CPU baseline beside each total.
