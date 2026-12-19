# Decisions — 3d-analysis-lab

Append-only. Written only by `crew decide`; each entry reaches its named roles once (at their next brief). Format: `## D-n — date — kind: title`, then **Why**, **Changed**, **Roles**.

## D-1 — 2026-12-14 — constraint: Runtime is Python 3.8 with tkinter, numpy, pandas, scipy, scikit-learn, Pillow and the standard library only
**Why**: Owner's hard limit for the target machines. No matplotlib, no Qt, no other third-party import anywhere, tests included (use unittest, not pytest). sqlite3 is standard library and is allowed. Run everything with .venv/Scripts/python.exe (3.8.20; numpy 1.24.4, pandas 2.0.3, scipy 1.10.1, scikit-learn 1.3.2, Pillow 10.4.0) and use no API newer than those.
**Changed**: -
**Roles**: all

## D-2 — 2026-12-14 — product: GUI text is English
**Why**: Owner's answer on 2026-12-14: column names and terms are English already and every Tk build shows it.
**Changed**: -
**Roles**: designer, builder-ui, builder-plot

## D-3 — 2026-12-14 — product: Every GUI action stays responsive: no file, sqlite, numpy or sklearn work on the Tk thread
**Why**: Owner's requirement: low latency, concurrent, switching tabs never disturbs running work. Work runs in worker threads or a process pool, reports through a queue the Tk thread polls with after(), and can be cancelled.
**Changed**: -
**Roles**: all

## D-4 — 2026-12-14 — product: Automatic alignment is a search over rows and columns, direction and offset, scored by R2
**Why**: Owner's second message on 2026-12-14: pick csv, die, feature; split the feature's points into rows and columns by physical position; align TEM to them and fit SEM against TEM; TEM can have more or fewer points than SEM, and SEM can run opposite to TEM, so the reversed TEM order is tried too. The GUI shows the feature's physical positions and the R2 of the best alignment. The full reading is in docs/requirements.md section 4.
**Changed**: -
**Roles**: designer, builder-data, builder-plot, builder-ui

## D-5 — 2026-12-14 — product: Validation schemes: LOFO is Leave-One-Site(FoV)-Out, LODO Leave-One-Die-Out, LOWO Leave-One-Wafer-Out
**Why**: Owner's answer on 2026-12-14. LOFO groups by SITE (one SEM field of view), LODO by die (LOTID, WAFERID, XINDEX, YINDEX), LOWO by wafer (LOTID, WAFERID). The model is RidgeCV with automatic feature selection.
**Changed**: -
**Roles**: all

## D-6 — 2026-12-14 — product: Version 1 includes image browsing and basic unsupervised image features
**Why**: Owner's answer on 2026-12-14: register and browse Internal_Site_<N>_.tiff and Topography<1-4>_Site_<N>.tiff with thumbnails, extract PCA and texture statistics, and let them join the modelling feature table.
**Changed**: -
**Roles**: all

## D-7 — 2026-12-14 — product: One die is one field of view in the current data: one SITE per die, LOFO and LODO coincide
**Why**: Owner's fourth message on 2026-12-14. The standard fixtures get one site per die (data-formats.md section 4), awkward/multi_site.csv keeps two sites per die so the case where the schemes differ stays tested, and the Model tab detects schemes that coincide, fits once and saves one experiment (ui.md section 6, acceptance E2b). The owner said for now, so nothing may assume it.
**Changed**: -
**Roles**: qa, builder-ui, builder-data, builder-ml

## D-8 — 2026-12-14 — product: Scale: 600 structures per die and 50 dies; nothing counts as measured below 30,000 rows
**Why**: Owner's fifth message on 2026-12-14, on reading a timing made on 400 rows: completely insufficient. The fixtures get a preset named real at that scale (data-formats.md section 4), every latency and acceptance line is measured on it (ui.md section 9, acceptance.md), and contracts.md sections 1.5 and 2.2 each hold a paragraph headed Scale with the budgets. Whether the 600 structures lie on a grid or a line, and how many have a TEM value, is asked of the owner; until answered both layouts are generated and both must work.
**Changed**: -
**Roles**: all

## D-9 — 2026-12-14 — architecture: Alignment is stored for the project and shared by its csv files by default; re-aligning one csv is optional
**Why**: Owner, 2026-12-14: the 600 structures are a grid, TEM cuts one row or column, normally the same one in a project, so csv files share it. Owner's correction: sharing is the default, a csv can still be aligned again by choice. So: project_alignment table per location group; alignment table keeps the exceptions (one csv and TEM dataset, one wafer); most specific wins (wafer, pair, project). An inherited alignment is always scored on the csv at hand and a differing fresh best is shown, never applied silently. search_alignment gets only=(row|col, index). Spec: contracts 1.5 and 1.8, architecture schema, ui 5, data-formats real preset (LOT02_grid, LOT03_fewer_rows), acceptance D6-D9.
**Changed**: -
**Roles**: all

