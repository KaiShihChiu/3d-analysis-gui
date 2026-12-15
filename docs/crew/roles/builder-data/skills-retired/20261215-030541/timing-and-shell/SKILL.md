---
name: lessons-builder-data-timing-and-shell
description: Protects timing claims and shell work in a machine shared with four other roles. Use when you time code beside the other roles or run shell work that a guard may refuse, which is every run.
---

# timing-and-shell

Up to five roles run at once (D-11), so a time measured under their load is not a measurement, and a budget met with no margin fails on the next loaded run. The guards read each Bash call whole, so one refused fragment throws away every step of it.

## Do first

- Keep every measured time at or under half its budget; say in the handoff whether the machine was quiet.
- Claim a budget only from a run with a quiet idle baseline; a timeout under load is rerun once before it is reported.
- Edit files with Edit/Write, never with a heredoc or a shell redirect.
- Multi-step shell work: Write a script to the literal scratch path, run it in a call of its own, then Grep that the change landed.
- Run nothing that opens a window (D-18): tests/data and checks/builder-data.py open none; tests/ui, tests/e2e and `python -m semlab` do.

## Rules

### Claim a timing budget only from a quiet baseline and keep a 2x margin under it

Time against a quiet baseline, keep the measured time at or under half the budget, and when a budget fails, find the slow step rather than retrying. A timing test should skip under load, not fail.

Why: 600 vs 600 with every partial offset took 1.95 s against a 2 s budget while other agents loaded the machine; strided views instead of fancy-index gathers brought it to 0.57 s.

Example: `semlab/data/align.py` `_score_offsets` scores the offsets with vectorised sums in chunks of `CHUNK_ELEMENTS`; tests/data/test_scale.py prints `[scale] ... 0.031` against budget 2. tests/ui/helpers.py `check_budget` shows the quiet-baseline pattern (fail on a quiet machine, skip under load); tests/data timing tests do not use it yet.

Lessons: L-8

### Edit with Write/Edit and run multi-step shell work as a script at a literal scratch path

Use the Edit and Write tools for every file change. Put a loop or a multi-step job in a script written to the scratch folder by its full path, run it alone, and check the result with Grep.

Why: a Bash call holding a heredoc edit plus a grep was refused whole by the no-secrets hook, so nothing ran; a path written as `$S/...` is refused too, because the guard does not expand it.

Example: instead of `cat > semlab/data/x.py <<EOF ... EOF; grep ...`, Edit the file, then Grep for the new line; a study script goes to `C:/Users/.../scratchpad/crew/builder-data/<run>/study.py` and runs as `.venv/Scripts/python.exe C:/Users/.../study.py`.

Lessons: L-27

## Before hand-back

- The handoff's `## checks` quotes each timing with its budget and the margin.
- Every file change was made with Edit/Write and confirmed by a Read or Grep.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
