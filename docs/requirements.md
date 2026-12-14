# SEM/TEM Lab: what the owner asked for

This file is the source of truth for the product. Sections 1 to 3 are the owner's words and answers.
Section 4 is the main session's reading of them: where a line there is marked **assumption**, it has not
been confirmed against real data and must stay easy to change (a setting or a mapping the user picks,
never a constant buried in code).

## 1. The request (owner, 2026-12-14, translated; original terms kept)

A GUI dedicated to recording ML experiments.

- Allowed: tkinter, Python 3.8, numpy, pandas, scipy, scikit-learn, Pillow and other native (standard
  library) packages. sqlite may be used if it is a native package (it is: `sqlite3`).
- Goal: supervised learning, and unsupervised feature extraction from images.
- Every GUI action must be low latency and concurrent, with separate threads, so that switching tabs
  does not affect other operations.
- Files are of two kinds: SEM images in a folder, and feature-based csv.
- The csv already holds processed SEM features. TEM data can be loaded or typed in by hand.
- csv columns: `WAFERXREL`, `WAFERYREL`, `WAFERRADIUS`, `<FEATURE_NAME>` such as `GLR_FSW_L0` (more than
  10 of them), `SITE`, `LOTID`, `WAFERID`, `XINDEX` (die location), `YINDEX` (die location),
  `RELATIVEID`, `CAREAREA` (for different landing energy), and others.
- Different features can have different physical locations (`WAFERXREL`, `WAFERYREL`), so in a row every
  feature that does not belong to that location is filled with `-999`.

