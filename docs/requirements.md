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

- **One die is one field of view, for now** (owner, 2026-12-14, fourth message). In the current data a
  die has exactly one `SITE`, so every feature of a die, whatever its physical position, comes from the
  same image, and LOFO and LODO form the same groups. "For now" is the owner's word: the program keeps
  the two schemes apart and must stay right when a die has several sites.

- **Scale** (owner, 2026-12-14, fifth message): one die holds **600 structures** and there are **50 dies**
  in all. A test on 400 rows is nowhere near enough. Everything that is measured or claimed to work is
  measured at this scale: 600 positions per die in the position grid and the alignment search, and a
  modelling table of up to 600 x 50 = 30,000 rows.

- **Layout and the project** (owner, 2026-12-14, sixth message): the 600 structures lie on a **grid**.
  TEM cuts only **one row or one column** of it. Within one **project** it is normally the same row or
  column every time, so different csv files of the project can share it. The alignment is therefore a
  property of the project, found once and reused by every csv **by default**.
- **Sharing is the default, not a rule** (owner, 2026-12-14, seventh message): a csv can still be
  aligned again on its own. Re-aligning one csv is a choice the user makes; it is never forced and
  never forbidden, and it does not change the project's alignment unless the user says so.
- **Grid size** (owner, 2026-12-14, eighth message): the 600 structures are **30 by 20**. Read by main
  as 30 rows by 20 columns (the question asked was "rows by columns"); nothing in the program may
  depend on it.
- **How much TEM there is now** (same message): "at present 2 wafers, one each". Read by main as: TEM
  exists on **two wafers, one die on each**, so two dies with TEM in all. To be confirmed by the
  owner. Consequences the program must state itself instead of failing or pretending: an STR-level
  model has only two groups, so LODO and LOWO are the same two folds; a DIE-level model has two
  points and cannot be validated.
- **Parallel work of the crew** (same message): keep running the roles in parallel (decision D-11).
- **Two levels, STR and DIE** (same message). Sometimes TEM is a **die-level mean**. Sometimes all
  features are averaged to die level and a **die-level model** is built and used to predict the
  values of other dies. So the program needs a structure-level (**STR**) and a die-level (**DIE**)
  system, both able to predict. A DIE-level model must also be able to predict **STR-level** values,
  because the owner wants to compare how well prediction does when the model is trained with
  STR-level TEM and when it is trained with DIE-level TEM (simulating the latter from the former).
- **Feature selection, folds and combinations** (owner, 2026-12-14, ninth message):
  1. Automatic feature selection: the user picks the candidate features, and the program selects
     automatically **the number of features the user sets**.
  2. **Every fold** of LODO, LOWO and LOFO can be saved as csv, to judge how stable a feature is
     across folds.
  3. The model performance of **every feature combination** can be saved as csv.
  4. The owner asked which other validation tests could be run, or whether this is enough. Main's
     answer, built unless the owner says otherwise (decision D-14): baselines (mean only, best single
     feature), a bootstrap interval over dies, and a permutation test. Offered and not built until
     asked for: a learning curve over the number of TEM dies, leave-one-lot-out, holding out a wafer
     zone (centre against edge), holding out one structure position.
- **Names that differ from the defaults** (owner, 2026-12-14, tenth message): if a feature name, or
  an image file name, is not like the present defaults, what must be changed so that everything
  downstream still works? Main's answer, built (decision D-15): feature names were never fixed (every
  numeric non-key column is a feature); what is added is a **name map stored for the project** (other
  headers for the key columns, rules and aliases that give a feature one name across csv files) and
  **image name patterns stored for the project**, both set in the GUI with a live preview, never by
  editing code.
- **What an image name is sure to hold** (owner, 2026-12-14, eleventh message): a **BSE** image has
  the text `Internal` and the text `Site` with the corresponding site number; an **SE** image has
  `topography<N>` and the site number in the same form. Nothing else of the file name is promised, so
  the built-in rules look for exactly these and ignore the rest of the name.
- **Plot size** (owner, 2026-12-14, twelfth message): when the GUI is enlarged, the text, the dots
  and the legends of a plot sometimes feel too small. So what a chart draws grows with the chart, and
  the user can set the size (decision D-17).
- **Tests run in the background** (owner, 2026-12-14, thirteenth and fourteenth messages): the owner
  noticed the small plot elements while the tests were running, and then said that the tests keep
  jumping to the foreground and disturb their work. No test window may be seen or take the foreground
  (decision D-18).
