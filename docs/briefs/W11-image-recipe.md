# W11: image features from training to inference (the image recipe)

Status: **agreed by the owner 2026-12-18 ("同意"), question 4 included.**

## The owner's words (2026-12-18)

- "假設我要從影像上得到更好的特徵 我要怎麼拓展到 training and inference ?"
- "我說的更好的特徵是跟原始CSV裡面的比較"
- "可以 寫出來"

Reading: the image features are the same kind of quantity as the csv's (a gray level on a
structure), measured again by us at the refined point. "Better" means: better than the csv's own
feature at predicting TEM. The owner wants to train with them and to predict on new wafers.

## What works today

- Place, refine, prove a placement (D-51), draw ROIs, Compute: `IMG_...` features are kept per csv
  and care area and ride with the csv's table; the Model tab lists them; a model can be trained
  and validated (LOWO, LODO, LOFO) with them.
- "Against TEM" (W9) screens csv features and image features on common rows. It is a screen, not a
  proof.

## What is missing

1. **One wafer at a time, by hand.** Every csv needs Place, Refine, Proof, Compute again. The lines
   ROIs can be copied; the rest cannot.
2. **A model knows names, not how they were made.** The same name `IMG_internal_strip_mean` made
   with another ROI, another point (peak top or centre), another norm or another strip width is
   another quantity. Nothing stops a prediction on it.
3. **No direct comparison.** "Is the image feature better than the csv's?" needs two experiments
   run and found again by hand.

## Requirements

### R1. The image recipe

A named, kept set of everything that decides what an image feature means, per care area:

- the kind of structure (grid or lines) and the channel;
- placing: the two ROIs (lines) or the ROI (grid), polarities, the pixel size rule (automatic or
  typed), the check feature;
- refining: the point in use (peak top / geometric centre / the named best point), strip half
  width, least match, least height, centre level, smoothing, x pitch by hand;
- features: the ROI set, the norm, whether differences and ratios are made.

Not in the recipe, because they are each csv's own: the offset, the direction (flip), each site's
own offset, the proof. They are found again per csv.

- A recipe is made from a csv that has all of it ("Keep as recipe ..."), named by the user, listed
  with its care area, date and the csv it came from. It has a digest (a short fingerprint).
- A recipe is never changed in place: an edit makes a new one (the old one stays, models point at
  it). It can be renamed and, when no model and no stored table uses it, deleted.
- Features computed under a recipe remember its digest. Features made by hand without a recipe
  stay possible; they are "no recipe" and a model trained on them says so.

### R2. Apply a recipe to several csv (batch)

- Choose a recipe and csv of the same care area (one, several, a collection). One job per csv, in
  the background, with progress and Cancel; the window stays live; the csv run one after another
  or in the process pool, never on the Tk thread.