Numbered scope (the owner's numbering skips 4):

1. Data registry from the same or different paths (one path can have nested folders).
   1. csv files: SEM feature csvs, and TEM csvs (`die, T1, T2, T3, ...` as structure names; they can be
      aligned to a series of feature values either in a column or in a row of a die, or one value per die).
   2. image files: in a folder, named `Internal_Site_<N>_.tiff` or `Topography<1,2,3,4>_Site_<N>.tiff`.
2. Feature analysis plotting across structures, per die and per wafer.
3. Automatic alignment between SEM features and TEM.
5. Supervised learning of SEM features against TEM, with LOFO, LODO and LOWO validation using RidgeCV,
   and automatic selection of features.

"First build one version: a high quality, low latency, efficient and user-friendly GUI."

## 2. The owner's answers (2026-12-14)

- **LOFO** is Leave-One-Site(FoV)-Out: group by `SITE`, one SEM field of view. LODO is Leave-One-Die-Out,
  LOWO is Leave-One-Wafer-Out.
- GUI text is **English**.
- Version 1 includes images: register and browse them with thumbnails, and extract basic unsupervised
  features (PCA, texture statistics) that can join the modelling feature table.

- **Automatic alignment** (owner, 2026-12-14, second message). The flow is: pick the SEM csv, then the
  die, then the feature; split that feature's measured points into rows and columns by their physical
  positions; align TEM to them; fit SEM against TEM. Sometimes TEM has more points than the SEM
  feature and sometimes fewer. Sometimes SEM runs in the opposite direction to TEM, so the TEM order
  must also be tried reversed and fitted again. The GUI must show a diagram of the feature's physical
  positions and the R2 of the best alignment.

## 3. Hard limits

- Python 3.8 syntax and standard library only, plus numpy, pandas, scipy, scikit-learn and Pillow.
  No matplotlib, no Qt, no pytest, nothing else, in the product and in its tests (`unittest`).
- The project environment is `.venv` (Python 3.8.20, numpy 1.24.4, pandas 2.0.3, scipy 1.10.1,
  scikit-learn 1.3.2, Pillow 10.4.0, Tk 8.6). The target machines may hold older releases of these
  packages, so use long-standing APIs only.
- The Tk thread never reads a file, queries sqlite, or runs numpy, pandas or sklearn work that can take
  longer than a frame. Such work runs in worker threads or a process pool and reports back through a
  queue the Tk thread polls with `after()`. Long work shows progress and can be cancelled.

## 4. The main session's reading

### SEM feature csv
- One row is one measured location. A row holds valid values only for the features measured at that
  location; the others are `-999` (a sentinel, to be read as missing, also when written `-999.0`).
- Columns that are not features (the key columns): `WAFERXREL`, `WAFERYREL`, `WAFERRADIUS`, `SITE`,
  `LOTID`, `WAFERID`, `XINDEX`, `YINDEX`, `RELATIVEID`, `CAREAREA`. Every other numeric column is a
  feature. Other non-numeric columns may exist and are kept as metadata. Column names are matched
  without regard to case, and the user can correct the detected roles.
- A wafer is (`LOTID`, `WAFERID`). A die is (wafer, `XINDEX`, `YINDEX`). A site is (wafer, `SITE`).
- `CAREAREA` separates landing energies: the same feature name measured at two care areas is two
  different predictors, so the feature table can be filtered by care area or pivoted on it.
- **assumption**: `RELATIVEID` numbers the measured locations inside a die or site. Its exact meaning is
  not known, so it is offered as one of the keys that can define a structure position, not relied on.

### TEM data
- TEM is the reference measurement (the target of the supervised model). A TEM csv names the die and
  holds one value per structure: `die, T1, T2, T3, ...`, where `T1...Tn` are structure names.
- Alignment is a search, not a fixed mapping (see the owner's second message in section 2):
  1. For the chosen csv, die and feature, take the rows where the feature is valid (not `-999`). Their
     (`WAFERXREL`, `WAFERYREL`) are the feature's physical positions in the die.
  2. Group the positions into **rows** (points that share a Y within a tolerance, ordered by X) and
     **columns** (points that share an X within a tolerance, ordered by Y). Each row and each column is a
     candidate SEM series.
  3. The die's TEM values `T1...Tn` are one ordered series. For every candidate SEM series, try TEM in
     its given order and **reversed**, and, because the two series can differ in length either way, every
     **offset** at which the shorter one lies as a contiguous window on the longer one.
  4. Score each candidate by the R2 of a straight-line fit between the paired TEM and SEM values, and
     keep the number of pairs beside it. The best candidate is the alignment.
  5. Show the feature's physical positions as a diagram of the die (rows and columns told apart, the
     aligned points labelled with their structure names), the best alignment's R2, the paired scatter
     with its fit line, and the other candidates ranked, so the user can see why one won and pick
     another.
- **One value per die** stays a separate, simple case: a single TEM value maps to the die's aggregated
  SEM feature, with nothing to search.
- **assumption** (the main session's, to guard the search against chance): with few points a high R2
  appears by luck, and a search over rows, columns, two directions and several offsets makes that
  likelier. So a candidate needs a minimum number of pairs (a setting, default 3), the pair count is
  always shown beside R2, and the same alignment can be scored **pooled over all dies of a wafer and over
  several features**, since the physical layout is the same in every die: the alignment that wins pooled
  is the one proposed, and a die whose own best differs is flagged rather than silently given its own.
- The chosen alignment (series kind, which row or column, direction, offset) is stored with the TEM
  dataset, can be overridden by hand, and is what the modelling table is built from.
- **assumption**: the TEM file itself may be wide (`die, T1, T2, ...`) or long (`die, structure, value`),
  and the die may be written as one column (for example `3,-2` or a die name) or as two (`XINDEX`,
  `YINDEX`), with or without lot and wafer columns. The importer shows a mapping preview and lets the
  user fix it. A TEM dataset that names no lot or wafer is attached to a wafer the user picks.
- TEM values can also be typed by hand in a grid (die by structure), and edited after loading.

### Images
- `Internal_Site_<N>_.tiff` and `Topography<k>_Site_<N>.tiff` with `k` in 1 to 4. `<N>` is the `SITE`
  number of the csv. One site therefore has up to five images (one internal, four topography channels).
- **assumption**: the lot and wafer of an image folder are not in the file name. They are guessed from
  the folder path (a path part equal to a known `LOTID` or `WAFERID`) and the user can set them.

### What the product is for
- Register data once, explore features across structures per die and per wafer, align SEM with TEM,
  fit RidgeCV models under the three leave-one-group-out schemes with automatic feature selection, and
  keep every modelling run as a record (what data, what settings, what features, what scores, what
  predictions) that can be reopened and compared later. That record is the "ML experiment record".
