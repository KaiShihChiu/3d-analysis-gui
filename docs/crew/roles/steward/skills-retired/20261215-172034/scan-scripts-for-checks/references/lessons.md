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

## L-197 — 2026-12-15 — [crew-steward] My Write to another role's skills/scripts was refused because no
- What: [crew-steward] My Write to another role's skills/scripts was refused because no digest target was set => rule: before an item that edits a role's skill script, ask main for `crew skills --mend <role>` in the dispatch; build and test in scratch meanwhile.
- Why: in M3-steward-facts-check (run 20261215-125628-4faab7) the guard refused the Write to docs/crew/roles/builder-data/skills/changing-what-others-read/scripts/cache_fields.py ("not the digest target of this run"): outside a digest a steward may write a role's skill scripts only under `crew skills --mend <role>`, so the tested files waited in scratch for another run
- How to apply: when a plan item that is not that role's digest edits files under a role's skills/, check the brief for a digest target or mend naming the role; if none, build and test in scratch, and hand the files back with a request to main for `crew skills --mend <role>` (or to copy them), and ask for the mend in the dispatch of such items from then on
- Rule: Before an item that is not a role digest edits that role skill files, ask main for crew skills --mend ROLE, and build and test in scratch meanwhile
- Source: handoff-rule of run 20261215-125628-4faab7#370c8fa836