- **How a die is written** (owner, 2026-12-14): "make the die format (XINDEX, YINDEX)", then "or let
  it be compatible with these several forms". Read as: every usual way of writing a die in a TEM file
  is accepted, and the product itself writes and shows `(x, y)` (decision D-23).
- **Sections are cards** (owner, 2026-12-14): "the sections in some tabs have no clear card boundary;
  adjust it" (decision D-24, ui.md section 2).
- **Several csv are one training set** (owner, 2026-12-14; first asked what grouping csv files into
  one project dataset would bring, then said how they work): "we always take dies, a different
  number of them, from different csv (one csv is one wafer) for training, and then infer on other
  dies, which will be dies of unseen wafers." So: one csv is one wafer; the training rows are the
  dies that have TEM, spread over several csv with a different count in each; the model is then
  applied to the other dies and above all to wafers it never saw. The product's unit for analysis
  and modelling is therefore a set of csv, not one csv, and the validation that answers the owner's
  question is leave-one-wafer-out (decision D-25).
  The owner added: "the training itself holds the dies that are already aligned, which may come
  from different wafers (csv); the training is either STR-level or DIE-level; before it, the
  alignment of TEM and SEM must be done, whether STR or DIE level." Read as: alignment is a gate
  before training at both levels. At the DIE level it means each TEM die is matched to its die in
  the right csv (lot, wafer, die index); at the STR level it means, on top of that, the structures
  of the TEM series are matched to SEM positions. Only aligned dies enter the training set, and the
  program shows, per csv, which dies those are.
- **Model history, model registry, the formula** (owner, 2026-12-14): "a trained model also needs a
  model history and a model registry, and offer the complete formula, model to feature
  coefficients, that can be copied directly (if it is Ridge)." Read as: beside the record of every
  run, a short list of named models with versions and a stage (which one is in use), an
  append-only history of what happened to each, and the model written out as
  `TEM = intercept + coefficient * feature ...` in the features' own units, exact enough that the
  pasted formula gives the model's predictions (decision D-26).
- **What inference writes** (owner, 2026-12-14): "the output of inference must contain all the
  columns of the original csv that have nothing to do with features, and their predictions, and
  the GT (if that die has TEM)" (decision D-28).
- **CAREAREA is filtered first** (owner, 2026-12-14): "when aligning or training a model, the data
  must be filtered by CAREAREA beforehand, because it stands for a different landing energy, which
  measures different positions; they must not be mixed" (decision D-27). The earlier design let
  the user pick "All (pivot)", which put the features of several care areas side by side: removed.
  The owner added: "a care area is usually a number." So `1`, `1.0` and `01` are one care area,
  the lists sort by value, and a bare number is labelled where it is shown (decision D-29).
- **Within one care area every feature can be used together** (owner, 2026-12-15, correcting
  main, who had said that only the features of the aligned location group G1 could enter the
  training table and that G2 needed an alignment of its own): "not right. As long as the CAREAREA
  is the same, the features can all be mixed for training. A feature may also be a site-level
  average, and that can be used too." So the care area is the only wall. Inside it no feature is
  kept out of training because of where it was measured: a feature measured at the TEM positions
  enters with its value there, and a feature that is a site-level average, or that is measured
  elsewhere in the site, enters with its site's value on every row of that site (decision D-31).
  And, correcting main's "one value per die, no structure position": "that is not right either;
  there is still the die's average position." A site-level average is a measurement with a place:
  its row in the csv carries the average position of the die (site). It is shown and plotted there,
  and it is never described as having no position.
- **What a site average looks like, and the main feature** (owner, 2026-12-15, confirming main's
  reading and adding): "yes, a site average is one row per site, the other features are -999. TEM
  has a main feature that corresponds to it, so we choose one main feature and align it with TEM
  automatically." So the alignment is found on one feature the user names, the one that measures
  what TEM measures; it is stored with the TEM dataset and the care area and used by every
  automatic search (decision D-32). The owner then agreed that feature selection keeps the main
  feature in every fold by default ("keeping the main feature by default is fine").
- **Registering many files** (owner asked whether it slows the first loading): measured by main, a
  restart does not rescan (20,000 image names: window 0.37 s, ready 1.4 s, the same as 277 files);
  the scale case is in acceptance.
