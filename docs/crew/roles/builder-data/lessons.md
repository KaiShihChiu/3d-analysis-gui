# crew-builder-data lessons

Role-level lessons (the repo-wide archive is `docs/lessons.md`, indexed by `lessons.md`). One line each: what went wrong, the rule now followed, the lesson id in the archive when it has one.

- 2026-12-14: a per-axis 2 % tolerance split a one-column group into one cluster per point => rule: test position_grid on every location-group shape (grid, single column, single point).
- 2026-12-14: an offset search allowing two-position overlaps ranked a degenerate candidate first (centred two-point r is +-1) => rule: every scored search gets a test where a degenerate candidate could win.
- 2026-12-14: the contract's 4x gap-ratio threshold missed the pooled 600-line (real ratio about 2.6) => rule: measure a contract's statistical threshold on the real-scale fixture before implementing it.
- 2026-12-14: a Bash call with a heredoc edit plus a grep was refused whole by the no-secrets hook, so nothing ran => rule: write edit scripts to the scratchpad with Write and run them alone; check the edit landed.
- 2026-12-14: after the grid moved to 30 x 20, a shuffled-TEM test asserting no die is determined failed: the chance level is per die over candidates, so about 5 % of 24 dies pass by luck => rule: assert a statistical guard at the rate it is built for, never as "none".
- 2026-12-14: with no name map the renamed SEM csv was sniffed as a TEM table (DIE_X/DIE_Y read as the die pair), against acceptance B9's "other csv" => rule: run every new fixture through sniff_csv before relying on its class.
- 2026-12-14: 600 vs 600 with every offset ran 1.95 s against a 2 s budget under load => rule: keep at least a 2x margin under every timing budget.
