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
- Instances: 5
- Archive: L-2, L-7, L-17, L-18, L-41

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
- Instances: 3
- Archive: L-19, L-27, L-40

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
- Instances: 2
- Archive: L-9, L-113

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
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-31

## R-30: Cut only a heat map's long column names in the middle, so the end that tells them apart stays
- Trigger: [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for bot
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-34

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

## R-40: Run any new window-opening code under checks/_watch.Watcher from a scratch wrapper before running the suite
- Trigger: [crew-qa] Running a probe of a window under the checks' own watcher showed what
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-51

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
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-75

## R-52: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Trigger: [crew-builder-ui] A PowerShell `.Replace` loop over a one-element array flattene
- Tier: 2
- Enforced-by: (none)
- Instances: 2
- Archive: L-87, L-150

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

## R-55: Give a role at most two always topics of about three short do-first lines, and after the apply read crew skills ROLE until each says it is in the brief of every run
- Trigger: [crew-steward] Three always topics of 7 do-first lines each got 5 of 23 lines in
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-94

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
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-79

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

## R-79: When you add a tab, grep tests/ui for tab counts before running the check
- Trigger: [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list
- Tier: 1
- Enforced-by: (none)
- Instances: 1
- Archive: L-124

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

## R-94: Give every Tk callback of tag_bind and widget bindings a default event argument (e=None), and read a test run stderr for Tk callback errors, which App.errors does not record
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