- **A csv can be a wafer, and TEM can name its csv** (owner, 2026-12-15, five numbered lines and
  two messages after them):
  1. "In LOFO, the same site coming from a different dataset is also a LOFO group": a site of one
     csv dataset is never held out together with the same site number of another dataset.
  2. "LOWO can tell wafers apart by the csv dataset names, besides WAFERID."
  3. "TEM can also use a new DATASET column to say which wafer a row belongs to, because a
     different name is a different wafer."
  4. "The TEM alignment gets a restriction to rows or to columns for the automation."
  5. "If G2/G3 still does not cross the threshold after this change, pause it; do the four items
     above first." (It still missed: Tk p99 63 to 77 ms, 3 to 4 of 30 switches over 50 ms. Paused.)
  6. "The Registry needs one more column, the path: some datasets have the same name and a
     different path, and the user cannot tell them apart."
  7. "In the Registry let the user change directly, for one csv or for a collection, what each
     column is, with a drop-down list (metadata, feature and so on), so that filtering at training
     is easier later."
  Main's reading, to be overturned by the owner where wrong: decisions D-41 (a collection says
  whether a wafer is lot + wafer id or one csv dataset), D-42 (the TEM DATASET column), D-43 (the
  search keeps to rows or to columns, in every automatic search), D-44 (the path column; the role
  of every column picked in its own drop-down for a csv or a whole collection; a metadata column
  can filter the training rows).
