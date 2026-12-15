# Data formats and the synthetic fixtures

No real file was available when this was written. Section 1 to 3 say what the program accepts; section
4 says what qa generates so that every builder tests against the same data. Where real files turn out
to differ, this file is corrected first and the loaders follow.

## 1. SEM feature csv

Comma separated (`;` and tab are detected), one header line, UTF-8 (a BOM is tolerated). One row is one
measured location.

```
LOTID,WAFERID,SITE,XINDEX,YINDEX,RELATIVEID,CAREAREA,WAFERXREL,WAFERYREL,WAFERRADIUS,GLR_FSW_L0,GLR_BSW_L0,GLR_HGT_L1,EDGE_RGH_L0
LOT01,W03,12,2,-1,1,LE500,20.150,-12.300,23.61,41.27,38.90,-999,-999
LOT01,W03,12,2,-1,2,LE500,20.350,-12.300,23.78,41.02,39.11,-999,-999
LOT01,W03,13,2,-1,7,LE500,20.900,-12.100,24.18,-999,-999,63.50,-999
LOT01,W03,13,2,-1,9,LE500,21.400,-11.700,24.39,-999,-999,-999,2.41
```

- Required: `WAFERXREL`, `WAFERYREL`, `XINDEX`, `YINDEX`, and at least one feature column. The others
  are optional (see `ColumnRoles` in `contracts.md`). Names are matched without regard to case.
- `-999` (also `-999.0`, `-999.00`) in a feature column means "not measured at this location".
- Rows 1 and 2 above carry the features of one location group, row 3 another, row 4 a third: three
  groups, and no row holds all four features. That is the normal case, not an error.
- Any other numeric column is a feature; any other text column is kept as metadata.

## 2. TEM csv

The importer accepts these shapes. The long form the program keeps is in `contracts.md` 1.4.

**Wide, die in one column** (the shape the owner described: `die, T1, T2, T3, ...`):
```
die,T1,T2,T3,T4,T5,T6
"2,-1",31.2,31.9,32.4,31.1,30.8,32.0
"3,-1",30.7,31.5,,30.9,30.2,31.6
```
The die label may also be written `X2Y-1`, `(2,-1)`, `2_-1`, `2 -1`. An empty cell is a structure that
was not measured.

**Wide, die in two columns, with lot and wafer:**
```
LOTID,WAFERID,XINDEX,YINDEX,T1,T2,T3,T4
LOT01,W03,2,-1,31.2,31.9,32.4,31.1
```

**Long:**
```
lot,wafer,die,structure,value
LOT01,W03,"2,-1",T1,31.2
LOT01,W03,"2,-1",T2,31.9
```

**One value per die:**
```
die,TEM
"2,-1",31.6
"3,-1",30.9
```

A file without lot or wafer columns is attached to the lot and wafer the user picks in the mapping
dialog (`TemMapping.default_lot`, `default_wafer`).

## 3. Images

`Internal_Site_<N>_.tiff` and `Topography<k>_Site_<N>.tiff`, `k` in 1..4, `<N>` the `SITE` number. Also
accepted: without the trailing underscore, with it on the topography names, `.tif`, any case. 8-bit and
16-bit greyscale. The lot and wafer are taken from the folder path or set by the user.

```
<root>/LOT01/W03/images/Internal_Site_12_.tiff
<root>/LOT01/W03/images/Topography1_Site_12.tiff ... Topography4_Site_12.tiff
```

## 4. Synthetic fixtures (qa: `tools/synth/`)

`tools/synth/make_fixtures.py --out <folder> --preset small|real|large [--seed 7]` writes a folder
tree and a `truth.json` that records everything a test needs to assert against. The generator is
deterministic for a seed. `tools/synth/__init__.py` exposes
`make_fixtures(out: str, preset: str = "small", seed: int = 7) -> dict` (the truth) so tests can build
fixtures in a temporary folder.

### Geometry (all presets)

