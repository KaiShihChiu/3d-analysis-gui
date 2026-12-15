# Lessons behind lessons-builder-data-timing-and-shell

## L-8 — 2026-12-14 — [crew-builder-data] 600 vs 600 with every partial offset took 1.95 s against a 2
- What: [crew-builder-data] 600 vs 600 with every partial offset took 1.95 s against a 2 s budget while other agents loaded the machine; strided views instead of fancy-index gathers brought it to 0.57 s => rule: keep at least a 2x margin under every timing budget, because the check runs beside other agents
- Why: up to five roles run at once (D-11), so the same code takes two to ten times longer while another suite runs; a budget met with no margin fails on the next loaded run, and one met only on a loaded machine is not a measurement
- How to apply: take an idle baseline first (tests/ui/helpers.py `check_budget`: fail on a quiet machine, skip under load), claim a budget only from a quiet run, and keep the measured time at or under half the budget
- Rule: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Source: handoff-rule of run 20261214-210806-13446d#e857e94416

## L-27 — 2026-12-14 — [crew-builder-data] A Bash call with a heredoc edit plus a grep was refused whol
- What: [crew-builder-data] A Bash call with a heredoc edit plus a grep was refused whole by the no-secrets hook, so nothing ran => rule: write edit scripts to the scratchpad with Write, run them alone, and check that the edit landed
- Why: the guards read the whole Bash command; one refused fragment (a heredoc, an unexpanded `$VAR` path) discards every step of the call, and a role that does not look believes the edit happened
- How to apply: edit with Edit/Write; for a multi-step shell job Write a script to the literal scratch path, run it in a call of its own, then Grep for the change (same rule as L-19)
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261214-212244-dfd863#f12c28e348