- **One csv is always one wafer** (owner, 2026-12-15, answering main's "if your data is always one
  csv per wafer, the default can become Each csv"): "always." So a csv is a wafer by default, in
  every collection and in "All SEM csv"; lot + wafer id stays as a choice nobody has to make
  (decision D-45, which changes D-41's default).
- **TEM can be assigned to a csv directly** (owner, 2026-12-15): "Besides the DATASET column
  inside the file, we can also assign directly: for example the TEM file holds only die, T<n> and
  so on, and we assign the TEM to a csv." So a TEM file that names no csv is given one by the
  user, when it is read and later (decision D-46). And: "With the assignment, the alignment
  after it is the same flow, and the automatic alignment can be done together as it is now."
  So how TEM found its csv changes nothing after it: the project's alignment, the main feature,
  the search over all dies and the check per wafer work on assigned TEM as on TEM matched by lot
  and wafer.
- **Nothing lies over a plot** (owner, 2026-12-15): "Also mind that some legends, or other
  things, cover the plot: move all of those outside, they must not affect the plot." So a legend,
  a statistics text, a note, a label or a message of the window is drawn outside the plot area of
  every chart, and the plot area holds the data only (decision D-47).
- **The sample data is one csv per wafer** (owner, 2026-12-16): regenerate `sample_data` as one
  csv, one wafer, the shape of the owner's data ("one csv is always one wafer").
- **Rows only / columns only is what was meant** (owner, 2026-12-16, on decision D-43): the
  restriction of the alignment search to rows or to columns is the right reading.
- **The metadata filter is not settled** (owner, 2026-12-16, on decision D-44's Rows line in the
  Model tab): "not so sure about the filter, think about it". The main session's answer is
  decision D-48: the condition belongs to the data scope beside the care area, for every tab,
  not to the Model tab alone. The owner may overturn it.
- **Reports to the upstream** (owner, 2026-12-16): send the three drafts R-3, R-4, R-5.
- **Model training lacks the fitting line** (owner, 2026-12-16): "model training is missing the
  fitting line". The charts of predicted against TEM (the Model tab's results, the Experiments
  Parity page, the compare view) drew the line y = x only; they draw the fitted line of the
  points as well, and say its slope and intercept, outside the plot.
- **Die-level predictions against the wafer radius** (owner, 2026-12-16, asked as a question:
  "is there die-level predictions vs waferrelradius?"). There was none. The owner, the same day:
  "the radius chart is to be made". **assumption** on its shape (the main session's reading; the
  owner may overturn it): it is one point per
  die, the die's prediction (`TEM_PRED_DIE`) against the die's radius on the wafer (the mean
  `WAFERRADIUS` of its rows), coloured by wafer, with the die's TEM marked where it has one; on the
  Predict page beside the wafer map, and for a run's own dies in its results.
- **Saving after inference** (owner, 2026-12-16, asked as a question): it exists, the Predict
  page's Output view, "Save output..." (one file per csv, or one file). Nothing is asked.
- **An extra name for a csv, shown when plotting** (owner, 2026-12-16, asked as a question: "can
  we give a csv an extra name and then show it when we plot?"). There was none. The main session's
  answer is decision D-49: a csv may be given a display name in the Registry; charts, legends and
  lists show it; the csv's own name stays its identity (TEM matching, records, saved files), so
  no number moves. The owner may overturn it.
- **Can csv be added to a collection, and do the other tabs follow?** (owner, 2026-12-16, asked as
  a question). Edit members does it and the tabs are told; that every tab shows the added csv is
  acceptance line B15, not yet proved in the window.
- **Images linked to a csv, and the csv's positions drawn on the image** (owner, 2026-12-16): "I
  want to link the images with the csv. An image folder can first be linked to a csv by hand; the
  csv holds the site name of each image, that is no problem." And: "I want to draw the physical
  positions of the csv on the image. Mainly I want to know how the physical positions of the
  csv's dies (sites) line up with the picture, so that image-based features can be taken out and
  used too. How is this best designed?" The main session's answer is decision D-50
  (docs/briefs/W8-image-positions.md): the link by hand first; then one placement per csv and care
  area that maps positions to pixels, found by the user on one site in the viewer and used for
  every site; then image features per position on the csv's own rows.
- **The images, the owner's four answers** (2026-12-16, to the main session's questions):
  1. "All of them are inside; the image is usually larger": every position of a site lies in
     its image.
  2. "WAFERXREL / WAFERYREL may be um or mm, not sure; the SEM image should be 1 nm or 0.5 nm per
     pixel, the whole thing is perhaps 2 um, so the match can be found, since the distance
     between the structure locations in the csv tells." The unit of the positions is not known
     beforehand; the scale is worked out from the spacing of the positions and the pixel size.
  3. "Different channels and LE all go to the same place; as long as they belong to the same
     wafer csv they are together; they can be told apart by site." An image folder holds every
     channel and every landing energy of a wafer; a site number tells the care area.
  4. "They are aligned; and average the four topography images into one, as one more image
     type, sumExternal." The channels of a site share one frame; `sumExternal` is a new image
     type, the mean of the four Topography images.
- **The image design confirmed, the pixel size typed by hand** (owner, 2026-12-16, on decision
  D-50): "1 and 0.5 nm/px: an option to type it by hand can be added. The rest is fine."
- **How to find image features** (owner, 2026-12-16): "We can start thinking about how to design
  the way to find features. After the corresponding physical positions are found, what then? An
  ROI, the gray level there, matched with the csv to see whether there is a correlation, may be
  one way. The alignment has to be made sure of first, doesn't it?" The main session's answer:
  decision D-51 (a placement is proved by a number before a feature is taken from it: the owner's
  own correlation, against chance, with an offset map and per site), and a proposal for the
  features (ROIs drawn once on the mean structure, plain statistics per ROI and channel, gray
  levels made comparable between images, then csv features like any other), which waits for the
  owner's reaction (docs/briefs/W8-image-positions.md).
- **The image features, confirmed** (owner, 2026-12-16): "The coordinate is the structure's
  centre; GLR is gray-level related; do 1 to 5 first. Generate matching SEM images to test
  with." So a csv position is the centre of its structure; the `GLR_*` features are gray-level
  quantities; decision D-51 and points 1 to 5 of the feature proposal are the owner's; the
  fixtures and `sample_data` get images that match their csv.
- **How the user places the positions: by profiles** (owner, 2026-12-17, after asking how the
  images and the csv positions are aligned at present and what the user must do): "I think a
  better way to align is to let the user set a ROI -> draw the y projection -> find and pick the
  starting position on the profile -> click the matching position in the physical plot drawn
  from the csv (row / col), as this position's y -> then the x projection, the same choice?
  After one starting point is chosen, the other matching positions can be found from the csv's x
  and y spacing. How about this?" So the main way to place is the owner's: a ROI, its two
  projection profiles, one peak of each pinned to a row and a column of the csv, the rest from
  the csv's spacing (decision D-52; drag, turn, flip and two points stay as the other ways).
- **No tilt; and the csv position is only approximate** (owner, 2026-12-17, on D-52): "Usually
  there is no tilt; they are periodic grid structures along the horizontal and vertical
  directions. But one very important point: the position the csv gives is only an approximate
  position; in fact we need to find the best point again at that position (the next step)." So
  a tilt is not handled by the profiles (two points remain for the odd case); and a placed
  position is a starting point, never the place a feature is taken from: every position is
  refined on the image first (decision D-53).
- **The best point and the size of the csv's error** (owner, 2026-12-17, to the main session's
  two questions on D-53): "The best point is the geometric point, yes; the error is under one
  pitch, even under half." So D-53 stands as written and is the owner's: the best point is one
  point of the structure's geometry, named once on the mean structure and found on every
  structure; the search window of half a pitch is enough; matching the csv to the peaks by order
  stays as the safeguard, and the fixture's seeded error goes up to half a pitch.
