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

## L-234 — 2026-12-15 — [crew-qa] The first RECIPE split (die parity) put the TEM dies of four of six cs
- What: [crew-qa] The first RECIPE split (die parity) put the TEM dies of four of six csv all on B, because the TEM picks follow the radius ranking => rule: when a fixture adds a condition column, cross it with the TEM dies per csv in truth.json and assert that every condition value has TEM in every csv that needs it.
- Why: in W5-qa-by-dataset (run 20261215-170105-08ca01) the first RECIPE split by die parity put the TEM dies of four of the six csv all on B, because the TEM dies are picked along the radius ranking; an E28 filter RECIPE = A would have found no TEM in those csv. RECIPE is now A on die indices 2, 5, 8, 11 and 14, so every csv has TEM on both values
- How to apply: when a fixture adds a condition column (RECIPE, TOOL, any metadata a rows filter reads), write in truth.json the TEM dies or values per csv and per value (by_dataset's `tem_sites`, `n_tem_values_by_recipe`) and assert in tests/e2e/test_fixtures.py that every value has TEM in every csv a line needs it in
- Rule: When a fixture adds a condition column, cross it with the TEM dies per csv in truth.json and assert that every value has TEM in every csv that needs it
- Source: handoff-rule of run 20261215-170105-08ca01#8499e301bd

## L-264 — 2026-12-16 — [crew-qa] The first window walk on the new sample, with the line csv in sem/, al
- What: [crew-qa] The first window walk on the new sample, with the line csv in sem/, aligned to Column 0 (R2 0.46) instead of Row 7: a collection of two layouts reads one grid, and the old sample never showed it because its TEM matched nothing => rule: when a fixture's shape changes, walk the default flow (register, collect all, align, run) on it in the window before calling the fixture right.
- Why: in W6-qa-sample (run 20261216-072931-743d9a) the first window walk with the line csv in sem/ aligned to Column 0 rev +4 (R2 0.463) instead of Row 7: a collection of the grid and the line layout reads one 31 x 2 grid. The old sample never showed it because its grid_row TEM matched nothing on ALL_SEM ("is in 2 csv"); with the line moved to line/ the walk found Row 7 fwd +2, R2 0.8965, as truth.json says
- How to apply: after a fixture's shape changes (files per folder, csv per wafer, a new TEM form), run the default flow on it in the window, cloaked: register the folder, a collection with nothing touched, the TEM, Align all, a LOWO run (`tests/e2e/test_w_sample.py` does it for `real`), and compare with truth.json before calling the fixture right or asking main to regenerate sample_data
- Rule: When a fixture's shape changes, walk the default flow on it in the window and move every scenario of an old csv to a collection of the new ones
- Source: handoff-rule of run 20261216-072931-743d9a#3b76b480ac

## L-266 — 2026-12-16 — [crew-qa] G2 on one csv of the new sample did not start its LOWO run: one csv is
- What: [crew-qa] G2 on one csv of the new sample did not start its LOWO run: one csv is one wafer => rule: when a fixture splits a csv into one csv per wafer, any scenario that ran on the old csv runs on a collection of the new csv.
- Why: in W6-qa-sample (run 20261216-072931-743d9a) G2 was moved onto one csv of the new `real` (LOT01_W01); one csv is one wafer (D-45) and LOWO needs two, so check run 2 failed `test_G2_G3_run_in_the_application_and_no_switch_cancels_a_job` with "the model run did not start", a lost run of 474 s. G2 now makes the collection LOT01 (LOT01_W01 + LOT01_W02, the former LOT01_grid) and passes
- How to apply: when a fixture splits a csv into one csv per wafer, give every scenario and test that used the old csv a collection of the new ones (`S.former_files(truth, "LOT01_grid")`, truth.json `former`), never the first new csv, so the wafer count it relied on stays
- Rule: When a fixture's shape changes, walk the default flow on it in the window and move every scenario of an old csv to a collection of the new ones
- Source: handoff-rule of run 20261216-072931-743d9a#a7cfe04f14
