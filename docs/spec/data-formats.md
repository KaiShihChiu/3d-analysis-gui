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

`tools/synth/make_fixtures.py --out <folder> --preset small|medium|large [--seed 7]` writes a folder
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
- `SITE`: one site per row of group A (2), one for group B, one for group C: 4 sites per die, numbered
  from 1 upward across the wafer in die order. `RELATIVEID` counts the positions inside a die from 1.
- `CAREAREA`: `LE500` and `LE1000`. Every position of groups A and B is measured in both (two rows);
  group C only in `LE500`. `LE1000` values are the `LE500` values times 1.03 plus noise.

### The relation to recover

Each die has a latent profile along the 6 columns of group A, row 0. Its shape is fixed, the same in
every die, and deliberately neither monotonic nor symmetric (`[0.0, 1.6, 0.4, -1.2, 0.9, -0.5]` times a
per-die amplitude between 0.7 and 1.3), plus a per-die offset, plus noise. This matters: R2 is a squared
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

### Presets

| preset | lots x wafers | dies per wafer | SEM rows about | images |
|---|---|---|---|---|
| `small` | 1 x 2 | about 60 | 7,000 | 2 wafers, internal + 4 topography, 64 x 64, 8-bit |
| `medium` | 2 x 3 | about 60 | 42,000 | 6 wafers, 256 x 256, 16-bit |
| `large` | 4 x 6 | about 60, and each position measured 5 times | 840,000 over 4 csv files, one of them at least 200,000 rows | none |

One SEM csv per lot under `sem/<LOT>.csv`. Images under `images/<LOT>/<WAFER>/`. An image is a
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