- **Rows and columns are not the same number** (owner, 2026-12-17, told that a grid whose rows
  and columns share one pitch cannot be told a turn of 90 by its profiles): "But row has 30
  while col has 20." So where the pitches are equal, the number of peaks decides: a profile
  with as many peaks as the csv has rows is the rows' profile (W8-ml-refine, first part).
- **Latency: only outliers are worked on for now; features first** (owner, 2026-12-17, told that
  the stall budget with real jobs was missed on a quiet machine in 4 of 13 runs, p99 up to 56 ms
  against 50, and that the merge waited on it): "If a delay has not reached the median +- 5
  standard deviations, there is no need to work on it for now; do the features first." The main
  session's reading (decision D-54): the budgets of ui.md section 9 stay as the targets and are
  printed with every check; a miss on a quiet machine stops nothing unless the reading is beyond
  the median + 5 standard deviations of that measurement's own quiet readings; the merge to main
  no longer waits on a miss inside that.
- **A layout does not move when data comes in; and it is not crowded** (owner, 2026-12-17): "Did
  the UI/UX reviewer find layouts that are too crowded, or layouts that change again as data
  comes in? Such changes are all not allowed, are they?" No reviewer had looked at either until
  then (the tests proved that nothing lies over a plot, that nothing is cut at the smallest
  window, and the latency). So it is a rule from now (decision D-55): the place and size of every
  panel, card, row of controls and table is the same before data, while a job runs, with the
  result and with an error; room for what comes later is kept from the start; a text that
  changes with the data is given its room or is cut with its whole form in a tooltip, and never
  pushes its neighbours. A reviewer's list of crowded and moving layouts is the first input.
- **The pixel size is almost always 1 or 0.5 nm/px; typing it is an option** (owner, 2026-12-17,
  asked whether the real images are exactly 1 or 0.5 nm/px, since the placing scale fitted from
  an approximate csv alone is only good to 2 to 3 %): "Almost always; letting the user type it
  in is also an option." So decision D-56 stands as the main session wrote it: the scale is the
  csv fitted on the peaks, taken as the known pixel size's scale when the fit cannot tell them
  apart; the known sizes are 1 and 0.5 nm/px, the tiff's own when it says one, or the one the
  user types; the screen says which scale was taken. A typed pixel size is therefore a field of
  the placing screen that is always there, not a hidden fallback.
- **Token use: the lean way** (owner, 2026-12-17, told where the tokens of the role agents went):
  "Switch to the lean way; small fixes use sonnet." Small fixes are dispatched on sonnet, small
  items of one role go in one dispatch, a follow-up goes to the agent that just handed back, and
  the skill's evals are not run unless asked.
- **A real structure, drawn by the owner: lines between bars (the "FSW" case)** (owner,
  2026-12-17, sketchpad case 20261217-104735, `docs/owner-sketches/log.md`; the drawing is a
  schematic, the numbers are the owner's):
  - Long bright bars along y; in the gap between two bars thin lines cross from bar to bar. FSW
    and FSH name the same lines. One csv row is one line (the place near its peak).
  - Seen as the gray projection along y of a strip in the gap, the lines are peaks, two to a
    pitch at unequal spacing, skewed, of unequal height, on a baseline that may trend along y.
    The thing to find is the top of a line's peak.
  - The strip: "for x, first work out the midline of the left and right bars, then take a few
    pixels to each side as the ROI width."
  - 1 nm/px, pitch 49 nm, lines to bars about 1 : 5 in brightness (so the lines are very dark).
  - The owner's order for finding the best point: "csv physical position + template matching,
    then fine tuning."
  - The image made from numbers (`sketchpad/fsw.py`, second answer): "The image counts as
    similar; the algorithm can be tried on it. It can find the peak centre and the geometric
    centre, two kinds, so that the user can compare them." (owner, 2026-12-17; decision D-57,
    `docs/briefs/W10-fsw-lines.md`.) So the generator's guessed numbers (bar 25 nm, gap 34 nm,
    the two lines of a pair 20.6 nm apart, 1 : 5 above the ground, the csv off by under half a
    pitch) stand until a real image says otherwise, and the best point is not one of the two:
    both are found and shown side by side.
  - The direction (owner, 2026-12-17): "One more worry about placing the csv on the image:
    might the csv's physical positions map onto the image in the opposite direction, because of
    the coordinates?" And: "The csv holds the measured mean gray level of FSW, so that too can
    be a ground for the placing. I looked at a real image: at the side there is an anchor
    pattern, a structure that has nothing to do with FSW. Does that information help?" So the
    flip is decided openly (brief W10-fsw-lines part B), the csv's FSW gray level is a ground
    for it (the D-51 score), and a real image holds an anchor pattern beside the lines (where,
    and whether in every image: asked).
  - Not yet said by the owner: how many columns and rows a real image holds, whether bars run
    through the image, how far the real csv is usually off.
