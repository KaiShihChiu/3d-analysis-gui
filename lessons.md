# Rules (index)

Each rule groups the lessons behind it. Fields: Trigger, Tier (0 logged, 1 named, 2 taught, 3 enforced by a check), Enforced-by (a repo-relative check for tier 3), Instances (must equal the Archive count), Archive (the `L-n` keys from `docs/lessons.md`).
Maintained by `distill-runner.py --index`; verified by `check-lessons.py`.

## R-1: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Trigger: [crew-builder-data] 600 vs 600 with every partial offset took 1.95 s against a 2
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-8, L-16, L-21

## R-2: Every scored search gets a test in which a degenerate or chance candidate could win, and reports its best score against the chance level for the number of candidates tried
- Trigger: [crew-builder-data] With TEM unrelated to SEM, the best of about 2,200 wrong ali
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-29, L-3

## R-3: Before building or accepting a threshold, statistical rule or designed fixture from the contract, compute its statistic in a short numpy study on the real-scale fixture over every shape, series kind and length the contract lists, and quote the numbers
- Trigger: [crew-builder-data] The contract's per-axis 2 % tolerance split a one-column gro
- Tier: 2
- Enforced-by: (none)
- Instances: 6
- Archive: L-2, L-7, L-17, L-18, L-41, L-300

## R-4: Test every new feature kind, score and layout at both ends of scale, the real preset (30,000 rows, D-8) and the small fixture or gallery page; a result measured or tuned at one end is not claimed for the other
- Trigger: [crew-builder-plot] Thinning labels for 600 guides also thinned the 8 column lab
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-24, L-26

## R-5: Every probe or test that can start a process pool or heavy BLAS work has a main guard, sets OPENBLAS_NUM_THREADS=1 (and OMP/MKL) for small-matrix work and runs under `timeout`; no np.linalg call per small matrix in a hot loop
- Trigger: [crew-builder-ui] A probe script without `if __name__ == "__main__":` re-ran the
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-12, L-25

## R-6: After changing the columns of a result, a public shape or where a guard sits, grep every tests/ folder for the old list or the old guard and update those tests in the same run
- Trigger: [crew-builder-data] Adding two by_die columns broke an exact column-list asserti
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-28, L-33

## R-7: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Trigger: [crew-qa] The bash guard refused a command whose output path was `$S/...` (the v
- Tier: 2
- Enforced-by: (none)
- Instances: 4
- Archive: L-19, L-27, L-40, L-278

## R-8: Keep Tk responsive under worker threads through the App switch interval sys.setswitchinterval(0.0005), never by yielding the GIL by hand, and measure new thread-job work with StallMonitor before it ships
- Trigger: [crew-builder-ui] `time.sleep(0)` "yields" in a worker loop made the Tk thread s
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-10, L-11

## R-9: Tests on a ranking or on the none selection expect near-duplicates of a true column; only pruned methods (auto, forward) exclude them
- Trigger: [crew-builder-ml] A test expected the two true columns at the top of the |r| ran
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-1

## R-10: Rasters shown on a Tk canvas are opaque RGB with the background painted in, never sparse RGBA
- Trigger: [crew-builder-plot] A sparse RGBA PhotoImage took 1.2 s to create in Tk while th
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-4

## R-11: Time and capture drawing in a mapped, cloaked background window inside the screen (semlab.ui.background), never withdrawn and never off screen
- Trigger: [crew-builder-plot] Draw times measured on a withdrawn root skip the paint; 3,90
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-5

## R-12: After any drawing change, export the gallery and look at every PNG before hand-back
- Trigger: [crew-builder-plot] The PNGs showed one-tick axes, a hidden band and overlapping
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-6

## R-13: Never name a widget-subclass attribute after a tkinter internal (_options, state, _w, _name, tk, children, master)
- Trigger: [crew-builder-ui] I named a ttk subclass attribute `_options` and another `state
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-9, L-113, L-329

## R-14: Cancel pending afters at the Tcl level, and run every step of a close in its own try
- Trigger: [crew-builder-ui] `after_cancel` raised `TypeError` on Tk's own progressbar time
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-13

## R-15: Declare restype/argtypes for every ctypes handle call, and test a side effect by reading it back
- Trigger: [crew-builder-ui] ctypes truncated the `GetCurrentProcess()` handle, and `SetPri
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-14

## R-16: Tests never touch the user's clipboard; they replace the widget's clipboard hook
- Trigger: [crew-builder-ui] A test read the system clipboard and got another program's tex
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-15

## R-17: Line-buffer stdout in test support modules, so a check's tail shows the unittest summary
- Trigger: [crew-qa] The test prints were block-buffered and landed after unittest's summar
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-20

## R-18: Measure text through the cached text_width of the painter that draws it, never font.measure directly in a draw path
- Trigger: [crew-builder-plot] 95 Tk font measures took 14 ms of a 26 ms die map build at 6
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-22, L-153

## R-19: Never change a colour that encodes a value; shading or blending only for categorical colours
- Trigger: [crew-builder-plot] Density shading made value-coded wafer points olive instead
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-23

## R-20: Assert a statistical guard at the rate it is built for (about alpha of the units pass by chance), never as none passing
- Trigger: [crew-builder-data] After the grid moved to 30 x 20, a shuffled-TEM test asserti
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-32

## R-21: Run every new fixture or csv layout through sniff_csv and assert its class before relying on it
- Trigger: [crew-builder-data] With no name map the renamed SEM csv was sniffed as a TEM ta
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-42

## R-22: A new field on a pickled or cached result bumps its cache version (LOADER_VERSION) in the same change
- Trigger: [crew-builder-data] Adding SemTable.source_names would have made old cached pick
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-43

