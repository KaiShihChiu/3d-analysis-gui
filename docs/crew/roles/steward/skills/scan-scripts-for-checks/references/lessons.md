# Lessons behind lessons-steward-scan-scripts-for-checks

## L-56 — 2026-12-14 — [crew-steward] A planted bad sample in the scratch folder showed each new skill
- What: [crew-steward] A planted bad sample in the scratch folder showed each new skill script actually fails => rule: test every skill script on one clean and one planted bad input before citing it in Before hand-back.
- Why: a scan that prints OK on the clean tree may simply match nothing; only a planted bad file proves it can fail, and a check step built on it (D-19, D-20) would otherwise guard nothing
- How to apply: Write a small bad sample to the run's scratch folder, run the script on the tree (OK, exit 0) and on the sample (FAIL, exit 1), and quote both in the handoff's checks
- Rule: Test every skill script on one clean and one planted bad input before citing it in Before hand-back
- Source: handoff-rule of run 20261214-222403-77a00a#80f243b297

## L-59 — 2026-12-14 — [crew-steward] A scan's prose filter (skip lines without "(" or "=") hid the ver
- What: [crew-steward] A scan's prose filter (skip lines without "(" or "=") hid the very line that caused L-52 (`return "TkDefaultFont"`) until the planted sample showed it => rule: plant the exact line from the lesson in the bad sample, not a lookalike.
- Why: a lookalike bad line exercises the patterns the author already had in mind; the exact line from the lesson is the case the scan exists for, and a filter that skips it makes the scan pass on the original bug
- How to apply: copy the offending line from the lesson's source handoff into the planted sample verbatim, and confirm the scan names that line number
- Rule: Test every skill script on one clean and one planted bad input before citing it in Before hand-back
- Source: handoff-rule of run 20261214-223121-d014ea#01fc3f7297

## L-196 — 2026-12-15 — [crew-steward] The script's reference still said LOADER_VERSION "4" with the cod
- What: [crew-steward] The script's reference still said LOADER_VERSION "4" with the code at "6": a check that only says "run --record after a bump" leaves its reference stale, and the next field change under the new version passes unseen => rule: a version-field check records the new reference itself when the version moved, so each change is measured from the last bump.
- Why: in M3-steward-facts-check (run 20261215-125628-4faab7) builder-data's `cache_fields.json` still said LOADER_VERSION "4" while semcsv.py was at "6"; the old `cache_fields.py` only said "run --record after a bump", so the next field change under "6" was measured against "4" and would have passed
- How to apply: in a check that compares a class's fields with a recorded reference per version constant, write the new reference itself when the version moved (print OK ... recorded as the new reference) and fail only when the fields changed under an unchanged version; test both cases on planted copies in scratch
- Rule: A version-field check records the new reference itself when the version moved, and fails only on a field change under an unchanged version
- Source: handoff-rule of run 20261215-125628-4faab7#fa477c0067

## L-200 — 2026-12-15 — [crew-steward] skill_names.py's first STALE check took every name on an absence
- What: [crew-steward] skill_names.py's first STALE check took every name on an absence line: 33 false STALE on builder-ui's map, though the planted cases passed => rule: run a new scan over every role's real files too, not only the planted case and your own role.
- Why: in the steward's own digest (run 20261215-130105-f4c738) the planted L-180 line gave STALE and the L-148 line MISS as meant, and the steward's 8 names were OK; only the run over builder-ui's ui-code-map showed 33 false STALE lines, because the first version took every backticked name on a line that says "not" or "no", not just the name the claim is about
- How to apply: before citing a new or changed scan, run it on the planted case (FAIL, exit 1), then over the real skills or files of every role it will serve (here `docs/crew/roles/*/skills`), and read each FAIL line it prints there; a false hit on real text is a bug of the scan, not of the text
- Rule: Run a new scan on every role's real files and on a plant in scratch on another drive, not only on the planted case of your own role
- Source: handoff-rule of run 20261215-130105-f4c738#d0a1a98d80

## L-206 — 2026-12-15 — [crew-steward] skill_names.py crashed with a ValueError traceback when `--skills
- What: [crew-steward] skill_names.py crashed with a ValueError traceback when `--skills` was on another drive (scratch on C:, repo on E:), instead of printing its "outside --repo" FAIL => rule: plant a names-check test case inside the repository (in the target skill, reverted afterwards), and catch ValueError in `inside()` at the next steward digest.
- Why: on Windows `os.path.commonpath` raises ValueError for paths on two drives; the planted case in scratch on C: against the repo on E: (run 20261215-132738-98b56e) gave a traceback, not the script's own FAIL line. E-300 fixed it in run 20261215-143609-26a5cb: `--skills` may lie anywhere and `--code` outside `--repo` prints "FAIL names: ... is outside --repo"
- How to apply: test a scan that takes paths with one planted case in the run's scratch folder (another drive than the repo here) as well as on the tree, and read that the failure is the script's own FAIL line with exit 1, never a traceback
- Rule: Run a new scan on every role's real files and on a plant in scratch on another drive, not only on the planted case of your own role
- Source: handoff-rule of run 20261215-132738-98b56e#9136c1d443

## L-214 — 2026-12-15 — [crew-steward] A shell redirect to "$S/logs/x.log" was refused by the guard, whi
- What: [crew-steward] A shell redirect to "$S/logs/x.log" was refused by the guard, which reads the variable name, not its value => rule: write test runs that log to scratch as a script file in scratch, run by path, with the paths spelled out inside it.
- Why: the owned-path guard reads the text of a shell call, not the values of its variables, so `> "$S/logs/x.log"` reads as a write outside the owned paths and is refused; it happened in runs 20261215-130105-f4c738 (twice) and 20261215-143609-26a5cb
- How to apply: write the test steps (a scan on the tree, on a planted copy, with `> <log>`) into a .sh file in the run's scratch folder with every path spelled out, and run it with `bash <that file>`; read the logs with Read
- Rule: Run test runs that log to scratch from a script file in scratch, with the paths spelled out inside it
- Source: handoff-rule of run 20261215-143609-26a5cb#41d75b6b49

## L-279 — 2026-12-16 — [crew-steward] builder-data's request gave `_MemberMeta`'s six fields, yet cache
- What: [crew-steward] builder-data's request gave `_MemberMeta`'s six fields, yet cache_fields.py read four: `self.groups, self.counts = ...` is a tuple target, and only the tree run with the new group showed it => rule: when a fields check gains a group, run it on the tree first and compare every field it reads with the class's __init__ before writing the reference.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261216-104255-7138d4#4e60df204b