- **The window size that counts** (owner, 2026-12-17, shown the Lines page crowded at
  1280 x 775): "Hardly ever used; do it for the large screen first; at least 1920 x 1080 must be
  right." New screens are judged at 1920 x 1080 and at the owner's 2048 x 1152 (125 %);
  1280 x 775 is not a gate for them.
- **The sketchpad is not part of the product** (owner, 2026-12-17): "this need not be tkinter
  based; it has nothing to do with the tkinter subject; it is a reference I give you for the SEM
  simulation, so we can develop the placing algorithm together"; later: browser based, for free
  drawing. It lives in `sketchpad/` with its own tests and is not bound by the hard limits below.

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
- The chosen alignment (series kind, which row or column, direction, offset) is stored **for the
  project** (one workspace is one project) per location group, and every SEM csv and TEM dataset of
  the project uses it. It can be overridden for one csv and TEM dataset, or for one wafer, and by hand.
  It is what the modelling table is built from.
- When a csv inherits the project's alignment, the program still checks it on that csv's own data: it
  shows the R2 the inherited alignment scores there and says so when a fresh search would pick another.
  Reuse must never be silent, because a csv that lacks a row of positions would number its rows
  differently.
- The user can also fix the series by hand ("TEM is row 7") and let the search settle only the
  direction and the offset.
- **assumption**: the TEM file itself may be wide (`die, T1, T2, ...`) or long (`die, structure, value`),
  and the die may be written as one column (for example `3,-2` or a die name) or as two (`XINDEX`,
  `YINDEX`), with or without lot and wafer columns. The importer shows a mapping preview and lets the
  user fix it. A TEM dataset that names no lot or wafer is attached to a wafer the user picks.
- TEM values can also be typed by hand in a grid (die by structure), and edited after loading.

### Two levels: STR and DIE (the main session's reading of the owner's eighth message)
- **STR level**: one row per TEM structure. Its features are the SEM values at the position the
  alignment pairs with that structure; its target is that structure's TEM value.
- **DIE level**: one row per die. Its features are each SEM feature averaged over the die; its target
  is the die's TEM: the value given when the TEM dataset has one value per die, otherwise the mean of
  the die's TEM structures (this is how DIE-level TEM is *simulated* from STR-level TEM).
- **assumption**: "averaged over the die" means over every valid position of the feature in the die
  (all 600), which needs no alignment. The alternative, averaging only the positions TEM cuts, is
  offered as a choice because it is the fairer partner of a mean over the TEM structures.
- A model is trained at one level and **evaluated at both**, under the same validation folds:

  | trained with | evaluated at STR | evaluated at DIE |
  |---|---|---|
  | STR-level TEM | the usual out-of-fold prediction | the STR predictions of a held-out die, averaged |
  | DIE-level TEM | the die model applied to the held-out die's STR rows | the usual out-of-fold prediction |

  The four numbers side by side are the comparison the owner asked for: what is lost by having only
  DIE-level TEM. Folds are by die or by wafer at both levels, so a held-out die is unseen at both.
- **Prediction**: a stored model of either level can be applied to any SEM csv of the project, to the
  dies without TEM as well: per die (a wafer map of predicted TEM) and per structure (along the row
  or column TEM cuts, or over the whole die).
- **assumption**: one run uses one TEM dataset. Training on a DIE-level TEM dataset and scoring
  against a different STR-level TEM dataset is not in version 1.
- A DIE-level model has one point per die with TEM. Under 3 such dies it cannot be validated at all,
  and under about 8 its scores mean little; the program says so in those words.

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
