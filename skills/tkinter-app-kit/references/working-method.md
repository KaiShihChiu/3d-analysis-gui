# Working method: the rules behind SKILL.md's short list

Five rules that came from numbers and files going wrong without any error. Each has the reason, the
pattern to follow, and what checks it (a stage gate in `docs/stages.json`, or a person).

Contents

1. Tests on random simulated data are rerun on seeds the author did not look at
2. Sizes and times are estimated at the real scale before a storage format is chosen
3. A threshold set on simulated data is marked "not yet shown on real data"
4. A file the app derives goes under the workspace, never into the user's data folders
5. Reviewers rerun the decisive tests themselves

## 1. Seeds the author did not look at

*Why:* the author shapes the code until the data of the seed they looked at goes through. A test on
simulated data that passes on seed 1 shows that seed 1 passes. Real data is a seed nobody looked at.

*Pattern.* The seed of every test that makes random data comes from an environment variable, with the
author's seed as the default:

```python
from tools.synth import seeds
SEED = seeds.env_seed(default=1)                  # APP_SEED when set, else 1
truth = generate.make_dataset(folder, preset="small", seed=SEED)
self.assertEqual(problems, [], seeds.said(SEED))  # "seed 481516; to reproduce: APP_SEED=481516"
```

```
python -m tools.synth.seeds 5                     # five seeds that are not the author's: APP_SEED=...
APP_SEED=48151623 python -m unittest discover -s tests/data -t .
```

Rules: the variable is read in one place (`tools/synth/seeds.py`; rename `ENV` for the product);
a bad value is an error, not a silent fallback to the author's seed; a failure message carries the seed;
`AUTHOR_SEEDS` lists the seeds used while building, and `seeds.unseen()` never returns one. The example is
`tests/data/test_seeded.py`; copy it for each suite that builds random data. A reviewer (rule 5) picks
the seeds, and the builder does not see them first. `make_dataset.py` reads the same variable when no
`--seed` is given. *Checked:* gates `seed-variable`, `seeded-test`, `seeded-test-passes` (stage 4) and the
`agents/reviewer.md` list.

A seeded test that fails on a new seed is a finding, not a flaky test: keep the seed in the test as a
fixed regression case, then fix the code.

## 2. Sizes and times at the real scale

*Why:* a storage format chosen on a sample (per-file JSON, one csv per image, a pickle) can be
ten times too big or too slow at the real count, and the change then touches every part. Ask, then
multiply, before choosing.

Ask the owner (once, in the requirements): the real image size (width x height, bit depth, channels), rows
per table, sites per wafer or items per batch, files per folder, how many runs are kept. Then fill, in
`docs/spec/design.md` section 10:

(Example numbers, to show the arithmetic.)

| what | real size or count | per unit | times | total | format chosen and why |
|---|---|---|---|---|---|
| raw image | 2048 x 1536, 16 bit, 1 channel | 6.3 MB | 600 sites x 24 wafers | 91 GB | not copied; read from the user's folder |
| derived mask | the same, 8 bit | 3.1 MB | same | 45 GB | npz per wafer, written under the workspace |
| feature table | 80 columns x 600 rows | 0.4 MB | 24 wafers | 10 MB | one csv per wafer |
| a fit | 3 s per site on one core | 3 s | 14,400 sites | 12 h one core, 1.5 h on 8 | a job per wafer with cancel and a batch result |

Rules: write the arithmetic (units, counts, product), not only the total; separate disk, memory (what is
held at once) and time (the slowest user action); state which row decided the format. A total over what
the machine has is a stage-4 finding to bring to the owner before anything is built. *Checked:* gate
`sizes-estimated` (the section is filled, not the template), and the owner's confirmation of stage 4.

## 3. "Not yet shown on real data"

*Why:* a threshold (a tolerance, a cut-off, a score limit, a "good enough" ratio) that works on simulated data
shows only that it works on data made by the generator that the same author wrote. Delivering it as a finding
misleads the owner.

Rules: every number set on simulated data is listed in `docs/spec/design.md` section 9 with the value, what it
was set on, and what would show it on real data; the walk-through report and the final message repeat the
list under that heading; the number in the UI that depends on it says so in its tooltip or caption when the
decision it drives is the user's ("threshold 0.35, set on simulated data"). The mark is removed only when a
run on real data is written in `docs/decisions.md` with the owner's words. *Checked:* gate `design-filled`
(section 9 filled, or "none" with the reason) and stage 10's confirmation; the review brief repeats the list.

## 4. Derived files go under the workspace

*Why:* a data folder belongs to the user: it may be a network share, a read-only archive, the lab's
record. A cache, a mask, an index or a converted copy written next to the data is a surprise there, can
overwrite what another program reads, and is lost or stale when the folder moves.

Rules: the app has one workspace folder (a user setting with a default under the user's application-data
folder, shown in the context bar or the settings), and every file the app writes goes in a subfolder of it,
named by the run and the settings fingerprint (`tkkit.core.fingerprint`) so that a result is never used with
other settings. The user's data folders are opened read-only. A step that needs to write there asks, and the
answer is a decision. *Checked:* test: a data folder made read-only (or hashed before and after a run) is
unchanged after the whole walk; the data layer's tests assert every path it writes starts with the
workspace; `docs/spec/contracts.md` states the workspace in the contracts of the data layer.

## 5. Reviewers rerun the decisive tests themselves

*Why:* a reviewer who reads the builder's report checks the report. The numbers in it are the builder's.

Rules: the review brief (`docs/briefs/review-N.md`, section "Rerun") names the decisive tests (the layout
test, the latency test, the seeded tests, the acceptance lines that carry the delivery) and the reviewer
runs them on their own seeds and prints their own output lines; a test that was only read counts as not
run. The reviewer opens the captures themselves (hashes differ between neighbours) and reads the layout code
for geometry that depends on data. A finding becomes a failing test or walk step first, then a fix. The hand-back
says which tests were rerun, with their counts. *Checked:* gate `review-brief` (section "Rerun" filled) and
`delivery-confirmed` (the reviewer's words recorded).

## The rest of the method

Measure before changing; a timing without the machine's state is not a number; a capture is evidence only
after it is looked at; a new widget is a new module; reproduce what the user reports in the walk first; record what
the user said in their words (`docs/requirements.md`, `docs/decisions.md`). These are in `SKILL.md`.
