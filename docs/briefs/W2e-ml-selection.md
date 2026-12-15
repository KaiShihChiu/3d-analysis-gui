# builder-ml W2e-ml-selection: A fixed number of features, the per-fold record, every combination, and what a score is worth

The owner asked for four things (decision D-14, in your brief):

1. Automatic feature selection where the user picks the candidate features and the program selects
   automatically **the number of features the user sets**.
2. **Every fold** of LODO, LOWO and LOFO saved as csv, to judge how stable a feature is across folds.
3. The model performance of **every feature combination** saved as csv.
4. Which other validation tests could be run. The main session's answer, to be built: baselines, a
   bootstrap interval over groups, a permutation test.

Read first: `docs/spec/contracts.md` section 2.3, the block headed **A fixed number of features, a
per-fold record, and every combination**, and section 2.5, **Csv files of a run**;
`docs/spec/acceptance.md` E13 to E17.

It all holds at both levels of your last item (STR and DIE); test the STR level at the owner's scale
and the DIE level on 24 and on 50 rows.

## Items

1. **`n_features` and `best`.** `SelectionConfig.n_features` (exactly k, in `auto`, `forward` and
   `best`) and the method `best` with its cap of 5,000 subsets and its fallback to `forward` with a
   warning. Inside each fold, scored by the selection score you built (whole dies left out when
   groups are given). Tests: exactly k in every fold and in the final model; a pool smaller than k;
   `best` equals a brute-force search over the subsets on a small frame.
2. **The per-fold record.** `FoldResult.coef`, `coef_std`, `intercept`;
   `ValidationResult.fold_features` (long: group, feature, selected, rank, coef, coef_std); the new
   columns of `selection` (`rank_mean`, `coef_mean`, `coef_sd`, `sign_agreement`). The batched path
   gives the same frame as `run_validation`. The store writes `fold_features.csv`, and `folds.csv`
   gains `bias` and `selected`.
3. **Baselines and the interval.** `ValidationResult.baselines` (`mean`, `best_single:<feature>`,
   chosen inside each fold) and `ci` (bootstrap over groups, 2,000 resamples, seed 0; `NaN` and a
   warning under 3 groups). Both from the folds already run: print what they add to a 30,000-row run
   and keep it under 5 %.
4. **Every combination.** `CombinationConfig`, `count_combinations`, `make_combination_batches`,
   `run_combination_batch`, `evaluate_combinations`. A subset's numbers equal `run_validation` with
   `selection.method="none"` on exactly those features to `1e-8` (test on subsets drawn with a fixed
   seed, with and without missing values). Built once per fold for all features and read per subset;
   never a refit from the rows per subset. More than `max_combinations`: `MlError` with the count,
   before any work. Print and assert the budgets of the contract (793 subsets under 10 s and 10,700
   under 60 s on 30,000 rows, LODO), with the 2x margin you keep for a loaded machine.
   `attrs["note"]` carries the sentence about the optimistic best.
5. **The permutation test.** `permutation_test`, `run_permutation_batch`, `PermutationResult`; the
   two cases of `acceptance.md` E17; progress and cancel; the budget of the contract.
6. **The store.** `save_combinations`, `combination_runs`, `load_combinations`,
   `delete_combinations`, `save_permutation`, `permutation`, `fold_features`, `baselines`; the four
   `ci` values in `metrics`. A database written before this change opens and keeps its rows.

## Done when

- `checks/builder-ml.py` passes with the new tests, inside its 300 s limit.
- The handoff lists every public name added or changed with its signature, gives the timings as
  printed, and says plainly where you departed from `contracts.md` and why.
