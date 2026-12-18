# The simulated dataset

`tools/synth` writes data at the real scale with its truth beside it. Read this at stage 4, before
the first tab, and whenever a preset or the truth must grow.

Contents

1. Why simulated data, and why first
2. What the generator writes
3. The presets
4. The awkward files
5. `truth.json`
6. Adapting the generator to a product
7. Using the truth in tests
8. Rules that keep a fixture honest

## 1. Why simulated data, and why first

- A window tried on three typed rows is fast, tidy and wrong about itself. Every problem of
  scale (a table that freezes, a chart with 600 tick labels, a combobox with 2,000 choices) and
  of dirty input (an empty file, a column of text where numbers belong) stays hidden until a
  user meets it.
- Real data usually cannot be put in a repository, shown in a report, or given to an agent.
- An application tested on its own output can be wrong and agree with itself. The generator
  knows what it put in (which features matter, which group has an offset, what each broken file
  is) and writes that down. Tests assert against the truth, not against what the application
  said last time.

So the dataset is generated before the first tab is built, at the scale of
`docs/requirements.md` section 3.

## 2. What the generator writes

The kit's generator simulates a world free of any domain; a product renames it (section 6).

- **Entities** are rows, keyed by `entity_id`. They belong to **groups** (one csv per group) and
  to a `category`.
- Each entity has measured **features** (`f01`, `f02`, ...) and, for a share of them, a
  **target**.
- A value that was not measured is the sentinel -999.

```
target = intercept + sum(weight[f] * f) + group_offset + category_effect + noise
```

- Only some features are informative; the truth names them and their weights.
- One feature is a noisy copy of another (redundant), so a selection that keeps both is visibly
  wrong.
- One feature per group is sparse (mostly missing).
- The files do not agree on their form, as real files do not. By group, in turn: canonical
  headers; headers in mixed case with blanks, plus extra columns; `;` as the delimiter with the
  columns in another order; long descriptive headers plus extra columns.

```
python tools/synth/make_dataset.py --out sample_data --preset real --seed 1
python tools/synth/verify.py sample_data
```

It writes `groups/group_01.csv ...`, `awkward/` and `truth.json` into the folder. The same preset
and seed give the same bytes on every machine: Python's own `random` and `csv`, fixed number
formats, `\n` line ends, standard library only.

## 3. The presets

| preset | what | time to write | used for |
|---|---|---|---|
| `small` | 3 groups of 200 rows, 8 features | under a second | package tests, most window tests |
| `real` | 12 groups of 5,000 rows, 24 features | seconds | building: `sample_data/`, the walk, acceptance |
| `large` | 6 groups of 100,000 rows, 16 features | about 20 s | latency: the scale that shows stalls |

Set `real` to the numbers the owner gave, and `large` to several times that: the first user with
more data than expected should not be the first test of it. Add a preset when the product has a
shape of data that none of these has (for example many small files: 2,000 groups of 50 rows
stress a folder scan and a list, not a table).

## 4. The awkward files

Every preset also writes `awkward/`, the files that break loaders:

| file | what it is | what the application must do |
|---|---|---|
| zero bytes | an empty file | say it is empty; go on with the others |
| a header and no row | | load it as zero rows, or say so |
| one row | | work: no statistic may divide by n - 1 = 0 silently |
| text in a numeric column | "n/a", "<0.1" | name the column and the row; treat as missing or refuse, as specified |
| duplicate keys | the same `entity_id` twice | say how many, and which rule was applied |
| a feature missing in every row | the sentinel written three ways: -999, -999.0, -999.00 | recognise all three as missing: the feature has no value at all |
| ragged rows | rows shorter or longer than the header | name the first bad line |
| a BOM with CRLF line ends | a file saved by a spreadsheet | read it as if it had neither |
| an unrelated csv | other columns entirely | say it is not this kind of file |
| a file three folders down | | be found by the folder scan |
| a huge file | far more rows than the others | not freeze the window while it is read |

For each: one sentence to the user that says what is wrong and what to do, and nothing else
stops. The truth says what each file is, so a test loops over them.

## 5. `truth.json`

