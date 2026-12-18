---
name: lessons-builder-data-contract-statistics
description: "Use when you code, test or fix a tolerance, gap rule, cut-off, scored search or chance level, or a grid defect seen on one frame; open it before choosing a number: such rules broke on the 600-line, and scripts/chance_bound.py counts."
---

# contract-statistics

The contract's thresholds were written before real-scale data existed. Built as written, they passed the small fixtures and broke on the 600-line or a one-column group; and a best-of-many search finds a near-perfect fit in pure noise unless it is held against chance.

## Do first

- Generate the real preset (30 x 20 grid, 50 dies, D-8/D-13) and compute the statistic in a 20-line numpy study before coding it.
- Run it on every shape the contract lists: main grid, single column, single point, the pooled 600-line, each TEM length.
- Quote the numbers in the handoff; send a contract change to the main when the threshold does not hold.
- For a scored search, add a test in which only a degenerate or chance candidate can win.
- Report the best score against `chance_r2` for the number of candidates tried.
- Assert a chance guard at its rate (`scripts/chance_bound.py <n>`), never as zero passing.
- A defect on one frame: measure every frame of that layout first; a thin margin: hit and false-split rates over seeds.

## Rules

### Measure the contract's statistic on the real-scale fixture, on every shape it lists, before you build it

Before coding a ratio, tolerance or cut-off from docs/spec, compute the statistic it tests on the real preset, shape by shape, and quote what you find. If a shape breaks it, the contract changes first: ask the main with the numbers.

Why: the 4x gap ratio fitted the small grids, but the pooled 600-line has a jitter/spacing ratio of about 2.6; and the per-axis 2 % tolerance split a one-column group into one cluster per point because its span is near zero. Both showed only once that shape got its own test.

Example: `semlab/data/features.py` now has `SPLIT_RATIO = 4.0` with `WEAK_SPLIT_RATIO = 2.0` and `MEDIAN_RATIO = 16.0` in `gap_tolerance`, because a sorted-gap study on the line measured 2.6. A known limit stays: one die measured in both care areas on the 0.015-spaced line gives 1 x 1200, which gaps alone cannot resolve.

Lessons: L-2, L-7

### Give every scored search a test where a degenerate or chance candidate could win, and a chance level

A search that keeps the maximum of many scores needs a floor on what a candidate may be scored on, and a test with no true candidate in which the result must say "undetermined". Compare the best score with the chance level for the candidates tried; neither a higher min_pairs nor an adjusted R2 replaces it.

Why: a centred correlation over two points is always +-1, so a reversed +4 candidate with a two-position overlap ranked first. With TEM unrelated to SEM, the best of about 2,200 candidates on one die reached R2 1.00 at 3-4 pairs and 0.76 at 12 (D-10).

Example: `semlab/data/align.py` sets `MIN_OVERLAP = 3`; `chance_r2(n_pairs, n_dies, n_candidates)` is the Beta(1/2, (dof-1)/2) quantile at 1 - CHANCE_ALPHA / n_candidates; `by_die` carries `r2_chance` and `determined`. tests/data/test_project.py `test_shuffled_tem_is_under_chance` permutes TEM and asserts the best is under chance.

Lessons: L-3

### Assert a chance guard at the rate it is built for, never as none passing

A guard at alpha = 0.05 per die lets about one die in twenty through on unrelated data. Assert an upper bound from the binomial, or fix the seed and say in a comment why the bound holds.

Why: a shuffled-TEM test asserting that no die is determined passed on the old grid by luck and failed when the grid moved to 30 x 20.

Example: tests/data/test_project.py asserts `int(res.by_die["determined"].sum()) <= 3` over 24 dies with `RandomState(3)`; `python docs/crew/roles/builder-data/skills/contract-statistics/scripts/chance_bound.py 24` gives at most 5 for a 0.001 failure chance without a fixed seed.

Lessons: L-32

### Before fixing a tolerance reported on one frame, measure every frame of that layout, and each candidate fix's hit and false-split rates over seeds

A defect is reported on one frame; the product may read others. Compute the statistic (boundary ratio, medians, grid shape) on every csv of that layout alone, per care area and with both, and over ALL_SEM, and fix for the worst frame. Then, when a threshold misses by a thin margin, write a seeded study of the case and of the case it must not split (jitter-only axes), and report each candidate fix's hit rate and false-split rate over a few hundred seeds. Prefer a confirmation the data's structure gives over moving the number, and put a change of the rule's meaning into the facts' file names.

Why: E-392 reported LOT04_W02 of the 600-line as 1 x 1 on both care areas together (ratio 1.938 against the weak threshold 2; W01 2.508). Per care area, the product's path, both wafers read 1 x 1 at ratios 1.31 to 1.76, so a fix sized to the reported frame would have left them wrong. Over 200 seeds one such wafer has a ratio of 1.18 / 1.54 / 1.83 (p1 / p50 / p99): a threshold of 1.25 missed 5 % of wafers and split jitter-only axes up to 9 % of the time, while the die-structure check split 100 % and added 0 false splits (2 to 2000 dies, 2 to 60 points per die).

Example: `features.GAP_RULE = 2` and `_clusters_are_positions` (in `_gap_tol`): below ratio 2 a split is taken when the medians are `MEDIAN_RATIO` (16) apart and its clusters are positions. `store._whole_facts` and `_collection_facts_name` hold `["gap rule", GAP_RULE]` in their names, so every facts file is rebuilt once. tests/data/test_scale.py `OneWaferLineTest` holds each line wafer per care area; the 990-record grid comparison against the old code named the 14 records that changed, all of one line wafer.

When a layout breaks, do not assume the tolerance: print the frame's pitch and group on the failing set and on each part of it alone before changing a number.

Why: a mixed-unit collection was blamed on the grid's tolerance, but the stack held two units side by side, so pitch, groups and grids were all wrong; a tolerance change would have fixed nothing. The archive holds only the What of L-422 so far.

Lessons: L-272, L-273, L-422

## Before hand-back

- The handoff quotes the measured statistic for each shape the contract lists, and for a reported defect every frame of that layout (per care area and both).
- A changed threshold or split rule: its hit rate and false-split rate over seeds are quoted beside the old rule's.
- Every new search or guard has a chance-only test; its bound came from `scripts/chance_bound.py`.
- `py -3.12 -I checks/builder-data.py` is OK (it runs tests/data, which opens no window), and tests/data under `.venv` too.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/chance_bound.py`: the binomial bound for a chance-guard assert.
