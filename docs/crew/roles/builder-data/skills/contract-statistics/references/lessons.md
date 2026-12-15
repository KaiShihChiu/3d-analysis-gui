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