## R-23: Stop only the process tree of a PID you started, never processes matched by a command-line pattern
- Trigger: [crew-builder-ui] I stopped stress processes with a filter that also matched `sp
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-44

## R-24: Every test window goes through semlab.ui.background (background_root, App(test_mode=True), background_subprocess_kwargs): never shown, never focused, no focus_force, lift, -topmost, grab_set or screen grab
- Trigger: [crew-builder-ui] My tests mapped windows at +40+40 and the App on screen, which
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-45, L-65

## R-25: Never clear an evidence folder; write new screenshots beside the old ones and say in the handoff what each one shows
- Trigger: [crew-builder-ui] I deleted the screenshots I had looked at by clearing the fold
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-46

## R-26: Count the Tcl calls of any per-event redraw and make it incremental, because under a running thread job each call can wait a GIL switch interval
- Trigger: [crew-builder-ui] A VirtualTable rebuild of every canvas item on resize stalled
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-47

## R-27: Write every topic when as one sentence starting Use when, also for always topics, and keep a skill description under 240 characters with the when first
- Trigger: [crew-steward] `--plan` refused "when" sentences that began "Use in every run:"
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-48, L-49

## R-28: Keep a lesson's What under 400 characters and put the numbers in its Why
- Trigger: [crew-steward] `distill-runner.py --add` cut a 423-character What at its maxWhat
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-30

## R-29: Write a cross-role rule text once in a script variable and set every lesson of that rule from it
- Trigger: [crew-steward] The --set-rule grouping is by exact rule text, so one cross-role
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-31, L-118

## R-30: Cut in the middle only heat map column names and legend names, with core.truncate_middle, a cut legend name whole on hover; never a title
- Trigger: [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for bot
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-34, L-336

## R-31: Above the size where each row can no longer be read, draw an overview and let hover name the row
- Trigger: [crew-builder-plot] A 600-row heat map at readable row height showed 12 of 600 r
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-35

## R-32: When a painter feature is first used for real, compare the PNG geometry with the canvas geometry, not only with itself
- Trigger: [crew-builder-plot] Rotated text in the PNG was placed by its rotated bounding b
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-36

## R-33: Resolve font families against tkfont.families() and assert the drawn family in a test
- Trigger: [crew-builder-plot] Chart text was a serif fallback because `nametofont(..., roo
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-52

## R-34: Time every drawing change at the largest size factor as well as at the reference size
- Trigger: [crew-builder-plot] Line widths grown by the factor made 50 x 600-point lines pa
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-53

## R-35: Cap any mark that grows with the size factor at half the neighbour gap
- Trigger: [crew-builder-plot] Rings grown by the factor chained into a band at user 2.0, s
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-54

## R-36: Give a practice the main wants stressed its own rule with no lessons in the plan, rather than folding it into a lesson rule
- Trigger: [crew-steward] A rule the main wanted stressed (walk the real app on sample_data
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-55

## R-37: Test every skill script on one clean and one planted bad input before citing it in Before hand-back
- Trigger: [crew-steward] A planted bad sample in the scratch folder showed each new skill
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-56, L-59

## R-38: When a fixture adds an effect that only some features carry, recheck every recovery bar with the features that carry it
- Trigger: [crew-qa] The real grid_row RidgeCV R2 on FSW and BSW alone was 0.879, because t
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-39

## R-39: Time any draw of a few tens of ms as the median of 3 samples, with gc.collect() before each, and print every sample
- Trigger: [crew-qa] The G7 DieMap draw read 30–121 ms on a quiet baseline depending on wha
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-50

## R-40: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
- Trigger: [crew-qa] Running a probe of a window under the checks' own watcher showed what
- Tier: 2
- Enforced-by: (none)
- Instances: 1
- Archive: L-224

## R-41: Never pay a decomposition or a BLAS call per candidate, fold or feature in a loop: carry rank-one updates or gather the small pieces into one batched matrix product
- Trigger: [crew-builder-ml] DIE-level forward made 23,000 tiny eigh calls (5.5 s for 50 di
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-37, L-58

## R-42: Check the group and die counts before anything a tiny sample makes degenerate, so the message names the real cause
- Trigger: [crew-builder-ml] One die at DIE level answered "every feature constant" instead
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-38

## R-43: Before building against a budget, time one fold of the exact computation at full scale and report the gap before writing the rest
- Trigger: [crew-builder-ml] The exact RidgeCV alpha per subset was budgeted as if it came
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-57

## R-44: After --claim L-n --rule R-m, run --set-rule L-n with that rule exact text, so the archive, the index and the lessons sheet agree
- Trigger: [crew-steward] `--claim` left the archive's Rule line at "unclaimed" while the i
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-60

## R-45: Probe frame-changing Tk calls (transient, resizable, overrideredirect, attributes) only on a 4x4 off-screen window under the watcher, and never call the real wm transient on a background window
- Trigger: [crew-builder-ui] Probes on full-size windows flashed a TkChild at screen 0,0 wh
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-62, L-63

## R-46: Walk the real application on sample_data at 1280x775 and 2048x1100 under .venv, write the expected numbers to shots.txt first, and read every capture against them before hand-back
- Trigger: [crew-builder-ui] The 1280x775 walk showed cut titles, a cut hint and a cut note
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-64, L-89, L-103

## R-47: Probe the premise of a window or foreground remedy (read the state back per thread) before building it
- Trigger: [crew-builder-ui] `wm attributes -disabled 1` looked like a fix for Tk's first-w
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-71

## R-48: Draw only the page shown and only when its content changed; a hidden tab catches up one event after it is shown
- Trigger: [crew-builder-ui] Redrawing every chart on each saved step and rebuilding hidden
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-72, L-147

## R-49: After any layout change walk 1280x775 and give each chart its own page before squeezing several on one
- Trigger: [crew-builder-ui] The first 1280 walk showed whole cards pushed off the bottom a
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-73

## R-50: Set a label's font with font= on the widget, because option_add("*Font") overrides a style's font; check every style change in a capture
- Trigger: [crew-builder-ui] `option_add("*Font")` silently overrode the bold section-title
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-74

## R-51: When a check or the watcher goes red mid-run, find out whose it is (other roles' package mtimes and Requests, the flagged process's start time and parent) before reading your own code
- Trigger: [crew-builder-ui] A watcher violation named a window that was not ours => rule:
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-75, L-328

## R-52: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Trigger: [crew-builder-ui] A PowerShell `.Replace` loop over a one-element array flattene
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-87, L-150, L-339

## R-53: A thread job the user did not just ask for is debounced until no search or drawing job is busy
- Trigger: [crew-builder-ui] The status thread job running pandas beside chart redraws push
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-88

## R-54: When the lessons sheet of a dispatched digest is missing, run crew skills ROLE --digest --yes yourself and say so in the handoff, instead of handing back to ask
- Trigger: [crew-steward] The lessons sheet named in the dispatch did not exist because the
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-61

## R-55: Choose up to three always topics by what a missed rule costs the owner, each do-first about three short lines, let the code map give way first, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Trigger: [crew-steward] Three always topics of 7 do-first lines each got 5 of 23 lines in
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-94, L-138, L-268

## R-56: Set rule texts and run --index for the role lessons before --plan --apply, or apply again after them
- Trigger: [crew-steward] I set rule texts with `--set-rule` after the apply, and the skill
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-95

## R-57: Take every pandas result from .venv as well as py -3.12, and pass observed=True on every groupby whose keys may be categorical
- Trigger: [crew-builder-data] pandas 3 under `py -3.12` hid a categorical groupby fault th
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-80, L-93

## R-58: To say whether shipped numbers were wrong, run the new test against a copy of the old code under the target interpreter
- Trigger: [crew-builder-data] The fix named three dataset.py callers of die_aggregate; the
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-92

## R-59: Route every text-to-number read in semlab/data through schema.to_float, and grep for the other readers when one parser misreads text
- Trigger: [crew-builder-data] main's probe showed the U+2212 fault was not only in parse_d
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-69

## R-60: Write non-ASCII characters in source as code points and grep semlab/data for non-ASCII bytes before the check
- Trigger: [crew-builder-data] the Edit tool wrote `−` escapes as the literal characters, i
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-70

## R-61: Count bool cells as text before calling a column numeric
- Trigger: [crew-builder-data] pandas reads TRUE/FALSE next to empty cells as Python boolea
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-100

## R-62: When a per-cell parse widens to text columns, parse distinct values once and map back by code, and bench before and after
- Trigger: [crew-builder-data] Reading every non-key column over the whole file put to_nume
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-106

## R-63: Attribute a rule to the decision that set it, and raise a Request to main in the same run when it removes real data
- Trigger: [crew-builder-data] My handoff called main's E-131 rule ("any text makes a colum
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-105

## R-64: Compute a default that reads stored state from all sources or refuse, never from whichever caches or summaries exist
- Trigger: [crew-builder-data] The project care area for `carearea=None` came from whicheve
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-78

## R-65: When a function gains a multi-source input, test it with a source that lacks part of the input against the per-source results put together
- Trigger: [crew-builder-data] The union-features stacked frame silently split a group (new
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-79, L-249

## R-66: A same-as-the-csv-alone comparison gives both sides the same alignments and sorts a difference into numbering or groups before calling it a fault
- Trigger: [crew-builder-data] My first sample_data comparison failed on 9 % of rows that h
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-114

## R-67: A test comparing outputs across selections makes its prediction from measured values and the die, never from grid numbers
- Trigger: [crew-builder-data] The old `fake_prediction` is built from ROW/COL, so it diffe
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-115

## R-68: Give a new position fixture a small seeded jitter and enough dies or die-relative positions, and assert its grid shape first
- Trigger: [crew-builder-data] A fixture with exact positions and two blocks (a second site
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-81

## R-69: When a load changes anything in the cache key, store the result under the new key too and bench several warm reads
- Trigger: [crew-builder-data] The first warm read after a load that corrected the roles pa
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-99

## R-70: A message that adds coordinates keeps the grid numbers the user saw beside them
- Trigger: [crew-builder-data] qa's D8 test counted warnings holding "7"; my first refusal
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-107

## R-71: Compute per-candidate search work once per series and bench it against the old path
- Trigger: [crew-builder-data] The first anchored search built an anchor (np.median, datacl
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-108

## R-72: Group by to_json() when a dataclass field is kept out of equality, never by the object
- Trigger: [crew-builder-data] A frozen spec used as a dict key would have merged two wafer
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-109

## R-73: Keep every Tk root in semlab.ui.tkthread from creation and release it on its own thread; no Tk object in a job's arguments or result
- Trigger: [crew-builder-ui] `Tcl_AsyncDelete` aborted a later test because a destroyed roo
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-101

## R-74: Read every chart of every capture of the tab at both sizes, not only the one changed; "Too small" at 1280x775 fails the walk
- Trigger: [crew-builder-ui] Each fix of the 1280 Alignment layout moved "Too small" to ano
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-102, L-110, L-128

## R-75: Fit a weight-0 column, a toolbar and a table's leading columns inside 1280 at 125 %: free text last, a second toolbar row
- Trigger: [crew-builder-ui] Two suggestion buttons per line widened column 0 beyond the 12
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-104, L-123

## R-76: Set fold thresholds from the tab heights the walk measures at 125 %, not from window sizes in 100 % px
- Trigger: [crew-builder-ui] The run list folded at 2048x1100 too, because `theme.px(800)`
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-111

## R-77: In a walk, act on every "to check" status row as the owner would before reading the model's numbers
- Trigger: [crew-builder-ui] The per_wafer walk gave RMSE 1.71 against truth until the shif
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-112

## R-78: Set the state a table's handler compares before calling its select from inside that handler
- Trigger: [crew-builder-ui] In the Models list, `list_table.select` fired on_select, which
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-122

## R-79: Before the first full check, grep tests/ui for what your change alters: tab counts when you add a tab, a chart's caption or annotation when you change what it draws
- Trigger: [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-124, L-305

## R-80: The selection score leaves out the unit the outer scheme holds out (the wafer under LOWO), falling back to dies only when the training rows hold fewer than 3 wafers
- Trigger: [crew-builder-ml] Under LOWO the selection score left out dies, so 6 wafer-const
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-76

## R-81: Compare floating results with a tolerance, never exactly: a variance from sums against 1e-12 of the raw sum of squares, an argmin shared by two routes as the first within 1e-10 of the lowest, an is-not-below of one model by two routes with a relative margin
- Trigger: [crew-builder-ml] The bootstrap tested `sst > 0` on syy - sy^2/N, and a one-die
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-77, L-83

## R-82: A test that rebuilds a library default by hand pins that setting in its config, so a change of default fails only the tests about the default
- Trigger: [crew-builder-ml] The by-hand alpha of a test (RidgeCV's row rule) silently stop
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-82

## R-83: A one-alpha RidgeCV gets its grid as a list, because sklearn writes into the grid
- Trigger: [crew-builder-ml] `RidgeCV(alphas=(a,))` raised inside sklearn because it writes
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-84

## R-84: A number the UI draws is put on the result object first; a value only the store holds is reported as stored only
- Trigger: [crew-builder-ml] My handoff said "the store copies main_feature_rmse into the m
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-85

## R-85: An alpha at an end of its grid gets a note with the inner error trend there; a warning about a wider grid says may and quotes the numbers that tested it
- Trigger: [crew-builder-ml] An end of the alpha grid read as an ordinary choice. A wider g
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-86

## R-86: When a dtype hazard is reported at a groupby, test the whole path from the caller column to the label with the same frame plain and categorical, and compare results field by field
- Trigger: [crew-builder-ml] The scan's five groupbys were all on keys already turned into
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-120

## R-87: Judge a selection result by where each true feature ranks and the inner error per k, and rerun with the smallest group left out
- Trigger: [crew-builder-ml] On per_wafer, auto selection reported "3 features", but that c
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-121

## R-88: A rule that compares two models on the same held-out units uses the standard error of their paired per-unit difference, and reads no standard error from fewer than 10 units
- Trigger: [crew-builder-ml] I first used the textbook one-standard-error rule (SE of the b
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-126

## R-89: A backward step scores all drop-one candidates from one inverse (downdate), and each test module of the suite is timed against the check limit before hand-back
- Trigger: [crew-builder-ml] Pruning scored the k subsets per step with a fresh solve each,
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-127

## R-90: Make the walk check itself: assert each step's preconditions before its shot, and give each fault it finds a test or a test_state key where one can say it
- Trigger: [crew-builder-ui] The walk found five layout faults that every test passed: the
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-142, L-149

## R-91: Run timers through TabBase.debounce: release a timer cancelled by hand with app.release(key), and give work that must follow a continuous gesture a throttle as well
- Trigger: [crew-builder-ui] A debounce cancelled by hand stayed held, so `wait_idle` never
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-129, L-140

## R-92: A tab that reads the store or the project at build runs that read through app.when_ready
- Trigger: [crew-builder-ui] The Experiments tab, built before the store was open, listed n
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-130

## R-93: Blank a hidden canvas image item (image="") before its PhotoImage can be freed, and paint a slot before it is shown
- Trigger: [crew-builder-ui] The Tk canvas re-reads -image on any itemconfigure, so hiding
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-139

## R-94: Give every Tk callback of tag_bind and widget bindings a default event argument (e=None), and check a test run for Tk callback errors: App.errors on an App, stderr on a bare root
- Trigger: [crew-builder-ui] A tag_bind lambda with a required event argument raised TypeEr
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-148

## R-95: Send every ml config field explicitly, a back-compat default included, and have a test read it back from the stored config
- Trigger: [crew-builder-ui] The UI's runs sent no "prune", and `ValidationConfig.from_dict
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-131

## R-96: When the UI joins sparse columns for ml, the readiness line states the missing share and what ml will do with it
- Trigger: [crew-builder-ui] The image columns were dropped by ml's max_missing (20 %) when
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-141

## R-97: On a short tab keep a line under a chart to one line and give a hidden chart's row weight 0
- Trigger: [crew-builder-ui] A two-line prune note under the bars left 2 of 3 bars at 1280;
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-132

## R-98: Check a cut text against the contracts 3.3 sentence for its kind: a title, an axis title or a colour bar title is cut only by core.truncate_words (whole, else after a whole word with "...", else left out)
- Trigger: [crew-builder-plot] The last run read its own contact sheets and wrote down "Pre
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-155

## R-99: Test a text rule on every widget class and at 240 px wide: each text beside a mark lies whole inside the area that shows it, or is not drawn
- Trigger: [crew-builder-plot] Bar value labels were placed in the plot and the margin mask
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-116, L-156

## R-100: Place a text from the rectangle it labels and the labels actually drawn there, and test it at a tall and a wide canvas as well as the reference
- Trigger: [crew-builder-plot] The x axis title was anchored to the canvas bottom (`h - 6k`
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-90, L-117

## R-101: Test a mark drawn by index with series whose x does not start at 0
- Trigger: [crew-builder-plot] The band took positions 0..n-1 while its series had x = 1..4
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-91

## R-102: Give each sized chart in a test its own fresh Toplevel and assert its _size() before measuring
- Trigger: [crew-builder-plot] A new cap test packed a 1440x960 chart into the class's with
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-67

## R-103: Measure the path a change targets before changing it: report its before number, and profile a slow one by phase and by item class hidden
- Trigger: [crew-builder-plot] The die-map hover cost 12 ms because Tk repainted the union
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-68, L-152

## R-104: Count the tries of a search, time it in a fresh process, and say next to every cold timing what cold means
- Trigger: [crew-builder-plot] A bisection over factors cost 7 layouts and 8-22 ms cold, be
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-154, L-157

## R-105: A draw in on_show waits until the page charts have a size, and a debounced redraw checks visible before it runs
- Trigger: [crew-builder-ui] A Model result page was drawn in on_show's first slice while i
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-160

## R-106: Keep a stall or load fix only when a probe shows the gap shrink, timed from App(...) with the context printed at open; the numbers go in the handoff either way
- Trigger: [crew-builder-ui] I added a canvas veil without a measure that showed its gain;
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-161, L-167

## R-107: Count a timing miss with a quiet baseline as a miss: probe it, and start the five in a row again from zero
- Trigger: [crew-builder-ui] One quiet run of the three-jobs test had a 226 ms tick that th
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-162

## R-108: Every shell command that writes names the scratch path in full, with no cd and no variable
- Trigger: [crew-builder-ui] The guard refused shell writes to "$S/..." because it reads th
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-163, L-168

## R-109: When a job function returns notes, grep for the reader that shows them before adding more
- Trigger: [crew-builder-ui] The table's `notes` from `build_tables` had never been shown (
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-169

## R-110: Prove a per-member change equal to the code before it on isolated before and after trees: every single-csv target equal, and the 20 set note list against the stack
- Trigger: [crew-builder-ui] builder-data edited semlab/data/store.py while I compared, and
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-176, L-177, L-178

## R-111: A temp prefix the product cleans up is unique to the product; grep the tests for it first
- Trigger: [crew-builder-ui] The page's keep folders shared the prefix "semlab-predict-" wi
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-179

## R-112: A test asserts a background window by its state (is_background, mode_of), reported by the child itself, never by its coordinates
- Trigger: [crew-qa] A3 asserted the -32000 position of D-18's first build and went red whe
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-66

## R-113: Judge a window-free timing baseline by machine CPU % and by sleep lateness above two timer ticks (32 ms), never by one tick
- Trigger: [crew-qa] The first window-free baseline flagged every quiet sample as loaded: 1
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-96

## R-114: Give a fixture the awkward column a sampled or first-rows guess would misread (text empty in its first rows), so the product is tested beyond its sample
- Trigger: [crew-qa] A sparse text column in the fixture (NOTE, empty in its first 50 rows)
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-97

## R-115: An acceptance line the product cannot meet yet gets a test of its own marked expectedFailure with a docstring naming the role, and is reported as not met
- Trigger: [crew-qa] An acceptance line the product cannot meet would have left the role ch
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-98

## R-116: An acceptance test for a data fault asserts how the feature enters the table and that its true coefficient is recovered, not only that a model runs
- Trigger: [crew-qa] The dispatch wanted a feature with ERR to "still train and predict". I
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-133

## R-117: Run the whole e2e suite only through checks/qa.py, started from the Bash tool, and name every skip from the SKIPPED lines it prints
- Trigger: [crew-qa] `qa.py` prints only the tail of unittest's output, so a skip there can
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-134, L-265

## R-118: Quote the headroom of a budget from a run of the suite itself with no other role at work, and measure it again before filing or repeating a request
- Trigger: [crew-qa] The STR table took 0.83 s in a fresh process and 0.96 s inside the sui
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-135

## R-119: A new helper or child under tests/e2e imports only what the A1 scan allows on Windows and passes a small smoke run before any slow case
- Trigger: [crew-qa] My first SLOW run of E26 failed only after the 60 s generation, becaus
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-170, L-172

## R-120: To show a test can fail, run each named faulty behaviour through it with the switch of the role that owns it and report the ones it does not catch
- Trigger: [crew-qa] The E25 fixture gives the same folds with the single prune pass as wit
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-171

## R-121: Compare a change to groups, a load or a speed path with the old code on every fixture (synth, project_csvs, sample_data, every tools.synth preset, one csv and All), value for value, and name each difference before it counts as done
- Trigger: [crew-builder-data] The literal 90 % rule merged the structure group into a code
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-136, L-137

## R-122: A change that hands a builder fewer rows takes what it reads from the points (groups, gap tolerances, die pitch) from the whole data or guards it, and runs the guard on every fixture, per_wafer_edge included, so it neither lets a difference through nor turns the gain off
- Trigger: [crew-builder-data] The row filter passed on the 20 x 238k set and on per_wafer,
- Tier: 2
- Enforced-by: (none)
- Instances: 4
- Archive: L-158, L-159, L-193, L-277

## R-123: A same-tables test uses specs as the product stores them (anchored on the whole grid) and has a case whose kept dies lie on one die row away from index 0
- Trigger: [crew-builder-data] Last run's `dies=` tests used unanchored specs (`AlignmentSp
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-181

## R-124: Choose a test die selection for what the test is about and assert it (distinct YINDEX and XINDEX, dies per member)
- Trigger: [crew-builder-data] `few_tem` took each wafer's first dies, which happened to sh
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-182

## R-125: A function that needs only distinct keys reduces each member to them before the stack
- Trigger: [crew-builder-data] `tem_coverage` held 1.15 GB on the 20 set while every other
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-183

## R-126: A cached structure layout change bumps its own version in the same edit, and the first warm load over old files is part of the proof
- Trigger: [crew-builder-data] I changed the facts tuple from 4 to 5 fields while files of
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-173

## R-127: When a rule changes values rather than columns, grep all of tests/ for the old literal values as well as the names
- Trigger: [crew-builder-data] The new rule changed two old asserts (detector `''` and `TOP
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-146

## R-128: After a speed restructure, profile again before claiming the gain, and remove the whole-row reads, not only the copies
- Trigger: [crew-builder-data] Moving the reindex after the row selection gained 0.07 s, no
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-174

## R-129: Remeasure a reported slow budget alone on a quiet machine, with its split by step, before changing code for it
- Trigger: [crew-builder-data] E-244 reported the E18 table at 0.96 s, half of it location_
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-175

## R-130: Change a description only through the topic when in plan.json, and after --plan --apply Read again whole every SKILL.md you will write
- Trigger: [crew-steward] I edited a skill's description in SKILL.md and the next `--plan -
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-119, L-125, L-185

## R-131: Check every code name a skill states against the code, names said to exist and names said to be absent, before the skill states it
- Trigger: [crew-steward] My names check of the inbox and the lessons found `report_callbac
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-151, L-180

## R-132: Before folding a product behaviour from an inbox note into a skill, read the function's current code and the decisions that name it
- Trigger: [crew-steward] Three product facts in qa's morning inbox notes (E-130, E-179) we
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-184, L-245, L-269

## R-133: Fold a note naming a scratch file into a skill only as write it again, never as a path to open
- Trigger: [crew-steward] The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were na
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-164

## R-134: A version-field check records the new reference itself when the version moved, and fails only on a field change under an unchanged version
- Trigger: [crew-steward] The script's reference still said LOADER_VERSION "4" with the cod
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-196

## R-135: Before an item that is not a role digest edits that role skill files, ask main for crew skills --mend ROLE, and build and test in scratch meanwhile
- Trigger: [crew-steward] My Write to another role's skills/scripts was refused because no
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-197

## R-136: When a number moves into a frame (a decision, df.attrs), trace every value derived from it downstream, and keep a test on the real builder path that fails without it
- Trigger: [crew-builder-data] Main's decision said "take XLOCAL/YLOCAL from the facts". A
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-190, L-191

## R-137: Before a speed change, split the slow path by timing each call itself (labelled by its caller), list what each step computes, and say what the change removes in time and in peak
- Trigger: [crew-builder-data] Part 4 was planned from last run's "about 5 s second read".
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-192, L-194, L-195

## R-138: Before building a selection change, time the few-rows x many-features case (the 50-die DIE run by 40 features) as well as one 30,000-row fold
- Trigger: [crew-builder-ml] I timed one 30k fold before building but found the DIE-level c
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-143

## R-139: A step that chooses features or k with the inner error it reports accepts or refuses one change at a time in a fixed order against the current choice, never the best of many candidates or the grid's minimum
- Trigger: [crew-builder-ml] A greedy best-of-candidates prune on the honest nested score s
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-144, L-145

## R-140: After a selection change, run the tests/e2e files that cover it and make the tests/ml test assert what the acceptance line asserts, not a weaker form
- Trigger: [crew-builder-ml] My D-36 handoff showed per_wafer fold sizes [4,3,3,3,3] withou
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-165

## R-141: Before calling a fixture's result chance, redraw its noise over 20 to 40 seeds and compare the old and new code on the rate
- Trigger: [crew-builder-ml] The failing fold was chance, but 40 redraws of the fixture's n
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-166

## R-142: Compute a dialog's size before its Toplevel exists; never run update or update_idletasks between tk.Toplevel() and app.place_window
- Trigger: [crew-builder-ui] The dialogs computed their size with `update_idletasks` after
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-186

## R-143: Make the words about files a thread writes from a ledger the thread checks under a lock before it puts each file in place
- Trigger: [crew-builder-ui] The cancel words were made in on_cancel, which the job manager
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-187

## R-144: Keep one 1 px slave in a grid container whose children can all fold, so it gives its height back
- Trigger: [crew-builder-ui] Hiding every slave of a grid master (the run list and its filt
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-188

## R-145: Before scoring saved files against a fixture's formula, check the formula against the fixture's own TEM rows
- Trigger: [crew-builder-ui] The walk's truth check used a formula I had not checked agains
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-189

## R-146: Put a note that names every csv in the page notes once, never in each file's note
- Trigger: [crew-builder-ui] Plan warnings copied into each prediction's notes filled every
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-198

## R-147: Check a minimum height that grows with a scale on the 1280x775 walk before it stays
- Trigger: [crew-builder-ui] Raising the Model body minimum by the full plot factor pushed
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-199

## R-148: Launch every probe, walk and before tree with the current background.py (background mode, foreground lock), and count launches and foreground takes in the handoff
- Trigger: [crew-builder-ui] A before tree without the new background.py took the foregroun
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-217

## R-149: Never edit a shell script while it runs; write a new one
- Trigger: [crew-builder-ui] Editing walks.sh while it ran broke its tail => rule: never ed
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-218

## R-150: Keep a row in view with VirtualTable.see, never with select, which runs the click again
- Trigger: [crew-builder-ui] Two after-idle `select()` calls that kept a row in view re-ran
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-219

## R-151: Give a test that changes project-wide state its own ProjectApp subclass
- Trigger: [crew-builder-ui] A test that put an alignment in use for the project leaked int
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-220

## R-152: Run a new scan on every role's real files and on a plant in scratch on another drive, not only on the planted case of your own role
- Trigger: [crew-steward] skill_names.py's first STALE check took every name on an absence
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-200, L-206

## R-153: Before cutting always topics, rules or the handoff for a cut brief, measure each piece with the brief's own build, with and without the digest piece
- Trigger: [crew-steward] `crew skills steward` says my two always lists (6 short lines) re
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-201, L-202

## R-154: Edit a plan.json with the Edit tool, and keep scripts for the CLI and the archive
- Trigger: [crew-steward] I wrote builder-data's plan.json with an inline python heredoc; i
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-203

## R-155: Compare every number a skill takes from checks/ or a contract with the current file before the skill states it
- Trigger: [crew-steward] numeric-cost-at-scale's `when`, do-first and grader said the chec
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-204, L-270

## R-156: After an apply that adds lessons to a kept topic, rewrite its rule headings to the plan's rule texts and cite each new lesson under one
- Trigger: [crew-steward] The apply kept scores-that-can-leak and numeric-cost-at-scale (le
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-205

## R-157: Run test runs that log to scratch from a script file in scratch, with the paths spelled out inside it
- Trigger: [crew-steward] A shell redirect to "$S/logs/x.log" was refused by the guard, whi
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-214

## R-158: Describe a removed name without naming it, and take example names from code that exists
- Trigger: [crew-steward] skill_names.py flagged a name I wrote only to say it was gone (`P
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-223

## R-159: When a call keeps a small distinct subset of a cached table, store that subset beside the table cache with its own version and read only it
- Trigger: [crew-builder-data] `tem_coverage` read 20 tables of 237,780 rows to keep 360 ro
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-211

## R-160: Before adding a file beside a cache, grep tests/ for listings and counts of that folder and update them in the same change
- Trigger: [crew-builder-data] A new file kind in `tables/facts` would have broken `test_fe
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-212

## R-161: Make a budget check a test's last statement, with the baselines taken around the timed call
- Trigger: [crew-builder-data] Moving budgets to `check_budget` could skip a test halfway,
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-213

## R-162: To shorten a pandas C call's GIL hold, cut the columns or rows it turns into Python objects first, and chunk only if a hold over budget remains
- Trigger: [crew-builder-data] The text read held the GIL 88 ms with all 22 columns and 21
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-228

## R-163: Before speeding up a step, list what the next call on the same frame recomputes and hand it on through an optional argument checked by identity, proved byte-equal
- Trigger: [crew-builder-data] inference_output and build_predict_table each ran add_local_
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-229

## R-164: A test whose expected value depends on pandas' text of a missing value compares with the old formula on the same pandas, never a literal
- Trigger: [crew-builder-data] My test hardcoded pandas 2's "nan" text for a missing lot an
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-230

## R-165: When a default changes keys, route test inputs through the product's matcher and pin the old mode only in tests of the old rules
- Trigger: [crew-builder-data] The new default renamed collection wafers, so every test fee
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-239

## R-166: Before a change that renames keys, grep every consumer that joins on them outside semlab/data and list them under Requests before building
- Trigger: [crew-builder-data] The UI's TEM joins live in UI code, so no data-side rule cou
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-240

## R-167: Share read-only generated fixtures once a process and time the suite before adding a heavy test
- Trigger: [crew-builder-data] The data suite reached 233 s of the check's 240 s because 6
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-241

## R-168: A read-side rename maps only keys that name a wafer the data holds and keeps every other key as stored
- Trigger: [crew-builder-data] My first `alignments()` renamed every stored override, so a
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-242

## R-169: Tally a deliberate case apart in a comparison, with and without it, so the remaining equality is counted
- Trigger: [crew-builder-data] The before/after dump flagged the alignments as differing on
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-243

## R-170: Before a second plan item in one run, list its open design questions, and hand back after the first if any is open
- Trigger: [crew-builder-data] Part 2 (meta filter) had two open design questions (facts wi
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-244

## R-171: Keep test_state to fields read in O(1); anything that walks the rows is a method of its own
- Trigger: [crew-builder-ui] Adding a cheap-looking field (path cells) to test_state raised
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-231

## R-172: When tests you did not touch fail, run them on the run-start UI with the live data and with the run-start data before suspecting your code
- Trigger: [crew-builder-ui] The full check failed on 12 tests that the old UI fails too wh
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-232

## R-173: A/B the three-jobs stall test against a before tree whenever a listing path or test_state changes
- Trigger: [crew-builder-ui] A stall rise showed only in an A/B against a before tree, not
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-233

## R-174: When a join of TEM and SEM finds nothing, compare the wafer spelling of both sides before touching the join
- Trigger: [crew-builder-ui] builder-data renamed a single csv's wafers under me (`tem_for(
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-246

## R-175: Follow an event that renames the wafers in every tab that caches a prepared table, and check it with an A/B walk of both settings
- Trigger: [crew-builder-ui] The Model tab kept its training table after "A wafer is" chang
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-247

## R-176: When a table grows with its rows, also walk a fixture with more wafers than its fold rows (by_dataset) at 1280x775
- Trigger: [crew-builder-ui] The 7-row alignment table at 1280x775 at 100 % squeezed two ch
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-248

## R-177: When rows are filtered before the TEM join, drop the joined rows that have no SEM value, and test a run with the filter on, not only the row count
- Trigger: [crew-builder-ui] RECIPE = A trained on nothing: TEM values on rows that were no
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-256

## R-178: After a sash move measure again in a bounded loop, and refit the sash on every <Configure> unless the user placed it
- Trigger: [crew-builder-ui] The role list came out one line short after a single sash move
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-257

## R-179: Walk a room finding from qa at 1280x775 at both 96 and 120 dpi before calling it fixed or not reproduced
- Trigger: [crew-builder-ui] qa's "too small at 1280x775" did not show in my 1280x775 walk
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-261

## R-180: Text moved out of a chart goes to a line that folds on a short card, and the walk is rerun at the tightest setting after each move
- Trigger: [crew-builder-ui] Moving the slope to the line under the fit made that line wrap
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-262

## R-181: Run no walk or probe while a suite or the check runs
- Trigger: [crew-builder-ui] I ran walks beside the full suite and the suite took 1155 s wi
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-263

## R-182: When canvas items become an image, draw it with Tk's own GDI calls and compare captures of both pixel by pixel at display 1.0, 1.25 and 1.5 before keeping it
- Trigger: [crew-builder-plot] My first image (Pillow) made the guides visibly heavier than
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-207

## R-183: Every pixel-parity test covers display 1.0 too
- Trigger: [crew-builder-plot] A 1-pixel dashed GDI pen paints its gaps unless the DC is Se
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-208

## R-184: A probe makes its Tk root through semlab.ui.background, which locks the foreground while the window is made
- Trigger: [crew-builder-plot] The probe's own Tk root took the foreground 9 times when sta
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-209

## R-185: Repeat a timing failure in an untouched path before blaming the change, and say in the handoff that it was a spike
- Trigger: [crew-builder-plot] Moving test_timing to check_budget turned a single 210 ms sp
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-210

## R-186: Every new GDI or ctypes create call checks its result before it is cached or selected, and a stub test forces each one to fail and counts handles made against deleted
- Trigger: [crew-builder-plot] `TkLookPainter` checked no GDI result, so a failing call wou
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-215

## R-187: A forced-failure test asserts that the failure was reached
- Trigger: [crew-builder-plot] My first ExtCreatePen case (the line layout) never reached t
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-216

## R-188: A test of a fallback state builds the size where the fallback happens and asserts the state, not only that the query agrees with the canvas
- Trigger: [crew-builder-plot] My first left-out-title case used one long word at 640 px, w
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-227

## R-189: Every layout test of text placement runs at tk scaling 1.0 and 1.25
- Trigger: [crew-builder-plot] At display 1.25 the walk found two overlaps the 1.0 walk mis
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-251

## R-190: Give each item crossing the plot frame its kind on purpose, and check bboxes against the plot with a tolerance of 2 + 1.5 k px
- Trigger: [crew-builder-plot] The first audit counted the histogram marker line and the di
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-252

## R-191: Rerun a failed pixel test alone and in module order before changing code, and report the flake with its log
- Trigger: [crew-builder-plot] A whole-check run failed one pixel test that passed 3 times
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-253

## R-192: When the hook a stub waited for lands, turn the stub into a measurement in the same run; until then a stub line counts as no test
- Trigger: [crew-qa] The bench had stubbed G2 and G3 since W2 ("needs an App test hook"), a
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-226

## R-193: When a fixture adds a condition column, cross it with the TEM dies per csv in truth.json and assert that every value has TEM in every csv that needs it
- Trigger: [crew-qa] The first RECIPE split (die parity) put the TEM dies of four of six cs
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-234

## R-194: When a decision changes the keys a collection produces, list every test that pairs stored values or truth keys with its frames, and map the keys through one helper read from the frame
- Trigger: [crew-qa] D-45 turned 25 older per_wafer tests red (28 failure entries with subt
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-235, L-258

## R-195: After setting a dialog field in a window test, assert the dialog's state shows it before pressing Create
- Trigger: [crew-qa] The Csv line given "W01_LE" stayed empty without an error, and the TEM
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-259

## R-196: When window tests fail inside semlab/, compare the file mtimes with the run's start and rerun the modules on a git archive copy of the last commit before reporting
- Trigger: [crew-qa] Five window errors in one check run all came from one product file tha
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-260

## R-197: When a fixture's shape changes, walk the default flow on it in the window and move every scenario of an old csv to a collection of the new ones
- Trigger: [crew-qa] The first window walk on the new sample, with the line csv in sem/, al
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-264, L-266

## R-198: Base a verdict or a request to another role on a run of your own: reproduce its number with the setup written down, and run a change to its test on a copy of the tree
- Trigger: [crew-qa] builder-ui reported an unseen-wafer RMSE of 0.68 and 0.72; qa's own re
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-225, L-267

## R-199: A test with several budgets takes one baseline pair around all of them and checks them together, last (`check_budgets`), so one skip neither hides a correctness assert nor the other budgets' lines
- Trigger: [crew-builder-ml] Moving the ml budgets meant reordering 4 tests, whose budget a
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-221

## R-200: Read a timing with its load: quote the CPU baseline beside each total and the other suite's result in a paired run, and on a check timeout time the changed tests' share in one process, old build against new, before cutting anything
- Trigger: [crew-builder-ml] A plot budget failed "on a quiet machine" while my suite ran b
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-222, L-255

## R-201: Make key labels once per distinct value (codes + distinct labels) and join them as code pairs, never a str per row
- Trigger: [crew-builder-ml] E-316's 90 ms was a numpy int-to-str cast of every row (35 ms
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-237

## R-202: Measure a GIL claim with a 1 ms sleeper thread beside the call, against the 15 ms timer tick, not by wall time alone
- Trigger: [crew-builder-ml] Freeing the GIL showed only in a sleeper thread's lateness (39
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-238

## R-203: When comparing two routes to one table, build both with the same helper for every step except the one under test, and check max |difference| = 0 before reading any model number
- Trigger: [crew-builder-ml] My first probe stored the TEM with `sorted()` structure names
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-254

## R-204: When a call that reads no row replaces one that reads, test it before the first load and after, and tell the caller any difference
- Trigger: [crew-builder-data] `sem_roles` reads no row, so before a csv's first load it ca
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-250

## R-205: Before fixing a tolerance reported on one frame, measure every csv and care-area frame of that layout, and each candidate fix's hit and false-split rates over seeds, preferring a confirmation from the data's structure
- Trigger: [crew-builder-data] qa reported one line wafer with both care areas as 1 x 1. Ev
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-272, L-273

## R-206: After a change to a Configure-driven layout run the whole tests/ui before hand-back, and log callbacks per function and the handler's sizes when it hangs
- Trigger: [crew-builder-ui] The pinned Run row passed every targeted test and every walk,
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-280

## R-207: Reserve a toggling scroll bar's width in its grid column, so a scrolled column's width never depends on the bar
- Trigger: [crew-builder-ui] A scrolled column whose scroll bar comes and goes changed its
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-281

## R-208: While another role edits a shared package, walk on a copy of the run-start tree with only your owned paths overlaid
- Trigger: [crew-builder-ui] builder-data edited semlab/data during my walks, and the live
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-282

## R-209: Run number proofs with .venv/Scripts/python.exe and quote the interpreter with the numbers
- Trigger: [crew-builder-ui] The proof numbers differed from the brief's in the 12th digit
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-285

## R-210: Run every fit test of the top bar or a room at 120 dpi as well as 96
- Trigger: [crew-builder-ui] Adding the Rows control pushed the top bar to two rows at 1280
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-286

## R-211: For every empty state read the capture of each pane behind the note, not only the state dict
- Trigger: [crew-builder-ui] The no-row state cleared the tables, but walk2 still showed th
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-287

## R-212: When a stall shows only inside the full suite, time the collector and count live Apps before changing a tab's code
- Trigger: [crew-builder-ui] A timing test failed only inside the full suite. The cause was
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-294

## R-213: Place what shows only while busy, never pack it, and keep a reloading line's height until its new words come
- Trigger: [crew-builder-ui] "Updating..." packed in a card head widened the Features colum
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-295

## R-214: Write the root's winfo size into every walk's state.json and say client or frame with each size
- Trigger: [crew-builder-ui] My walk3 capture was 775 px with its menu bar (a 750 px client
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-296

## R-215: Run proof checks with SEMLAB_BUDGET_LOG set to a file per run and quote the timing numbers from it
- Trigger: [crew-builder-ui] The check log kept no numbers of passing tests, and a proof of
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-297

## R-216: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
- Trigger: [crew-qa] My scratch Watcher wrapper read the child's log as UTF-8, but the chil
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-298, L-51

## R-217: Make a bench line or a probe show what it read before its verdict is believed: count a restart only from the first job's own end state, and print a probe's sample count and the instance it read, its sampler kept alive
- Trigger: [crew-qa] G3 failed once in the suite with "restarted: Saving settings" and pass
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-275, L-309

## R-218: Judge a stall budget on its spread over five or more quiet runs against the reference readings, never on a vote of the runs
- Trigger: [crew-qa] One alone run of the stall test missed and four met, but more quiet ru
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-310

## R-219: Assert a product state by its structured fields (the spec, fix, in_use), never by its display text, and turn every key into text before a test searches a state's words
- Trigger: [crew-qa] E29 failed on my own assertion: I compared the alignment in use by its
- Tier: 2
- Enforced-by: (none)
- Instances: 3
- Archive: L-288, L-289, L-302

## R-220: Keep a product function on a test class as a module or a staticmethod, never as a bare function attribute
- Trigger: [crew-qa] A function stored as a class attribute in setUpClass became a bound me
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-276

## R-221: Regenerate a shared fixture folder in scratch, compare every old file by hash, then add the new files and os.replace truth.json; never move the folder away under another role's run
- Trigger: [crew-qa] builder-ui ran full tests/ui against sample_data while I had to regene
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-301

## R-222: Locate a structure on a profile by the middle of its extent near its foot, and measure peak minus truth per row before tuning
- Trigger: [crew-builder-ml] The profile maximum of qa's pads sat 0.8 px off their centre a
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-313

## R-223: Take a profile's pitch as the shortest strong repeat that the best repeat is a multiple of
- Trigger: [crew-builder-ml] A lattice with one missing line repeats more strongly at twice
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-319

## R-224: Match csv rows to the image's peak lines by order from one anchor with one scale for both axes, and move the whole comb, never row by row or by the csv's own spacing
- Trigger: [crew-builder-ml] The other-sites fit went one pitch off on a csv with rows a th
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-314, L-318

## R-225: Charge every fit of rows to lines for each line with a peak that it passes over
- Trigger: [crew-builder-ml] The scale search with free line skipping fitted a harmonic sca
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-320

## R-226: Judge a search's best against the same search run on shuffled values, never against the chance of one placement
- Trigger: [crew-builder-ml] The offset map's best |r| for the null feature (0.36 to 0.44)
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-324

## R-227: Score a map cell only when most of its positions (75 %) are read
- Trigger: [crew-builder-ml] From a start 1.3 pitches off, cells with half the positions of
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-325

## R-228: In a pooled correlation count each side only over groups where both sides vary, per feature
- Trigger: [crew-builder-ml] A site whose ROI means were flat still added its feature count
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-327

## R-229: Hoist what does not change between rounds of an image pass out of them, and time each step of one call before building on it
- Trigger: [crew-builder-ml] Refining 600 positions on 2048 px took 2.26 s, because the sea
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-321, L-326

## R-230: When another role's check fails only on a timing budget after your change, rerun the failing classes alone before calling it yours or noise, and quote both runs
- Trigger: [crew-builder-data] The full UI check failed 2 stall budgets (max 130 ms against
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-290

## R-231: Once other roles' checks run on your tree, change no file under semlab/ until they end, or start them again after the change
- Trigger: [crew-builder-data] I edited `semlab/data/rows.py` once (a robustness tweak, `sa
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-291

## R-232: Compare cached objects value for value through their attributes (a deep compare), never by pickled bytes
- Trigger: [crew-builder-data] My first display-only proof compared the pickled bytes of `c
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-292

## R-233: When a test rewrites a fixture's names, fold them as the product's matcher does (case, .csv) and assert which csv the rewrite reached
- Trigger: [crew-builder-data] by_dataset's TEM names W05_LE as "W05_LE.csv", so a test tha
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-293

## R-234: When a budget names a data set, say which part of it the call reads and bench that part at its full real size
- Trigger: [crew-builder-data] The brief's "20 csv set" budget is about a single csv, since
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-299

## R-235: Derive a channel or feature name a decision names from the built-in pattern or constant that owns it, and run test_names with the first module batch
- Trigger: [crew-builder-data] `NothingNamesAChannelTest` greps semlab/data for channel lit
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-307

## R-236: Drop a Pillow Image object (del, or a with block) before writing over the file it was read from
- Trigger: [crew-builder-data] A test that wrote over a tiff it had just read failed with E
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-308

## R-237: Before calling a same-tables comparison equal, count the entries built (not errors) per kind and side and quote that count
- Trigger: [crew-builder-data] I put the proof's table dump on `ModelTable.table`, which do
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-322

## R-238: A column the workspace adds to a csv's table rides on an existing group (its key, rows and grid), and old and new tables are proved equal on every fixture first
- Trigger: [crew-builder-data] Making the moves features through the group rule as it stood
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-323

## R-239: Copy the tree for an old-vs-new comparison with a Python script in the scratch folder, its paths as literals, never with cp
- Trigger: [crew-builder-data] `cp` with a repo source path was refused by the owned-path g
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-331

## R-240: A warm-over-old proof across two processes generates its tree into the scratch folder with tools.synth.make_fixtures, not synth.fixture_tree
- Trigger: [crew-builder-data] `synth.fixture_tree` deletes its tree when the process exits
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-332

## R-241: Wait on the task id a background call returned, copied from its result, never typed
- Trigger: [crew-builder-ui] I waited twice on a wrong task id and left 30-minute waiters =
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-306

## R-242: Before building a switch or stall fix, A/B the coarse premise first (cost per mapped widget on a bare frame, unmapped against mapped), then narrow it one widget kind at a time
- Trigger: [crew-builder-ui] The Alignment switch cost 36 ms before any paint, and hiding c
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-303, L-312

## R-243: When a timing miss has no single-variant cause after the first A/B round, report the readings and ask whether it is worth more time before starting more variants
- Trigger: [crew-builder-ui] I probed the stall cause for 2 hours across 8 variants, and th
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-311

## R-244: Walk a new chart at 1280x775 at 96 dpi too, and read its shown.left_out in the walk log, not only its what
- Trigger: [crew-builder-ui] My first 96 dpi walk showed the Predict Radius chart without l
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-304

## R-245: When a reserved room would be empty in most states, share one slot between texts that cannot show together, or put them in a title line, before reserving a new row
- Trigger: [crew-builder-ui] Reserving room for every line that might come (cross note, ref
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-330

## R-246: In Registry actions accept both the file name and its stem, and say in test_state which one is reported
- Trigger: [crew-builder-ui] Registry file names carry ".csv", so matching a display name e
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-340

## R-247: When a shown text gets cut, test_state gives the whole text and the key beside it, and tests read the key
- Trigger: [crew-builder-ui] Cutting a shown text broke a test that parsed it back into a k
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-341

## R-248: Read a faint or thin mark's colour, width and count from the image before calling it gone or changing a width
- Trigger: [crew-builder-plot] The brief said the parity lost its grid; its own after captu
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-283, L-470

## R-249: When a change makes plots smaller, compare tick and grid counts per chart with the tree before it
- Trigger: [crew-builder-plot] A plot a few px lower dropped from 7 y ticks to 3 because `t
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-284

## R-250: When a finding names a tab at a window size, measure that chart's real size in the app before choosing a test size
- Trigger: [crew-builder-plot] E-483's chart had no ScatterChart of its own size in my test
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-335

## R-251: Reproduce a flaky pixel test in its module order under load, and identify the bad read by its colour, before changing the capture
- Trigger: [crew-builder-plot] E-494's single test never failed in 600 loaded rounds of its
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-342

## R-252: A capture of a cloaked window waits for a composed frame and checks that the read is this window's drawn frame, never its content
- Trigger: [crew-builder-plot] The old capture accepted any read that was not all black; th
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-343

## R-253: Change the signature pin in tests/plot/test_widgets.py ContractTest together with a new public argument, and name it as the pin
- Trigger: [crew-builder-plot] The ScatterChart signature is pinned in test_widgets `Contra
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-351

## R-254: Never reuse a legend name as a value label; give the caller its own argument
- Trigger: [crew-builder-plot] A legend name and a value name differ ("training die" agains
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-352

## R-255: Reproduce a window poller violation on a HEAD copy before blaming the change, and say so in the handoff
- Trigger: [crew-builder-plot] The check's window poller flagged one foreground take that a
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-471

## R-256: Every root of tests/plot is the quiet tkinter.Tk of tests/plot/_background.py; a window the poller saw is fixed at its source
- Trigger: [crew-builder-plot] A poller violation reproduced on a HEAD copy was not pre-exi
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-472