## D-10 — 2026-12-14 — architecture: Every alignment R2 is reported with its chance level; dies under it are undetermined, not disagreeing
**Why**: builder-data measured (W2b-data-600): with TEM unrelated to SEM the best wrong candidate on ONE die reaches R2 1.00 at 3-4 pairs, 0.99 at 6, 0.76 at 12, 0.38 at 24; pooled over 24 dies 0.08 to 0.01. Pooled scoring is safe, one die is not, adjusted R2 does not help. r2_chance = Beta(1/2,(dof-1)/2) quantile at 1-0.05/n_candidates, dof = n_pairs - n_dies. Ranking unchanged. Spec: contracts 1.5 Chance level, ui 5, acceptance D10. Gap rule of contracts 1.3 accepted as built.
**Changed**: -
**Roles**: all

## D-11 — 2026-12-14 — process: Owner: keep running the roles in parallel (five at once), above the opus cap of 2
**Why**: Owner's word, 2026-12-14 ('維持'), asked twice about limits.concurrent.opus = 2 being exceeded by five opus roles.
**Changed**: -
**Roles**: all

## D-12 — 2026-12-14 — architecture: Two modelling levels, STR and DIE: train at one, score at both, predict with either
**Why**: Owner, 2026-12-14: TEM is sometimes a die-level mean; sometimes all features are averaged per die and a die-level model predicts other dies; a DIE model must also predict STR values so that training with STR-level and with DIE-level TEM can be compared. So: data.build_die_table (one row per die, features averaged over the whole die by default or over the TEM positions) and build_predict_table (STR rows of every die); ml level in config/model/result, CrossLevel (STR->DIE by averaging, DIE->STR by applying each fold's model), compare_levels (four cells), folds made of whole dies; Model tab Level STR|DIE|Compare; Experiments tab Predict page. DIE needs >= 3 dies with TEM, warns under 8. Spec: requirements 4, contracts 1.6, 2.2, 2.5, ui 6 and 8, data-formats, acceptance E8-E12.
**Changed**: -
**Roles**: all

## D-13 — 2026-12-14 — data: Fixtures follow the owner: grid 30 rows by 20 columns; TEM now on two dies (one per wafer) is a tested case
**Why**: Owner, 2026-12-14: '30 x 20' and '2 wafers, one each' (read by main as one TEM die on each of two wafers; to be confirmed). real preset: 30x20 grid, grid_row_2dies.csv for the present case (STR runs with 2 folds and a warning; DIE refused), grid_row_full.csv with 24 TEM dies for the level comparison, a die-wide TEM offset carried by GLR_HGT_L0. Small profile reordered to [0.4,0,-0.5,-1.2,0.9,1.6] (qa: the first made tem_short ambiguous).
**Changed**: -
**Roles**: all

## D-14 — 2026-12-14 — architecture: Selection of exactly k features from a ticked pool, per-fold csv, every-combination csv; baselines, bootstrap interval and permutation test added
**Why**: Owner, 2026-12-14: (1) the user picks candidate features and the program auto-selects the number the user sets; (2) every fold of LODO/LOWO/LOFO saved as csv to judge feature stability; (3) the performance of every feature combination saved as csv; (4) asked which other validation tests could run. Main's answer to (4), built unless the owner objects: baselines (mean only, best single feature), bootstrap interval over groups, permutation test; offered, not built: learning curve over TEM dies, leave-one-lot-out, wafer-zone holdout, leave-one-structure-position-out. The best of many combinations is scored by the folds that chose it, so it is labelled optimistic and kept apart from experiments. Spec: contracts 2.3, 2.5, 3.3 (HeatMap, Histogram), ui 6, acceptance E13-E17.
**Changed**: -
**Roles**: all

## D-15 — 2026-12-14 — architecture: Names differing from the defaults are told once per project: a name map for columns and features, patterns for image file names
**Why**: Owner, 2026-12-14: if a feature name or an image name is not like the defaults, how can downstream still work? Feature names were never fixed (every numeric non-key column is a feature). Gaps closed: key columns with other headers (aliases per role, 'Treat as SEM csv'), the same feature named differently across csv files of a project (rules and exact aliases applied at load, so alignment, models and prediction see one name), image names in other forms (templates with {site}, {channel}, {k}, {lot}, {wafer}, built from an example, with preview). All stored in the workspace, set in the GUI. Spec: contracts 1.2, 1.7, 1.8, ui 3 and 7, data-formats awkward renamed/, acceptance B9-B11, F4. Also: the cross-level range warning becomes a plain note (it fired on 46 % of a normal frame).
**Changed**: -
**Roles**: all

## D-16 — 2026-12-14 — data: Built-in image rules match tokens the owner vouches for: Internal + Site N is BSE, Topography<N> + Site N is SE
**Why**: Owner, 2026-12-14: 'BSE has Internal and Site with the site number; SE has topography<N> and the same Site number form.' Nothing else of the name is promised, so the defaults search for those tokens anywhere in the name, either order, case ignored, any N; channels are labelled BSE and SE N in the GUI. The project's own patterns (D-15) remain for anything else. Spec: contracts 1.7, ui 7, acceptance B11a.
**Changed**: -
**Roles**: all

## D-17 — 2026-12-14 — architecture: What a chart draws grows with the chart and has a user-set size; the interface has its own size setting
**Why**: Owner, 2026-12-14: when the GUI is enlarged, the text, dots and legends of a plot feel too small. One factor for everything that is not data geometry: effective = user x auto x display. Auto = clamp(sqrt(min(w/480, h/320)), 1, 1.8), on by default; user factor 80 to 250 % from View > Plot size, Ctrl+=/-/0 and Ctrl+wheel, remembered for the application; pixel sizes follow display scaling as fonts do; layout, thinning, hit testing and PNG export follow the factor. View > Interface size for the widgets. Spec: contracts 3.1, ui 2, acceptance G8.
**Changed**: -
**Roles**: all

## D-18 — 2026-12-14 — process: Owner: tests run in the background; a test window seen on screen or taking the foreground fails the check
**Why**: Owner, 2026-12-14: 'can the tests run in the background? they keep jumping to the foreground and disturb my work.' Rule for every test, probe, bench and check of every role: windows mapped outside the virtual screen, no taskbar button, cannot activate, never focus_force/lift/topmost/grab; the app honours SEMLAB_BACKGROUND=1; screenshots only from the window's own pixels without showing it. Enforced by checks/_watch.py beside every role check (polls the foreground window and the visible windows of the check's process tree; proved on a 3x3 window: reported, and an off-screen window: not reported). Spec: contracts 4, acceptance A4.
**Changed**: -
**Roles**: all