- Die pitch 10.0 by 12.0. A die with indices `(xi, yi)` has its lower-left corner at
  `(10.0 * xi, 12.0 * yi)` in wafer coordinates. Dies whose centre lies within radius 45 are present.
  `WAFERRADIUS = hypot(WAFERXREL, WAFERYREL)`.
- Location group A, 6 features (`GLR_FSW_L0, GLR_BSW_L0, GLR_TCD_L0, GLR_BCD_L0, GLR_HGT_L0,
  GLR_SWA_L0`): a grid of 2 rows by 6 columns inside the die, local positions
  `x = 1.0 + 0.8 * c` for `c` in 0..5, `y = 2.0 + 1.5 * r` for `r` in 0..1.
- Location group B, 4 features (`EDGE_RGH_L1, EDGE_LWR_L1, EDGE_LER_L1, EDGE_CDU_L1`): one column of 4
  positions, `x = 7.5`, `y = 1.0 + 2.0 * k` for `k` in 0..3.
- Location group C, 2 features (`OVL_X, OVL_Y`): one position, `(5.0, 9.0)`.
- Every position gets a jitter of at most 0.005 in each axis, so clustering needs its tolerance.
- `SITE`: **one site per die** (the owner's current data: one die is one field of view), numbered from
  1 upward across the wafer in die order, so every row of a die carries the same `SITE` and one die has
  one set of images. `RELATIVEID` counts the positions inside a die from 1. LOFO and LODO therefore form
  the same groups on the standard fixtures; `truth.json` says so (`"lofo_equals_lodo": true`).
- `awkward/multi_site.csv` (with its own `tem_multi_site.csv`) is one wafer of the same geometry with
  **two sites per die**, so that the case where LOFO and LODO differ stays tested. The split cuts
  through the TEM row itself (row 0 of group A is in one site up to column 2 and in the other from
  column 3; qa's correction: a split that kept the whole TEM row in one site would leave LOFO equal
  to LODO), which gives 24 LOFO groups against 12 LODO.
- `CAREAREA`: `LE500` and `LE1000`. Every position of groups A and B is measured in both (two rows);
  group C only in `LE500`. `LE1000` values are the `LE500` values times 1.03 plus noise.

### The relation to recover

Each die has a latent profile along the 6 columns of group A, row 0. Its shape is fixed, the same in
every die, and deliberately neither monotonic nor symmetric (`[0.4, 0.0, -0.5, -1.2, 0.9, 1.6]` times a
per-die amplitude between 0.7 and 1.3), plus a per-die offset, plus noise. (The first shape,
`[0.0, 1.6, 0.4, -1.2, 0.9, -0.5]`, made `tem_short` nearly ambiguous: its reversed window scored 0.95
without noise. qa found it and proposed this order of the same values, whose worst wrong window
scores 0.20. Rule for any profile: compute the noiseless score of the worst wrong window for every TEM
length used before calling the fixture right.) This matters: R2 is a squared
correlation, so a straight-line or symmetric profile scores the same forward and reversed, and a smooth
one scores nearly the same one position off. Only a profile with a shape makes the true direction and
offset identifiable, in the fixtures as on a real wafer. Then, per structure `j` in 0..5 of row 0:

```
GLR_FSW_L0[j] = 40 + latent[j] + noise(0.15)
GLR_BSW_L0[j] = 38 + 0.6 * latent[j] + noise(0.15)
TEM[j]        = 20 + 3.0 * (GLR_FSW_L0[j] - 40) - 2.0 * (GLR_BSW_L0[j] - 38) + noise(0.30)
```

The other group A features are noise correlated with nothing (two of them correlated 0.99 with each
other, to exercise the pruning). Row 1 of group A is an independent profile, so aligning TEM to row 1
or to a column scores visibly worse. Group B and C features are unrelated to TEM. With the right
alignment, the out-of-fold R2 of a RidgeCV model on group A is above 0.8 under all three schemes, and
`GLR_FSW_L0` and `GLR_BSW_L0` are selected in more than 90 % of the folds.

### TEM datasets written

| file | shape | what it tests |
|---|---|---|
| `tem/tem_forward.csv` | wide, die in one column, `T1..T6`, with `LOTID`, `WAFERID` | the plain case: best is row 0, forward, offset 0 |
| `tem/tem_reversed.csv` | the same values with the structure columns in reverse order | best is row 0, **reversed**, offset 0 |
| `tem/tem_short.csv` | `T1..T4`, which are structures 1..4 of the six (0-based) | TEM shorter than SEM: best is row 0, forward, offset **+1** |
| `tem/tem_long.csv` | `T1..T8`: the six plus one invented value before and one after | TEM longer than SEM: best is row 0, forward, offset **-1** |
| `tem/tem_long_format.csv` | long layout of `tem_forward` | the long importer |
| `tem/tem_per_die.csv` | `die, TEM`: the mean of the six | one value per die |
| `tem/tem_nolot.csv` | `die, T1..T6` for one wafer, no lot or wafer column | the default lot and wafer of the mapping |

TEM exists for 12 dies per wafer (TEM is scarce in practice), spread over the radius. In
`tem_forward.csv` two dies lack `T3` (an empty cell) and one die is listed that the SEM csv does not
have. `truth.json` holds, per TEM file, the expected `AlignmentSpec` for group A.

### The `real` preset: the owner's scale

The owner's data (2026-12-14): **one die holds 600 structures and there are 50 dies**, and a test on 400
rows proves nothing about it. `real` is therefore the preset every acceptance and latency line is
measured on, and what `sample_data/` holds. The `small` preset keeps the tiny geometry above and exists
only so that a unit-style test runs in a second.

Answered by the owner (2026-12-14): the 600 structures lie on a **grid of 30 by 20** (taken here as
30 rows by 20 columns; nothing in the program may depend on it); TEM cuts **one row or one column** of
it, normally the same one throughout a project, so csv files of a project share the alignment by
default and may be aligned again one by one. The grid is therefore the main case. The line layout
stays as a stress case only (the widest possible offset search and the largest modelling table).
**At present TEM exists on two wafers, one die on each** (main's reading of the owner's words): that
case is `tem/grid_row_2dies.csv` below and the program must behave well on it. The other TEM files
have 12 dies per wafer so that the method itself, and the DIE level, can be checked.

- 50 dies: 2 wafers of 25 dies (`LOT01/W01`, `LOT01/W02`), one site per die.
- Location group A, 6 features, **600 positions per die**, written as these SEM files:
  - `sem/LOT01_grid.csv`: **30 rows by 20 columns**, local `x = 0.5 + 0.45 * c`, `y = 0.5 + 0.35 * r`;
  - `sem/LOT02_grid.csv`: **a second csv of the same project**: another lot (`LOT02/W01`, `LOT02/W02`,
    50 dies), the same grid and the same latent profile per row, its own per-die amplitudes, offsets
    and noise. It exists to prove that the alignment found on `LOT01_grid.csv` is reused;
  - `sem/LOT03_fewer_rows.csv`: one wafer (`LOT03/W01`, 25 dies) whose grid has only rows 2..29 of the
    thirty (28 by 20), so that its own row numbers are shifted by two: the project's "row 7" is the
    wrong row here and its own search must find row 5. It exists to prove that reuse is checked;
  - `sem/LOT01_line.csv`: 1 row by 600 columns, local `x = 0.01 + 0.015 * c`, `y = 5.0` (stress case).
- Location group B, 4 features: 60 positions (a 6 by 10 grid, offset from group A). Group C: 1 position.
- Two care areas as above. That is about 66,000 rows per SEM file.
- The latent profile of the small geometry is replaced by a fixed random profile per series (one
  seeded draw per row of the grid, one for the line), the same in every die, scaled by the per-die
  amplitude, plus the per-die offset and noise: no two rows share a profile, and none is monotonic or
  symmetric. `TEM` follows the same relation to `GLR_FSW_L0` and `GLR_BSW_L0` as above.

TEM files of `real` (each with its expected `AlignmentSpec` in `truth.json`):

| file | SEM file | what it holds | expected |
|---|---|---|---|
| `tem/grid_row.csv` | grid | 12 dies per wafer, 16 structures: row 7, columns 2..17 | row 7, forward, offset +2 |
| `tem/grid_row_reversed.csv` | grid | the same, structure columns reversed | row 7, reversed, offset +2 |
| `tem/grid_col.csv` | grid | 12 dies per wafer, 24 structures: column 11, rows 3..26 | column 11, forward, offset +3 |
| `tem/grid_long.csv` | grid | 24 structures: row 7 whole (20), two invented values before and two after | row 7, forward, offset -2 |
| `tem/grid_row_2dies.csv` | grid | **the owner's present case**: one die on each of the two wafers, row 7 whole (20 structures): 40 values | row 7, forward, offset 0, above its chance level; a model of 40 rows in 2 groups |
| `tem/grid_row_full.csv` | grid | 12 dies per wafer, row 7 whole (20 structures): 480 values | row 7, forward, offset 0: the file the two levels are compared on |
| `tem/line_part.csv` | line | 12 dies per wafer, 80 structures: positions 200..279 | row 0, forward, offset +200 |
| `tem/line_full.csv` | line | **all 50 dies, all 600 structures: 30,000 values** | row 0, forward, offset 0 |
| `tem/per_die.csv` | grid | all 50 dies, one value each | one value per die |
| `tem/grid_row_lot02.csv` | `LOT02_grid` | 12 dies per wafer of LOT02, 16 structures: row 7, columns 2..17 | row 7, forward, offset +2: **the same as `grid_row.csv`**, inherited without a search |
| `tem/grid_row_lot03.csv` | `LOT03_fewer_rows` | 12 dies, 16 structures: the same physical row (its row 5), columns 2..17 | row 5, forward, offset +2; the inherited row 7 scores below 0.5 here |

**What the two levels need from the generator (decision D-12).** Besides the per-die amplitude and
offset of the latent profile, each die has a TEM offset `d` drawn from `N(0, 0.6)` that is carried by
a die-wide feature: `GLR_HGT_L0` gets `+ 0.5 * d` at every position of the die, and
`TEM += 1.5 * (GLR_HGT_L0's die shift)`, that is `+ 0.75 * d`. So there is something a die mean can
learn (the offset) and something it cannot (the shape along the row), and the comparison has a known
answer: trained with STR-level TEM the structure-level R2 is high; trained with DIE-level TEM the die
means are predicted well and the structures visibly worse. `truth.json` holds, for
`grid_row_full.csv`, the four expected ranges of `"levels"`: `str_str`, `str_die`, `die_die`,
`die_str` (out-of-fold R2 under LODO, measured by qa on the seed and widened by 0.05 each way).
`tem/per_die.csv` is the mean of row 7's 20 structures per die, for all 50 dies: a TEM dataset that
exists only at DIE level.

Measured by qa on seed 7 (`grid_row_full.csv`, LODO; the product gives the same four numbers):
`str_str` 0.959, `str_die` 0.976, `die_die` 0.956, **`die_str` -0.553**. The last is the lesson of
this fixture and is kept: a model trained on die means learns the die offset and cannot learn the
shape along the row, because the die means of the shape features barely vary from die to die; applied
to structures it is worse than predicting their mean. Whether real data behaves like this depends on
how much the features' die means vary, which is exactly what the comparison shows the owner. (On
builder-ml's own frame, where die means vary more, the same cell is 0.756.)

`truth.json` also holds `"project": {"group_a": {"from": "tem/grid_row.csv", "spec": ...}}` and, per
SEM file, `"inherits": true|false` and the R2 the inherited alignment is expected to reach (above 0.8
for `LOT02_grid`, below 0.5 for `LOT03_fewer_rows`).

`tem/line_full.csv` is the worst case for size: a modelling table of 30,000 rows by 12 features, 50
LODO folds each training on 29,400 rows. The model and the application are measured on it.

### Presets

| preset | wafers x dies | positions per die (group A) | SEM rows about | images |
|---|---|---|---|---|
| `small` | 2 x about 60 | 12 (2 by 6) | 7,000 | 2 wafers, internal + 4 topography, 64 x 64, 8-bit |
| `real` | 2 x 25 per lot, LOT01 and LOT02, plus one wafer of LOT03 | 600, as grid and as line | 66,000 per file, four files (LOT03: 30,000) | the 50 dies of LOT01, internal + 4 topography, 256 x 256, 16-bit |
| `large` | 8 x 25 (200 dies) | 600, grid | 265,000 in one csv | none |

The row counts above are rounded; the generator's `truth.json` holds the exact counts and tests assert
those, never this table. qa's first generator has a preset `medium` (built before the owner gave the
scale); `real` replaces it as what `sample_data/` and the acceptance run use, and `medium` may stay
as a quick middle size.