- Per csv, in order: place (propose), direction, the proof against the check feature and its
  chance level, refine, compute, keep. **A csv whose proof fails gets no features**; the list says
  why in words ("the score 0.09 is not above chance 0.07", "the csv has 30 rows, the image shows
  29 lines", "site 4 has no image", "another image size").
- A result table: csv, state (done / refused / cancelled / already holds), the score and its
  chance, lines found of lines asked, the worst site, seconds. A double click opens that csv on
  the Place page as it was left by the job.
- A csv that already holds features of the same recipe and whose inputs did not change is not
  computed again.
- No TEM is needed for any of this: the gate is the csv's own check feature.

### R3. A model remembers the recipe; inference checks it

- Training with any `IMG_` feature stores, in the model's record, the recipe's name and digest per
  care area (or "no recipe").
- Predicting on a csv: for each `IMG_` feature the model needs, the csv must hold it **made under
  the same digest**. Otherwise the prediction is refused, with words that say which csv, which
  feature and what differs (no features at all / another recipe "A" against "B" / stale: the reason
  the table gives), and one button: "Apply recipe <name> to these csv" (R2).
- Nothing is predicted from a mix: a csv is predicted whole or not at all.
- The prediction report names the recipe beside the model.

### R4. The comparison: csv features against image features

On the Model tab, one action "Compare with image features":

- the user's chosen csv features are run as they are (A), then with chosen csv features replaced
  by chosen image features (B; the user pairs them, default: the check feature against the image
  feature with the highest screen r), and, when asked, with both (C);
- the same rows for all (the rows where every feature of every variant has a value; one n, said),
  the same folds, the same validation (LOWO by default), the same seed;
- one table: variant, features, RMSE, R2, each with its interval, and the difference B minus A per
  fold with how many folds improved; one sentence that says whether the difference is larger than
  the folds' spread, and when it is not, says that it is not shown;
- the three runs are kept as experiments, linked as one comparison.

The warning that belongs here: an ROI chosen on the "Against TEM" screen was chosen with the same
TEM. The comparison is honest only when the choice is made inside the folds or on other wafers.
First version: the sentence says this in words whenever the recipe's ROI set was made after a TEM
screen on the wafers being validated. Choosing ROIs inside the folds is not in this wave.

## Not in this wave

- New kinds of feature (line width, edge slope, height). The recipe is built to carry them later.
- Choosing ROIs automatically or inside the validation folds.
- Anything proved on a real image: every limit so far was set on simulated ones.

## The owner's answers (2026-12-18)

1. "先一個LE": one recipe is one care area (landing energy).
2. "該Die跳過 不用跳過整片": when the check fails, **that die (site) is skipped, not the whole
   wafer.** So the gate of R2 is per site: each site gets its own score against the check feature
   and its own chance level, its own count check and its own share of lines found; a site that
   fails gets no features and is listed with its reason; the other sites of the csv keep theirs.
   The csv's pooled proof (D-51) stays as the first gate for things that are the csv's as a whole
   (direction, scale): if that fails nothing of the csv can be trusted and the csv is refused.
   The result table gains per csv "sites done / sites skipped" and opens the skipped ones. A
   model's rows then simply lack the skipped dies (said in the load's words and in n).
3. "可選 LODO 或是 LOWO": the comparison's validation is the user's choice, LODO or LOWO (the
   Model tab's own setting; no hidden default beyond what that tab has selected). Not answered:
   replace or add. Both variants are run (B replace, C add) unless the owner says one is enough.
4. "詳細說明一下", then "同意": the proposal below is agreed.

### Question 4, the main's proposal: every feature table has a fingerprint, named or not

The named recipe is a convenience; the check must not depend on the user having named one.
Every kept feature table already knows its ROI set, point, norm and refine arguments. From them
the same digest as a recipe's is computed always. Then:

- a model stores the digest of the features it was trained on, whether a recipe was named or not;
- at prediction the csv's features must carry the same digest: made by hand with the same
  settings passes, made with other settings is refused with what differs, whoever made them;
- when the csv trained on did not all carry one digest (the user changed an ROI between wafers),
  training itself is refused for the image features, with the csv that differ named;
- a model trained before this wave has no digest: it predicts with a warning that says the
  settings cannot be checked, and the report carries the warning.

## Items (after the owner agrees; every dispatch on sonnet, the main verifies)

| item | role | what |
|---|---|---|
| W11-qa-recipe-fixture | qa | `fsw` with six or more wafers with TEM (LOWO needs them), one wafer whose proof must fail, one of another image size |
| W11-data-recipe | builder-data | the recipe's store, digest, features remember it; batch pieces as calls |
| W11-ml-recipe | builder-ml | the model record's recipe; the check at prediction; the comparison (same rows, folds, intervals) |
| W11-ui-recipe | builder-ui | "Keep as recipe", the batch dialog and result table, the refusal with its button, "Compare with image features" |
| W11-main-spec | main | contracts, ui.md, acceptance F11 |

## The window (the owner, 2026-12-18: "都同意可以做 做完之後一步一步推上去")

The wireframe docs/wireframes/recipe/round-1/wireframe.json (pages "Image features > Recipe and
batch" and "Model > Compare with image features") is agreed as drawn; no comment was sent. The
three comparison runs are kept as one comparison group in Experiments (the main's decision: the
pair link takes two, a group takes any number). Each finished step is committed and pushed.