## D-19 — 2026-12-14 — process: cache_fields.py is a step of checks/builder-data.py: a pickled result's fields may not change without a LOADER_VERSION bump
**Why**: Steward's digest of builder-data's lessons (rule R-22, lesson L-43): adding SemTable.source_names would have broken old cached pickles. The script reads the fields with ast and compares them with its recorded reference; main wired it into the role's check. builder-data's rules.md (8 rules) approved by main the same day.
**Changed**: -
**Roles**: all

## D-20 — 2026-12-14 — process: The steward's scan scripts are steps of the role checks: desktop_scan and shadow_scan in checks/builder-ui.py, cache_fields in checks/builder-data.py (checks/_common.run_steps)
**Why**: Steward's digest of builder-ui's 12 lessons: desktop_scan flags windows made outside semlab.ui.background, focus and stacking calls, screen grabs, clipboard reads and kills by command-line pattern in tests/ui; shadow_scan flags widget attributes named after tkinter internals. Both pass on today's tree and fail on planted samples. builder-ui's rules.md (11 rules and the walk rule) approved by main.
**Changed**: -
**Roles**: all

## D-21 — 2026-12-14 — design: Every-combination table stays exact (equal to a run to 1e-8); its 30,000-row budget is given up: seconds on TEM-sized tables, minutes with progress and cancel on 30,000 rows
**Why**: builder-ml measured (W2e): 793 subsets take 1.65 s on 480 rows, and 209.6 s (100.4 s over 8 workers) on 30,000 rows against a 10 s budget, because RidgeCV's exact leave-one-row-out alpha needs a pass over the rows per alpha, subset and fold. A modelling table has rows only where TEM exists (a row or column of one die by the dies with TEM), so the owner's tables are hundreds to a few thousand rows. A number the owner can reproduce with a run is worth more than speed on a case they do not have; a faster alpha rule (GCV or leave-die-out) would be a named option later, never silent. Owner may overturn.
**Changed**: -
**Roles**: all

## D-22 — 2026-12-14 — process: text_scan (builder-plot) and loop_linalg_scan (builder-ml) are steps of their role checks; all five roles' rules.md approved
**Why**: Steward's digests M2b to M2f: 60 lessons under 44 rules, check-lessons green. text_scan flags a named font passed as a family (the cause of the serif chart text main saw in the real application) and text measured outside the cache; loop_linalg_scan flags a decomposition or BLAS dot per candidate, fold or feature inside a loop in semlab/ml. Both pass on today's tree and fail on planted samples.
**Changed**: -
**Roles**: all

## D-23 — 2026-12-14 — design: Owner: a die may be written in any usual form and the product writes (x, y); a Unicode minus must never lose the sign
**Why**: Owner, 2026-12-14: 'make the die format (XINDEX, YINDEX)' then 'or let it be compatible with these forms'. Main measured parse_die_label on 28 forms: all ASCII forms already read; but '(3, U+2212 1)', an en dash and full-width signs were read as (3, 1), a wrong die with no message. contracts 1.4: normalise before parsing; format_die_label(x, y) is the one written form.
**Changed**: -
**Roles**: all

