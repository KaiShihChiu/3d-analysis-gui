# builder-ml W2b-ml-scale: Measure and fix semlab.ml at the owner's scale: 30,000 rows

The owner read the timing of W2-ml (three schemes on 400 rows by 30 features in 2.46 s) and answered:
400 rows is nowhere near enough; one die holds 600 structures and there are 50 dies. So the modelling
table reaches 600 x 50 = 30,000 rows, and LODO then has 50 folds that each train on 29,400 rows. Nothing
about `semlab.ml` counts as measured until it is measured there.

Read the two paragraphs headed **Scale** and "Accepted as built" that the main session added to
`docs/spec/contracts.md` section 2 (your three requests of W2-ml were accepted there), and decision D-7
(one die is one field of view in the current data, so LOFO and LODO form the same groups).

## Items

1. A frame builder in `tests/ml/frames.py` at the owner's scale: 50 dies over 2 wafers, 600 structures
   per die, one site per die, the same relation as group A, with 12 features and with 40 features
   (the extra ones constant within a die, as image features joined by site would be).
2. Timing tests that print and assert the budgets of contracts 2.2 **Scale**: three schemes with `auto`
   on 30,000 by 12 (under 30 s) and on 30,000 by 40 (under 90 s), `forward` on 30,000 by 40 (under 5
   minutes), in one process. Also print the peak memory of the largest run (`tracemalloc` or the
   resident size) and the pickled size of one fold batch.
3. Whatever those show to be slow or large, fixed: no n-by-n matrix anywhere, one decomposition per
   fold reused by selection where possible, `X` carried once per batch. Say what you changed and the
   before and after numbers.
4. Correctness at that scale: out-of-fold R2 above 0.8 and both true features selected in more than
   90 % of folds under LODO and LOWO; the leakage test (permuted target) repeated on 30,000 rows; the
   batched path through a real process pool still equal to `run_validation`.
5. Features that are constant within a die (the 28 extra ones) must not break a fold or be credited
   with skill they do not have: say what the model does with them and whether a warning is due.

## Done when

- `checks/builder-ml.py` passes with the new tests in it, within its 300 s limit: put the runs that
  take minutes behind an environment variable (`SEMLAB_SLOW=1`), run them yourself once with it set,
  and give their printed numbers in the handoff; the runs within the budgets of 30 s and 90 s stay in
  the default suite.
- The handoff gives every number above as printed, and says plainly if a budget is not met and why.
