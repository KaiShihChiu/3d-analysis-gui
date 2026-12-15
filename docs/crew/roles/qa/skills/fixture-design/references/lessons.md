# Lessons behind lessons-qa-fixture-design

## L-17 — 2026-12-14 — [crew-qa] At first, 2-cell columns scored a pooled R2 of 0.73 although row 1 was
- What: [crew-qa] At first, 2-cell columns scored a pooled R2 of 0.73 although row 1 was "independent", which would have broken D2 => rule: score every series kind the contract lists (rows, 2-cell columns, every offset and direction) in the numpy check before calling a fixture right.
- Why: a fixture checked only on rows looked right while 2-cell columns of an "independent" row still scored 0.73 pooled; a check that skips a series kind the contract lists cannot vouch for the fixture
- How to apply: tools/synth/verify.py `candidates` covers rows, 2-cell columns, every offset and both directions; extend it with any new series kind before regenerating fixtures
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-204528-650ec4#06b2644065

## L-18 — 2026-12-14 — [crew-qa] A noiseless shape can be nearly ambiguous for a shorter window (tem_sh
- What: [crew-qa] A noiseless shape can be nearly ambiguous for a shorter window (tem_short, reversed r2 0.95) => rule: compute the noiseless worst wrong-window r2 of a designed profile for every TEM length used.
- Why: a profile unambiguous over its full length can match a reversed or shifted window when cut short (tem_short reversed r2 0.95, margin 0.07), so the fixture tests ambiguity it was not meant to test
- How to apply: for each designed profile and each TEM length in tools/synth/generate.py, compute the noiseless worst wrong-window r2 and keep it well under the true one (E-25 proposes a profile at 0.20)
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-204528-650ec4#78b81e14aa

## L-39 — 2026-12-14 — [crew-qa] The real grid_row RidgeCV R2 on FSW and BSW alone was 0.879, because t
- What: [crew-qa] The real grid_row RidgeCV R2 on FSW and BSW alone was 0.879, because the die-wide offset lives only in HGT and TEM => rule: when a fixture adds an effect seen by only some features, recheck every recovery bar with the features that carry it.
- Why: the die-wide offset d was added to GLR_HGT_L0 (+0.5d) and TEM (+0.75d) only, so a model on FSW and BSW alone could no longer reach the old R2 bar (0.879); a bar set before the effect silently measured a different fixture
- How to apply: after adding an effect in tools/synth/generate.py, list which features carry it, rerun the acceptance recoveries (E-lines, D-lines) with and without those features in a scratch numpy study, and update the bars and truth.json together
- Rule: When a fixture adds an effect that only some features carry, recheck every recovery bar with the features that carry it
- Source: handoff-rule of run 20261214-213322-1d4a46#69f5712d3c

## L-41 — 2026-12-14 — [crew-qa] Random grid profiles gave a wrong-window r2 of about 0.57 => rule: cho
- What: [crew-qa] Random grid profiles gave a wrong-window r2 of about 0.57 => rule: choose a fixture profile by its noiseless worst wrong window over every TEM length, and record that value in truth.json.
- Why: a randomly drawn profile matched a wrong window at r2 about 0.57 even without noise, so the alignment tests measured the profile's ambiguity rather than the search
- How to apply: `tools/synth/generate.py` `grid_profile(seed)` keeps the best of `PROFILE_DRAWS = 24` draws by `noiseless_worst` over `_grid_windows()` and writes `worst_wrong_noiseless` into truth.json; the shipped profile scores 0.47 on the grid and 0.14 on the line (same rule as L-18)
- Rule: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Source: handoff-rule of run 20261214-213322-1d4a46#efd796e064

## L-97 — 2026-12-15 — [crew-qa] A sparse text column in the fixture (NOTE, empty in its first 50 rows)
- What: [crew-qa] A sparse text column in the fixture (NOTE, empty in its first 50 rows) showed that the loader's 50-row role guess turns text into an all-NaN feature and loses it from the inference output => rule: fixtures carry one sparse text column so role detection is tested beyond its sample.
- Why: only per_wafer's NOTE column (text on a few rows, empty in its first 50) showed that `detect_roles` decided roles from a 50-row sample: NOTE became an all-NaN feature and `inference_output` dropped the file's text (E21, D-28); the fix (D-33, whole-file roles) came from that fixture
- How to apply: when a fixture is designed, add the column a sampled or first-rows guess would misread: text empty in the first rows (NOTE), numbers then words (OPERATOR in `per_wafer_edge`), a code with leading zeros (LAYER_CODE `0500`), and record in truth.json the role each should get
- Rule: Give a fixture the awkward column a sampled or first-rows guess would misread (text empty in its first rows), so the product is tested beyond its sample
- Source: handoff-rule of run 20261215-012410-ec25f7#298189ff70
