# Lessons behind lessons-builder-ml-scores-that-can-leak

## L-1 — 2026-12-14 — [crew-builder-ml] A test expected the two true columns at the top of the |r| ran
- What: [crew-builder-ml] A test expected the two true columns at the top of the |r| ranking, but a 0.99 near-duplicate of one ranks with it => rule: tests on ranking or 'none' selection expect near-duplicates; only pruned methods (auto, forward) exclude them.
- Why: the wide fixtures carry near-copies of the true columns on purpose; a plain |r| ranking (and `none`) has no pruning, so a 0.99 copy ranks beside its original and a top-2 assertion is wrong, not the code
- How to apply: in tests/ml, assert that the true columns are in the top k plus their known near-duplicates for `none` and ranking; assert exclusion only for `auto` and `forward`
- Rule: Tests on a ranking or on the none selection expect near-duplicates of a true column; only pruned methods (auto, forward) exclude them
- Source: handoff-rule of run 20261214-204507-253e1c#4db8c590ee

## L-26 — 2026-12-14 — [crew-builder-ml] The leave-one-row-out score let 23 of 24 die-level noise featu
- What: [crew-builder-ml] The leave-one-row-out score let 23 of 24 die-level noise features into every fold at 30,000 rows (LOWO R2 -1.45), invisible at 400 rows => rule: a selection score leaves out the unit that features are constant within (the die), and every new feature kind gets a test at the owner's scale.
- Why: a die-level feature is constant over a die's rows, so leaving out one row still leaves its die in training and the feature looks predictive; with 400 rows and few dies the effect hid in noise, at 30,000 rows (D-8) it let 23 of 24 noise features through. In the small data-formats fixtures one site is one die's row, so LOFO and LODO coincide there and cannot show it (E-1)
- How to apply: score selection with `_GroupLoo` over `PreparedData.selection_groups` (die codes) whenever there are 3 or more groups (`semlab/ml/select.py` `_scorer`); every new feature kind gets a case in tests/ml/test_scale.py on `scale_frame`, beside a small-frame case
- Rule: Test every new feature kind, score and layout at both ends of scale, the real preset (30,000 rows, D-8) and the small fixture or gallery page; a result measured or tuned at one end is not claimed for the other
- Source: handoff-rule of run 20261214-210459-fb4d81#91fff01dd0

## L-38 — 2026-12-14 — [crew-builder-ml] One die at DIE level answered "every feature constant" instead
- What: [crew-builder-ml] One die at DIE level answered "every feature constant" instead of "too few groups" because the feature checks ran first => rule: check the group and die counts before anything that a tiny sample makes degenerate.
- Why: with one die every DIE-level feature is constant, so the feature check fired first and told the user "every feature constant", a wrong cause that sends them to fix their features instead of adding TEM dies
- How to apply: in `semlab/ml/validate.py` raise the "at least 2" / "needs at least 3 dies with TEM" MlError before the feature checks; 3-7 dies warn "N dies: N points; this score means little."; test 1, 2 and 3 dies at both levels
- Rule: Check the group and die counts before anything a tiny sample makes degenerate, so the message names the real cause
- Source: handoff-rule of run 20261214-213321-77949a#6cd8fa5d95

## L-76 — 2026-12-15 — [crew-builder-ml] Under LOWO the selection score left out dies, so 6 wafer-const
- What: [crew-builder-ml] Under LOWO the selection score left out dies, so 6 wafer-constant noise features (5.75 per fold) got in, and at 30,000 rows R2 was -2.85 where leaving wafers out gives 0.60 => rule: the selection score leaves out the unit the outer scheme holds out (the wafer under LOWO), falling back to dies only when the training rows hold fewer than 3 wafers.
- Why: under LOWO a die-out selection score let the wafer's other dies vouch for a wafer-constant feature: on 8 wafers of 1-8 dies with 6 wafer-constant noise features, noise per fold 5.62 and RMSE 2.258 against 2.00 and 1.237 with wafers left out; at 30,000 rows noise 5.75 -> 2.12 and R2 -2.848 -> 0.604 (run 20261215-000042-0d16b9)
- How to apply: `semlab/ml/validate.py` `_selection_units` picks the units the score leaves out: wafers (`PreparedData.selection_outer`) when the training rows hold 3 or more, else dies, else rows, each fallback with a fold note; `alpha_by="scheme"` uses the same units (`_alpha_units`); a new scheme or score names its held-out unit and gets a 30,000-row contrast in test_scale (`UnseenWaferScaleTest`)
- Rule: The selection score leaves out the unit the outer scheme holds out (the wafer under LOWO), falling back to dies only when the training rows hold fewer than 3 wafers
- Source: handoff-rule of run 20261215-000042-0d16b9#9b187a8185

## L-121 — 2026-12-15 — [crew-builder-ml] On per_wafer, auto selection reported "3 features", but that c
- What: [crew-builder-ml] On per_wafer, auto selection reported "3 features", but that came from the |r| ranking placing the true SITE_AVG_CD 3rd; without one die it fell to 6th and 5 noise features came in with it => rule: when judging a selection result, read where each true feature sits in the ranking and the inner error per k, and rerun with the smallest group left out.
- Why: on qa's per_wafer table (LOWO, auto) "3 features" rested on the |r| ranking placing SITE_AVG_CD 3rd; without the one-die wafer LOT03-W01 it ranked 6th and auto kept 8 (5 noise, EDGE_LWR_L1 -0.30), and the folds holding out small wafers kept 5 or 8; this led to D-34's backward pruning (run 20261215-031055-cfd71d)
- How to apply: before reporting a selection, give each true feature's rank in the |r| ranking (`select._auto_prefix`), the inner error per k and `k_ranked` / `pruned` per fold; rerun with the smallest wafer or die left out and quote both; `validate._unstable_warnings` names a final feature fewer than half the folds picked
- Rule: Judge a selection result by where each true feature ranks and the inner error per k, and rerun with the smallest group left out
- Source: handoff-rule of run 20261215-031055-cfd71d#0a70ac9ce4

## L-126 — 2026-12-15 — [crew-builder-ml] I first used the textbook one-standard-error rule (SE of the b
- What: [crew-builder-ml] I first used the textbook one-standard-error rule (SE of the best set's error over the held-out units). On wafers with a TEM offset, that SE (0.21 of an MSE of 0.69) came from the offsets both s [cut here: 56 of 456 characters] => rule: when a rule compares two models on the same held-out units, use the standard error of their paired per-unit difference, and do not read a standard error from fewer than 10 units.
- Why: the unpaired SE of the best set's error over 8 wafers was 0.21 against an inner MSE of 0.69, carried by the wafer offsets both sets share, and pruning dropped the true GLR_BSW_L0 whose removal cost +0.10; the paired SE from 5-9 units still lost a true feature in 3 of 8 folds, from 10 or more none (run 20261215-032233-ba2680)
- How to apply: `semlab/ml/select.py` `_prune_backward` takes the SE of d_u = m_u(smaller set) - m_u(lowest set) with weights n_u/n, margin = max(se, `prune_floor` x lowest), and below `PRUNE_MIN_UNITS` (10) units the floor alone; the per-unit errors come from `unit_errors` / `drop_one_units` on `_GroupLoo` and `_RowLoo`
- Rule: A rule that compares two models on the same held-out units uses the standard error of their paired per-unit difference, and reads no standard error from fewer than 10 units
- Source: handoff-rule of run 20261215-032233-ba2680#0465139207