What only the generator knows:

| key | holds |
|---|---|
| `preset`, `seed`, `tool`, `format` | how the folder was made |
| `files` | every file with its `bytes` and `sha256` |
| `columns` | the canonical names: `key`, `group`, `category`, `categories`, `features`, `target` |
| `missing` | the sentinel (-999) |
| `groups` | per group: `file`, `variant`, `delimiter`, `header` (canonical name to the header actually written), `extra_columns`, `n_rows`, `n_labelled`, `n_complete_labelled`, `missing` (count per feature), `sparse_feature`, `offset`, `first_id`, `last_id` |
| `relation` | `formula`, `intercept`, `informative`, `weights`, `group_offset`, `category_effect`, `noise_sd`, `redundant` (which feature copies which, with its noise), `feature_mean_sd` |
| `awkward` | per file: `file`, `what` (a sentence), `valid` (whether a loader should accept it), `n_rows`, and what is particular to it (`duplicated`, `feature`, ...) |
| `totals` | files, groups, rows, labelled rows |

`verify.py` checks a folder against its truth without using the generator's code path: every
file is there with its hash and no other; each group file has the rows, keys and missing counts
stated; the relation holds within the stated noise; each awkward file is what the truth says.
Run it in the check before the tests that read the folder. A fixture that was edited by hand,
half regenerated or mixed from two seeds still looks like data.

## 6. Adapting the generator to a product

Keep the mechanism, rename the world.

1. Write the product's files down first (`docs/requirements.md`): kinds of file, columns, the
   key, the sentinel, how files are named and nested, the sizes.
2. In `tools/synth/generate.py`, rename entity, group, category and the features to the
   product's words, and write the files in the product's forms, including every variation of
   header and delimiter the owner has shown or mentioned.
3. Put into the relation what the product is meant to find: the effect, the group that
   deviates, the outlier, the feature that matters and the one that does not. Whatever a tab
   claims to show must be something the truth states, or no test can say the tab is right.
4. Add the awkward files this domain really has (the owner's "sometimes the file has ..." is a
   file to generate that day).
5. Add what is not a table: images, logs, binary files. For images, draw them from parameters
   in the truth (positions, sizes, noise) so that what is measured on them can be compared.
6. Extend `truth.json` and `verify.py` together; a truth that is not verified drifts.
7. Keep it standard library only where possible, so the tool runs wherever the application
   does; numpy and Pillow inside the function that needs them.

## 7. Using the truth in tests

```python
from tools.synth.verify import load_truth, map_keys

truth = load_truth(folder)
names = map_keys(truth["columns"]["features"], table.columns)   # truth key -> the product's key
for key, weight in truth["relation"]["weights"].items():
    self.assertAlmostEqual(fit.coefficient(names[key]), weight, delta=3 * fit.stderr(names[key]))
```

- `map_keys` maps the truth's names to the product's by a stated rule, and fails with one
  message listing every name that does not map. Do not map by position.
- Assert against the truth with a tolerance that comes from the truth (the noise, the row
  count), never against a number copied from an earlier run of the application.
- Loop over `truth["awkward"]` rather than naming files in tests: a file added to the generator
  is then tested the day it is added.
- A test that needs another seed or another size generates into a temporary folder; it does not
  edit `sample_data/`.

## 8. Rules that keep a fixture honest

- **Never regenerate a folder that running tests may be reading.** `make_dataset.py --extend`
  adds what is missing and leaves every file that is already right untouched. Writing a folder
  afresh under a running suite gives half-written files and failures nobody can repeat.
- **The generator is versioned with the tests.** A change to the generator that changes bytes
  changes the truth and every hash; `verify.py` says so before any test does.
- **`sample_data/` is git-ignored and reproducible** from the preset and the seed. Fixtures the
  tests need are generated by the tests (into a temporary folder or a cached folder verified at
  start), not committed.
- **No real data in the generator**: no real names, identifiers or paths. A reader of the
  repository or the report must learn nothing about the owner's data beyond its shape.
- **Look at one file and one picture** after changing the generator. A column of zeros and a
  black image both pass a generator's own tests.