## D-24 — 2026-12-14 — design: Owner: every section of every tab is a card with a clear boundary (one shared Card widget)
**Why**: Owner, 2026-12-14: 'the sections in some tabs have no clear card boundary; adjust it'. Registry and Features sections sit on the grey background with only a label; Alignment has boxes. ui.md section 2: one Card widget (white surface, one-pixel border, title line, same padding and gap everywhere), used by every tab and dialog.
**Changed**: -
**Roles**: all

## D-25 — 2026-12-14 — architecture: The unit of analysis and modelling is a collection of SEM csv (one csv is one wafer); alignment at die and structure level is a gate before training; the model is applied to other dies and unseen wafers
**Why**: Owner, 2026-12-14: training dies always come from several csv, one csv per wafer, a different number of dies in each, and the model is then applied to other dies and to unseen wafers; alignment of TEM and SEM must be done first, STR or DIE level. As built every tab takes one csv, so LOWO could not run on the owner's data. Spec: contracts 1.8 (collection, tem_coverage, append_tem_values), 2.2 (train_wafers, SEEN, per-wafer scores, wafer_curve), ui.md 2, 5, 6, 8.
**Changed**: -
**Roles**: builder-data, builder-ml, builder-ui, qa

## D-26 — 2026-12-15 — architecture: Model registry with versions and stages, an append-only model history, and the copyable exact formula of a ridge model
**Why**: Owner, 2026-12-14: a trained model needs a model history and a model registry, and the complete formula (model to feature coefficients) that can be copied directly. Experiments stay the record of every run; a registered model is a named, versioned choice with one version in use. The formula is written from FinalModel.coef and intercept in the features' own units at round-trip precision so the paste reproduces predict(). Spec: contracts 2.6, ui.md 8b, acceptance E19.
**Changed**: -
**Roles**: builder-ml, builder-ui, qa

## D-27 — 2026-12-15 — architecture: One care area at a time: alignment, training and prediction are filtered by CAREAREA first; an alignment belongs to its care area; All (pivot) is removed
**Why**: Owner, 2026-12-14: alignment or model training must be filtered by CAREAREA beforehand; it is a landing energy that measures other positions and must not be mixed. The earlier design offered All (pivot). The rule is held by the functions (DataError on a frame of two care areas) and by the key of every stored alignment. Spec: contracts 1.3, ui.md 2, acceptance E20.
**Changed**: -
**Roles**: builder-data, builder-ml, builder-ui, qa

## D-28 — 2026-12-15 — architecture: The inference output is one row per row of the original csv with every non-feature column of the file, the predictions and the ground truth where the die has TEM
**Why**: Owner, 2026-12-14: the output of inference must contain all the columns of the original csv unrelated to features, their predictions, and the GT if that die has TEM. Spec: contracts 1.6 (inference_output, write_inference_csv, SRCROW), ui.md 8 Predict Output pane, acceptance E21.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-29 — 2026-12-15 — architecture: A care area is usually a number: one spelling per care area (1, 1.0, 01 are '1'), natural order, labelled where shown; lot and wafer drop a trailing .0 and TEM wafers match by number only with a note
**Why**: Owner, 2026-12-14: care area is usually a number. Measured on the loader as built: 1.0 read as '1.0', 01 as '01', 5e2 as '5e2', sorted as text. Across the csv of a collection that splits one landing energy in two and loses a stored alignment; the same artefact on WAFERID ('3.0') would leave TEM dies unmatched. Spec: contracts 1.3, ui.md 2.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-30 — 2026-12-15 — architecture: Selection and the choice of alpha leave out the unit the validation scheme holds out (wafers under LOWO); RidgeCV's row rule stays as the named alternative
**Why**: builder-ml W3-ml-unseen measured on 30,000 rows with a TEM offset per wafer: selection that left out dies let 5.75 wafer-constant noise features into each fold (R2 -2.85); leaving wafers out gives 2.12 and R2 0.60. Alpha chosen by single rows took 0.01-0.3 in every fold. The owner's question is a wafer the model never saw, so every inner choice must be made the same way. ValidationConfig.alpha_by = 'scheme' (default) | 'rows'. The owner may overturn the default.
**Changed**: -
**Roles**: builder-ml, builder-ui

## D-31 — 2026-12-15 — architecture: Inside one care area every feature enters the training table: at the TEM position when its group is aligned, else as its site's value or mean; a site-level average has a position
**Why**: Owner, 2026-12-15, correcting main: as long as the CAREAREA is the same the features can all be mixed for training; a feature may be a site-level average and is usable too; and such a feature still has the die's average position. As built a feature whose location group had no alignment was left out of the table and the pool. Spec: contracts 1.6 (enters: structure, site, site_mean), ui.md 6.
**Changed**: -
**Roles**: builder-data, builder-ui, builder-ml, qa

