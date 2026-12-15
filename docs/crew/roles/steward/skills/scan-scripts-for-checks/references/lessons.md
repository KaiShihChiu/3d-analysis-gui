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