`small` writes one SEM csv per lot under `sem/<LOT>.csv`; `real` and `large` as named above. Images under `images/<LOT>/<WAFER>/`. An image is a
line-and-space pattern whose pitch follows the die's mean latent value and whose edge roughness follows
`EDGE_RGH_L1`, plus noise, so that image PCA has something to find; the internal image has a 6-row data
bar at the bottom (to exercise `crop_bottom`).

### Awkward cases (written by every preset under `awkward/`)

- `mixed_case.csv`: a SEM csv with headers like `WaferXRel`, ` xindex ` and a `;` delimiter.
- `no_optional.csv`: only `WAFERXREL, WAFERYREL, XINDEX, YINDEX` and three features.
- `all_missing_feature.csv`: one feature column that is `-999` in every row.
- `bad_rows.csv`: some rows with an empty `XINDEX`, some with text in a feature column.
- `die_relative.csv`: positions that are already die-relative (no die pitch in `WAFERXREL`).
- `not_sem.csv`: an unrelated csv (`name,qty,price`); `empty.csv`: a header and no rows; `broken.tiff`:
  a text file with a tiff name; `Internal_Site_x_.tiff`: a name that does not parse.
- `nested/a/b/c/`: a SEM csv three folders down, to prove the scan is recursive.
- `renamed/` (decision D-15: names that differ from the defaults), one wafer of the small geometry:
  - `renamed/sem_other_names.csv`: the key headers are `X_REL, Y_REL, DIE_X, DIE_Y, LOT, WAFER, FOV,
    CA` and every feature carries a prefix (`M1_GLR_FSW_L0` for `GLR_FSW_L0`); two features are
    named with another word altogether (`M1_OVL_DX` for `OVL_X`, `M1_OVL_DY` for `OVL_Y`). The values
    are those of the standard file, so with the right names the alignment and a stored model apply
    unchanged.
  - `renamed/tem_other_names.csv`: its TEM, as `tem_forward`.
  - `renamed/images/`: the same images named `S012_INT.tif` and `S012_TOPO2.tif` (site 12, internal
    and topography 2), and `renamed/images_by_folder/LOT01/W01/img_0012.png` (lot and wafer in the
    folders, one channel).
  - `truth.json` holds under `"renamed"` the `NameMap` that makes the csv equal to the standard one
    (key aliases, the rule `^M1_` to nothing, the two exact aliases `OVL_DX` to `OVL_X` and `OVL_DY`
    to `OVL_Y`), the image patterns (`S{site}_INT` as `internal`, `S{site}_TOPO{k}` as `topo{k}`,
    `{lot}/{wafer}/img_{site}` as `internal`) and the counts each must match.