## D-32 — 2026-12-15 — architecture: The alignment is found on one main feature the user names per TEM dataset and care area; it is stored, used by every automatic search, kept by selection and shown as a baseline
**Why**: Owner, 2026-12-15: TEM has a main feature that corresponds to it; we choose one main feature and align it with TEM automatically. As built the search took the feature at hand or pooled a group. Spec: contracts 1.8 (set_main_feature, main_feature, suggest_main_feature; ValidationConfig.main_feature, SelectionConfig.keep), ui.md 5.
**Changed**: -
**Roles**: builder-data, builder-ml, builder-ui, qa

## D-33 — 2026-12-15 — design: D-33: a column is a feature when at least half of its non-missing cells in the whole file read as numbers; a hand-set role is never changed by the load
**Why**: builder-data built main's first wording (any text cell makes the column meta). One ERR written by a tool into a real feature would then remove the feature for the whole wafer, and a role set by hand was overwritten. Main's decision, the owner may overturn it: text cells of a feature are read as missing and counted in a warning; a column whose non-missing cells are mostly text is a column of the file and is kept in the inference output (D-28).
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-34 — 2026-12-15 — design: D-34: auto selection prunes backwards to the smallest set within one standard error of the best inner error, and warns on a feature picked in under half the folds
**Why**: builder-ml showed on per_wafer that one TEM die decides between a 3-feature and an 8-feature formula: auto ranks by correlation and tries only the top 1,2,3,5,8,10, so a true feature ranked 6th drags five noise features in. RMSE hardly moves (0.302 to 0.305) but the noise features stand in the formula the owner copies. Main's decision, the owner may overturn it; the main feature is still kept (D-32).
**Changed**: -
**Roles**: builder-ml, builder-ui, qa

## D-35 — 2026-12-15 — design: A feature keeps its location group when a few of its cells are empty: filled rows inside a group's rows and at least 90 % of them make it a member
**Why**: qa E-180: 5 ERR cells of GLR_BSW_L0 in one csv of eight split it off the structure group (same rows = same group), the stored alignment no longer applied, it entered as the site mean and LOWO gave 0.177 for a true 0.8. Real csv have stray empty, -999 and ERR cells. Membership is where a feature is measured; its empty cells there are missing values, said once with the count; the group key is unchanged. Main's decision, the owner may overturn the 90 %.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-36 — 2026-12-15 — design: Auto selection's inner error is honest: the ranking is redone inside each inner fold, so the units that score a feature set never helped choose it
**Why**: builder-ui's Images walk (sample_data, 24 TEM dies, LODO, 31 image columns of noise, one value per site): auto kept 5 image features, inner RMSE 0.48 against a validated 0.819, worse than the main feature alone (0.742). select._select_auto ranks by correlation on all training rows and then scores prefixes of that one ranking, so with many candidates and few units the inner error is biased low and neither the k choice nor D-34's pruning can see it. Image features on few TEM dies is the owner's second goal. Main's decision.
**Changed**: -
**Roles**: builder-ml, builder-ui, qa

## D-37 — 2026-12-15 — design: Image channel names are one name whatever their case: TOPO1 of a project pattern is the built-in topo1
**Why**: builder-ui W3-ui-tabs-d: a pattern with {channel} keeps the file's word, so renamed files gave channels TOPO1 beside topo1 and columns IMG_TOPO1_* beside IMG_topo1_*; a model trained on one cannot predict on the other. The spelling kept is the built-in's, else the first one registered. Main's decision.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-38 — 2026-12-15 — design: D-38: auto's prune pass repeats until a pass drops nothing; E25 allows a fold of four training wafers one feature the truth calls zero
**Why**: qa's E25 went red after D-36. builder-ml found two things. (1) A defect: the single fixed-order pass left noise features that were tested while other noise was still in the set (a zero feature in 53 of 200 folds over 40 seeds of per_wafer with five wafers; 19 of 200 with the pass repeated; 26 of 200 before D-36). D-34 says a feature goes while the smaller set stays within the margin, so the pass repeats. No margin changed. (2) Chance: in the fold holding out LOT01-W01 without LOT03-W01, removing EDGE_RGH_L1 raises the inner error by 2.9 to 4.4 percent under every order, above the 2 percent floor that is the whole margin under 10 units. No rule is tuned to one fixture, so E25 says what is true: the final model is the true three, no fold misses one, and that fold may keep one more. Known cost left: with six wafers 15 of 240 folds keep a zero feature against 8 of 240 before D-36, because D-36's k rule goes to 8 or 10. Main's decision; the owner may overturn it.
**Changed**: -
**Roles**: builder-ml, qa, builder-ui

