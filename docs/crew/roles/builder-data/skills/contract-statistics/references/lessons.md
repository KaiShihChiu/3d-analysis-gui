# Lessons behind lessons-builder-data-contract-statistics

## L-2 — 2026-12-14 — [crew-builder-data] The contract's per-axis 2 % tolerance split a one-column gro
- What: [crew-builder-data] The contract's per-axis 2 % tolerance split a one-column group into a cluster per point, which only showed up once group B and C got their own test => rule: test position_grid on every location-group shape of the fixtures (grid, single column, single point), not only the main grid
- Why: a tolerance relative to an axis span degenerates when a group has one column or one point (span near 0), so a rule correct for the main grid splits the small shapes; only a per-shape test shows it
- How to apply: list every location-group shape in the fixtures (grid, single column, single point, the 600-line) and compute the contract's statistic on each in a short numpy study before writing `position_grid`-like code; keep one test per shape
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-204501-ea2e2e#5b17eb9953

## L-3 — 2026-12-14 — [crew-builder-data] A search over offsets that allowed two-position overlaps ran
- What: [crew-builder-data] A search over offsets that allowed two-position overlaps ranked a spurious reversed +4 candidate first, because centred two-point correlations are +-1 => rule: for any scored search, add a test where a degenerate candidate could win and check it is excluded
- Why: a correlation over two centred points is always +-1, so any candidate with tiny overlap wins a max-score search; the search looked right on every honest case
- How to apply: give every scored search a minimum overlap (`MIN_OVERLAP = 3` in `semlab/data/align.py`), a test where only a degenerate or chance candidate could win, and a chance level for the number of candidates (see L-29)
- Rule: Every scored search gets a test in which a degenerate or chance candidate could win, and reports its best score against the chance level for the number of candidates tried
- Source: handoff-rule of run 20261214-204501-ea2e2e#bab2b27252

## L-7 — 2026-12-14 — [crew-builder-data] The contract's gap rule looked right on paper but its 4x thr
- What: [crew-builder-data] The contract's gap rule looked right on paper but its 4x threshold missed the pooled 600-line, whose real jitter/spacing ratio is about 2.6. A 20-line numpy study of the sorted gaps showed it before any code => rule: before implementing a statistical threshold from the contract, measure the statistic on the real-scale fixture and quote the numbers
- Why: contract thresholds are written before data exists; the 4x gap ratio fitted the small grids but the pooled 600-line has a jitter/spacing ratio of about 2.6, and a 20-line study found it in minutes where a built feature would have failed later
- How to apply: before coding any ratio, tolerance or cut-off from docs/spec, generate the real preset (D-8, D-13), compute the statistic on every shape the contract lists, quote the numbers in the handoff, and send a contract change to the main when it does not hold
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-210806-13446d#8ddb64c521

## L-32 — 2026-12-14 — [crew-builder-data] After the grid moved to 30 x 20, a shuffled-TEM test asserti
- What: [crew-builder-data] After the grid moved to 30 x 20, a shuffled-TEM test asserting that no die is determined failed. The chance level is per die over the candidates, so about 5 % of 24 dies pass by luck => rule: assert a statistical guard at the rate it is built for, never as "none"
- Why: `chance_r2` sets each die's level at 1 - CHANCE_ALPHA (0.05) over its candidates, so under no relation about one die in twenty is "determined" by luck; a test that asserts zero passed on the old grid by chance and failed when the grid changed (W2d)
- How to apply: in tests/data (test_scale, test_project), assert a chance-guard rate with a binomial margin (e.g. at most 4 of 24 dies at alpha 0.05), or fix a seed and say why; never `assertEqual(n_determined, 0)` on random data
- Rule: Assert a statistical guard at the rate it is built for (about alpha of the units pass by chance), never as none passing
- Source: handoff-rule of run 20261214-213321-6792d4#1c7dfadd12

## L-272 — 2026-12-16 — [crew-builder-data] qa reported one line wafer with both care areas as 1 x 1. Ev
- What: [crew-builder-data] qa reported one line wafer with both care areas as 1 x 1. Every (csv, care area) frame of that layout showed that both wafers read 1 x 1 in one care area, which is the product's path => rule: when a grid defect is reported on one frame, measure every csv and care-area frame of that layout before choosing the fix.
- Why: E-392 said LOT04_W02 of the 600-line read 1 x 1 on both care areas together (boundary ratio 1.938 against the weak threshold 2, W01 2.508). Measured per care area, the product's path, both W01 and W02 read 1 x 1, at ratios 1.31 to 1.76; a fix sized to the reported frame (a threshold just under 1.938) would have left the product's frames wrong.
- How to apply: before choosing a fix for a grid or tolerance defect reported on one frame, compute the statistic (ratio, medians, grid shape) on every csv of that layout alone, per care area and with both, and over ALL_SEM; fix for the worst frame, and keep a test per care area (tests/data/test_scale.py `OneWaferLineTest`).
- Rule: Before fixing a tolerance reported on one frame, measure every csv and care-area frame of that layout, and each candidate fix's hit and false-split rates over seeds, preferring a confirmation from the data's structure
- Source: handoff-rule of run 20261216-084558-1a36cf#2024807861

## L-273 — 2026-12-16 — [crew-builder-data] Lowering the ratio to 1.25 would have fixed the two fixture
- What: [crew-builder-data] A gap ratio lowered to 1.25 would have fixed the two fixture line wafers, but over seeds it missed wafers and split jitter-only axes; a die-structure check split every line seed with no false split => rule: when a threshold's margin is thin, look for a confirmation in the data's structure, and measure both its hit rate and its false-split rate over seeds before choosing.
- Why: over 200 seeds one line wafer of 25 dies in one care area has a boundary ratio of 1.18 / 1.54 / 1.83 (p1 / p50 / p99) with medians at least 20x apart. Ratio 1.25 missed 5 % of the wafers and split jitter-only axes up to 9 % of the time. GAP_RULE 2 (below ratio 2, split when the medians are 16x apart and the clusters are positions) split 100 % of the line seeds and added 0 splits on jitter-only axes (2 to 2000 dies, 2 to 60 points per die).
- How to apply: when a threshold misses a case by a thin margin, write a seeded study (scratch, written again each time) of the case and of the case it must not split, report each candidate's hit rate and false-split rate over a few hundred seeds, and prefer a confirmation the data's structure gives (`features._clusters_are_positions`) over moving the number; a change of the rule's meaning goes into the facts' file names (`GAP_RULE`).
- Rule: Before fixing a tolerance reported on one frame, measure every csv and care-area frame of that layout, and each candidate fix's hit and false-split rates over seeds, preferring a confirmation from the data's structure
- Source: handoff-rule of run 20261216-084558-1a36cf#276935d85e

## L-422 — 2026-12-18 — [crew-builder-data] A mixed-unit collection was blamed on the grid's tolerance b
- What: [crew-builder-data] A mixed-unit collection was blamed on the grid's tolerance but the stack held two units side by side, so pitch, groups and grids were all wrong => rule: before changing a tolerance for a layout that breaks, print the frame's pitch and group on the failing set and on each part alone.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-120631-7b9e2e#32cc4fd0cf