## D-39 — 2026-12-15 — design: D-39: a csv predicted in a collection gets what it gets alone; prediction goes one csv at a time
**Why**: Predict on 20 csv of 238,000 rows stacked every member: 5.2 GB and a frozen window for up to 1.3 s. builder-ui made it one member at a time (0.5 GB, no gap over 100 ms). Three outputs differ from the stack and main keeps the new ones: a member whose own grid lacks the anchored TEM row gets empty predictions and a note (what E23 and E24 already say), where the stack predicted it from features filled in on other members' grid cells; rows at grid cells a member does not have are no longer made; DIE predictions differ in the last digit and equal the member's own. A prediction made from values the csv does not hold is not one the owner should get without a word. Main's decision; the owner may overturn it.
**Changed**: -
**Roles**: builder-ui, builder-data, qa

## D-40 — 2026-12-15 — design: Interface 150 % is supported in full from 1920 by 1080; at 1280 by 775 it must stay usable, not complete
**Why**: Main's decision on E-271, the owner may overturn it. The owner's screen is 2048 by 1152 at 125 %. At 150 % on 1280 by 775 every control must be reachable (a folded card gives its room back, a toolbar wraps or scrolls, nothing is cut with no way to it), but a table need not show rows and a chart may say Too small. In full means what the walks check at 1280 by 775 and 100 %.
**Changed**: -
**Roles**: builder-ui, builder-plot, qa

## D-41 — 2026-12-15 — design: A collection says what a wafer is: lot + wafer id (default) or one csv dataset
**Why**: Owner 2026-12-15: LOWO may tell wafers apart by csv dataset name, and the same site of another dataset is another LOFO group. A collection gets wafer_by = ids or dataset. Under dataset every member is one wafer: in the stacked table WAFERID is the member's dataset name and LOTID is empty, the csv's own values stay in LOTID_CSV and WAFERID_CSV, and the rule that drops a later member's rows of a wafer already held does not apply. Group labels, per-wafer alignment, coverage and predictions then follow with no rule of their own. Main's reading; the owner may overturn it.
**Changed**: -
**Roles**: builder-data, builder-ml, builder-ui, qa

## D-42 — 2026-12-15 — design: A TEM file may name the csv dataset of each row in a DATASET column
**Why**: Owner 2026-12-15: a different name is a different wafer. TemMapping gains dataset; the long form gains DATASET (empty when the file has none). A TEM row with a dataset name is matched to the member of that name whatever its lot and wafer say; a member holding several wafers is then told apart by the row's own lot and wafer. A row with no dataset name is matched by lot and wafer as before. A name that no member has is said in tem_coverage's note, never matched by guess. Main's reading.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-43 — 2026-12-15 — design: The alignment search can keep to rows or to columns, and every automatic search obeys it
**Why**: Owner 2026-12-15: restrict the TEM alignment automation to rows or to columns. search_alignment's only takes (axis, None) for every series of that axis beside (axis, n) for one. The Alignment tab's Series option lists Auto, Rows only, Columns only and each series; the choice is stored with the TEM dataset and the care area as the main feature is, and Suggest, the per-wafer check and the search after a main feature is picked all pass it. Main's reading: the owner may have meant one fixed row, which the Series option already offers.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-44 — 2026-12-15 — design: Registry: a path column, a role drop-down on every column of a csv or a collection, and metadata columns filter the training rows
**Why**: Owner 2026-12-15: datasets of the same name and different paths cannot be told apart; the user wants to set what each column is directly, for one csv or a whole collection, so that filtering at training is easier. The files table gains Path (the full folder path). The details pane lists every column with its role in a drop-down of its own, several rows set at once; on a collection the list is the members' columns together and a change goes to every member that has the column. In the Model tab a metadata column can keep or leave out training rows by its values, applied before the table is built as the care area is, and recorded with the experiment. Main's reading of the last part.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-45 — 2026-12-15 — design: One csv is one wafer by default, in every collection; lot + wafer id stays a choice
**Why**: Owner 2026-12-15, asked whether the data is always one csv per wafer: always. This changes D-41's default: wafer_by is dataset for a new collection, for All SEM csv and for a stored one. WAFERID becomes the csv's dataset name, LOTID stays, the csv's own wafer cell is kept in WAFERID_CSV. A csv that does hold several lot and wafer ids is never folded into one wafer: each is a wafer named name:id. The wafers of data that was right before are the same rows under a new name, so metrics stay and labels, per-wafer alignment keys and prediction files change; tests of builder-data, builder-ui and qa that name a collection's wafer follow in their next runs.
**Changed**: -
**Roles**: builder-data, builder-ml, builder-ui, qa

## D-46 — 2026-12-15 — design: A TEM file that names no csv is assigned to one by the user
**Why**: Owner 2026-12-15: besides the DATASET column inside the file, a TEM that holds only the die and the T columns is assigned to a csv directly. TemMapping gains default_dataset, as default_lot and default_wafer are; the TEM dialog offers a Dataset column, one csv picked from the registered ones, or none. Workspace.assign_tem sets or clears the csv of a stored TEM dataset's rows, all or some, and the TEM datasets card shows the assignment with Assign to csv and Add file. One TEM file per csv, each assigned, makes one dataset.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-47 — 2026-12-15 — design: The plot area of every chart holds the data only; legends, statistics, labels and notes are outside it
**Why**: Owner 2026-12-15: some legends or other things cover the plot; move all of those outside, they must not affect the plot. Inside the plot rectangle: data marks, grid, axes, result lines (a fit, the identity line), the selection. Outside: the legend and colour bar in the right margin or under the plot, statistics in a caption or in the window's card, row, column and structure names at the frame. What does not fit outside is cut or left out, never moved back in. The hover tip at the pointer and a drag band are the only things over the plot. The window puts no note, toast or busy text over a chart either.
**Changed**: -
**Roles**: builder-plot, builder-ui, qa

## D-48 — 2026-12-16 — design: The rows condition is part of the data scope, beside the care area, and every tab obeys it
**Why**: Owner 2026-12-16: not sure about the filter (D-44's Rows line in the Model tab), think about it. Main's answer: the owner's rule for the care area is that alignment and training are filtered in advance and never mixed; a metadata condition (a recipe, a tool, a re-measurement) is the same kind of thing. In the Model tab alone it lets the alignment and the main feature be found on rows the training then leaves out, the Features plots show rows the model never sees, and Predict ignores it. So the condition moves to the top bar with SEM data, Wafer, Care area and TEM: one condition for Features, Alignment, Model and Predict, kept with the project. A stored alignment says the condition it was found under and the tab offers to search again when the scope's differs. The Model tab keeps a line that shows it and opens the same list. The experiment records it as now. Predict applies the scope's condition to its target and says when it differs from the model's. The panel also says in how many csv each value lies, since with one csv per wafer a value constant in a csv is a choice of csv. The owner may overturn this.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-49 — 2026-12-16 — design: A csv may be given a display name; charts and lists show it; the csv's own name stays its identity
**Why**: Owner 2026-12-16 asked for an extra name per csv shown when plotting. Display only: keys, caches, TEM matching, records and saved files keep the csv's own name, so no number moves. Duplicates refused. The owner may overturn it.
**Changed**: -
**Roles**: builder-data, builder-ui, qa

## D-50 — 2026-12-16 — design: An image folder belongs to a csv (by hand); one placement per csv and care area maps positions to pixels; image features per position
**Why**: Owner 2026-12-16 asked how to link images to a csv and draw the csv's positions on the image so image features can be used. Three steps, each useful alone. The placement is found by the user on one site and never stored by the program itself. The owner may overturn it.
**Changed**: -
**Roles**: builder-data, builder-ui, builder-ml, qa

## D-51 — 2026-12-16 — design: A placement of positions on images is proved by a number (ROI gray level against a csv feature, against chance, an offset map, per site) before features are taken
**Why**: Owner 2026-12-16: an ROI's gray level matched with the csv may show a correlation, and the alignment must be made sure of first. The same correlation is the proof of the placement. Features come only from an accepted placement. The owner may overturn it.
**Changed**: -
**Roles**: builder-data, builder-ml, builder-ui, qa

## D-52 — 2026-12-17 — design: Positions are placed on an image by profiles: a ROI, its y and x projections, one peak of each pinned to a csv row and column; the rest follows from the csv spacing
**Why**: The owner's proposal (2026-12-17). A projection averages the ROI, so rows and columns are clear peaks and a pick on a 1-D profile is exact where a drag on the image is by eye; the user decides the one thing the image cannot (which peak is which row). The main session adds, and the owner may overturn: the peak spacing in pixels over the csv pitch gives the scale, so um or mm and the pixel size need no guess; the csv rows are drawn as ticks on the profile and the tab says how far each is from its peak; the other sites are fitted by the same comb within half a pitch; turn and flip are decided by the fit when the spacing is uneven, else by the D-51 score or the user. Drag, turn, flip and two points stay.
**Changed**: -
**Roles**: builder-ml, builder-ui, qa

## D-53 — 2026-12-17 — design: Every csv position is refined on the image before anything is read there: placement, then the image's own grid of peaks, then the structure itself against the mean structure; the best point is named once by the user
**Why**: The owner, 2026-12-17: the csv gives only an approximate position and the best point must be found again there. The csv is matched to the image by the order of its rows and columns, not by distance, so its error cannot move a position to a neighbour; each level is bounded under half a pitch; a structure not found is said and left out. The moves are kept and offered as features.
**Changed**: -
**Roles**: builder-ml, builder-data, builder-ui, qa

## D-54 — 2026-12-17 — design: A latency budget missed on a quiet machine is noted, and fails only as an outlier beyond the median + 5 standard deviations of the measurement's own quiet readings; features come first
**Why**: The owner, 2026-12-17: if a delay has not reached the median +- 5 standard deviations there is no need to work on it for now; do the features first. The budgets of ui.md 9 stay the targets and are printed with every check (tests/_timing.py judge_reading, history per machine in .budget_history.json). The merge to main does not wait on a noted miss.
**Changed**: -
**Roles**: builder-ui, builder-data, builder-ml, builder-plot, qa

## D-55 — 2026-12-17 — design: A layout does not move when data comes in: every panel, card, control row and table keeps its place and size through empty, running, result and error; room is reserved from the start
**Why**: The owner, 2026-12-17: layouts that change as data comes in are not allowed, and crowded ones are to be found. A text that follows the data gets a fixed room or is cut with a tooltip; a notice has its slot or lies over the content; table columns are sized once. Proved by a test that records the geometry of the named widgets of every tab in each state and compares them, at 1280x775 and 2048x1152 at 120 dpi.
**Changed**: -
**Roles**: builder-ui, builder-plot, qa

## D-56 — 2026-12-17 — design: The placing scale is the csv fitted on the peaks, snapped to a known pixel size (1 or 0.5 nm/px, the tiff's or a typed one) when the fit cannot tell them apart; the words say which (main session; the owner may overturn)
**Why**: On an approximate csv the old fit of pixels on csv coordinates read 0.45 to 6.84 percent low (qa D4). The unbiased fit still has a standard error of 2 to 3 percent on 6 to 12 rows, so it alone cannot reach 0.5 percent; the owner said the images are 1 or 0.5 nm per pixel and that a typed pixel size may be added. A pixel size not offered (0.8 nm/px) keeps the fit.
**Changed**: semlab/ml/profiles.py one_scale, pin(pixel_sizes=), propose_orientation(pixel_sizes=); contracts 2.7
**Roles**: builder-ml, builder-ui, qa

## D-57 — 2026-12-17 — design: Lines between bars (the FSW structure) are refined on a strip profile between the two bars; two best points, peak top and geometric centre, are both found and shown side by side; the user picks the one in use
**Why**: The owner, 2026-12-17, on the image made from numbers: the image counts as similar, the algorithm can be tried; it can find the peak centre and the geometric centre, two kinds, so the user can compare. The owner's own order for this structure: x is the midline of the left and right bars with a few pixels to each side as the ROI width; along y the lines are peaks of that strip's profile on a ground that may trend; csv position, then template matching, then fine tuning. The main session adds, and the owner may overturn: the default point for this kind is the peak top; the grid kind of D-53 is unchanged. Brief: docs/briefs/W10-fsw-lines.md
**Changed**: -
**Roles**: qa, builder-ml, builder-data, builder-ui

## D-58 — 2026-12-18 — design: Image recipe: one care area; a fingerprint on every feature table, named or not; models check it at prediction; a failed die is skipped, not the wafer
**Why**: Owner 2026-12-18: image features must reach training and inference; same names made with other ROI, point or norm must not be predicted on silently. Brief docs/briefs/W11-image-recipe.md
**Changed**: -
**Roles**: builder-data, builder-ml, builder-ui, qa

## D-59 — 2026-12-18 — design: Images tab split in two (Images; Image features with a step bar); the Place step shows one step's controls; one shown name per channel
**Why**: Owner 2026-12-18 after a design critique: '照建議'. Brief docs/briefs/W11-ui-split.md
**Changed**: -
**Roles**: builder-ui

## D-60 — 2026-12-18 — design: Owner: images are 16-bit; one ROI set per care area per project is accepted; the owner's sketches may be pushed
**Why**: Owner's answers of 2026-12-18. 16-bit sets the SumEx size (about 11.6 MB a site, 2000x2000, 90 sites a wafer) and the fixtures to test on; the ROI limit of D-58 stays; docs/owner-sketches/cases is no longer ignored.
**Changed**: -
**Roles**: builder-data, builder-ml, qa

## D-61 — 2026-12-19 — design: Owner 2026-12-19: tests/ui at about 835 s accepted; mixed um/mm scaled by 1000 is as expected; the default best point of lines is the peak top and must be marked; a profile with the found positions can be saved, complete and good to look at; csv and image directions need not agree but are one fixed mapping
**Why**: Owner's answers of 2026-12-19. Real SEM images and csv are only ever run by the owner: the crew cannot test on them, so what is unproved on real data is said in acceptance F. The direction is already one fact per csv and care area (set_direction). The export is plan item W13-profile-export.
**Changed**: -
**Roles**: builder-ui, builder-plot, builder-ml, qa
