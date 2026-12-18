---
name: lessons-builder-data-what-a-load-decides
description: "Use when you change how a load reads text, a column's role, a channel name or an image file, or resolve a default from stored state; open it before the edit: each rule names the reader that misread before and the test to add."
---

# what-a-load-decides

A load turns text into numbers and roles, and each decision there is silent: a sample that misses a late text cell, a reader that misses a Unicode minus, a boolean read as 1.0, a default that depends on which summaries exist, or a role the user set and the load replaced. The owner sees a feature vanish or a number change sign, with no error. Names and image files have the same shape: a channel name spelled in code, or an image still mapped when its file is written, fails only in a later batch or on Windows.

## Do first

- The sample (`sniff_csv`, 500-row head) proposes; `load_sem_csv` decides over every row of the file.
- Roles set by hand (`roles_source = 'user'`) are passed in and kept exactly; the load never replaces them.
- Every text-to-number read goes through `schema.to_float`; booleans count as text (`schema.text_cells`).
- A default read from stored state (care area) is computed from all sources or refused.
- A call that reads no row (`sem_roles`) gives the scan's roles until the first load: test before and after, tell the caller.
- Write a rule's source as its D-number or main; a rule that drops real data is a Request to main now.
- No channel name spelled in semlab/data (build it from the owning pattern; run test_names early); `del` a Pillow Image before writing its file.

## Rules

### Decide a column's role over the whole file; the sample only proposes

The preview rows only propose a role: `sniff_csv` and the head of `load_sem_csv` say what the column looks like at first. The load reads every row of every chunk (dropped rows included) and decides by D-33: a feature when its number cells are at least its text cells, else meta with its cells kept; where the whole file differs from the proposal, the warning says so.

Why: a rule decided on the first rows lost a text column that was empty at first (qa's E-131 fixture: NOTE empty for 600 rows, then text), and the stored roles then hid it in every later load. Main asked for this rule to be stressed.

Example: `semcsv.load_sem_csv` counts per column with `_ColumnPart` / `_read_column` and moves columns after the read loop (`counts`, `moved`); "Column NOTE holds text in 8 of 8 filled cells (data row 601: '...'): it is a column of the file, not a feature." tests/data/test_text_columns.py `KindsTest` holds every kind.

### Never overwrite a role the user set

Roles the user set (`Workspace.set_sem_roles`, `set_file_kind` with roles) are stored with `roles_source = 'user'`; `Workspace.load_sem` passes them to `load_sem_csv`, which keeps them exactly (`t.roles == roles`) and only warns about text cells. Only 'scan' roles are replaced by what the load decides.

Why: before schema 5 the store could not tell hand-set roles from sniffed ones, so a load that corrected roles would overwrite a user's choice, such as a code column `0500` kept as meta. Main asked for this rule to be stressed.

Example: `store._roles_hand_set` decides rows stored before schema 5 (NULL): 'user' unless they equal the scan's proposal; `HandSetTest` and `StoredRolesTest` in test_text_columns cover both.

### Route every text-to-number read through schema.to_float, and grep for the other readers when one parser misreads text

`schema.to_float` is the one reader: it normalises failed non-ASCII cells with `normalize_number_text` (U+2212, the dashes in `MINUS_DASHES`, full-width digits). When a text fault shows in one parser, Grep semlab/data for `pd.to_numeric(` and other text-to-number calls and route each through it, with a test per reader.

Why: U+2212 broke `parse_die_label`, and the same text made `tem._numeric_share` miss a number (a U+2212 price column would again be guessed as the die column, E-27) and made SEM rows with U+2212 in XINDEX/YINDEX drop.

Example: run 20261214-233357-90b06c moved tem.py's die x/y, wide structure, long value, `_numeric_share`, `tem_grid_to_long` and store.py `_prepare_values` onto `to_float`; tests/data/test_tem.py `DIE_FORMS` holds 61 forms.

Lessons: L-69

### Count bool cells as text before calling a column numeric

pandas reads TRUE/FALSE next to empty cells as Python booleans, and `pd.to_numeric` turns them into 1.0/0.0. Test for bool cells before counting a cell as a number, as `schema.text_cells` does.

Why: a parse-failure count called a TRUE/FALSE column numeric, so it would have become a feature of 0s and 1s.

Example: `text_cells(series)` marks a boolean as text; test_text_columns' TRUE/FALSE kind is meta and is written back as "TRUE".

Lessons: L-100

### Write non-ASCII characters in source as code points and grep semlab/data for non-ASCII bytes

Spell a non-ASCII character in source as `chr(0x2212)` or a code-point tuple, never as an escape typed through the Edit tool, and Grep `[^\x00-\x7F]` over semlab/data before the check.

Why: the Edit tool wrote the `−` escapes as the literal characters, which look like ASCII dashes in a diff and in review.

Example: `schema.MINUS_DASHES = (0x2212, 0x2010, ...)` and `_MINUS_TABLE = {c: "-" for c in MINUS_DASHES}`.

Lessons: L-70

### When a per-cell parse widens to text columns, parse distinct values once and bench before and after

A parse that reads every cell of more columns costs per cell; text columns repeat few values. Parse the distinct values (`pd.factorize`) and map back by code, and bench `load_sem_csv` on 30,000 rows x 44 columns before and after.

Why: reading every non-key column over the whole file put to_numeric on text columns: 0.171 s per 30,000-row csv against 0.132 s before; distinct values brought it to 0.137 s.

Example: `semcsv._read_column` factorizes when `len(uniq) * 4 < len(col)`.

Lessons: L-106

### When a call that reads no row replaces one that reads, test it before the first load and after, and tell the caller any difference

A call that answers from stored state and file headers (no row read) gives what the scan stored until a load has decided over the whole file. Test it on a fresh workspace before the csv's first load and again after it, assert the difference you expect, and write that difference into the Request to the caller and into the contract text, so the caller can say whether it accepts it.

Why: `Workspace.sem_roles` (E-337) reads each csv's header line and stored roles: 0.02 s on 20 x 237,780 against 0.57 to 0.66 s for `sniff_csv` plus `load_sem().roles`. Before a first load the stored roles are the scan's, and the load decides over every row (D-33): by_dataset's NOTE is empty in its first 50 rows, so the scan calls it a feature and the load makes it metadata. The first test assumed equality with `load_sem(...).roles` and failed.

Example: tests/data/test_meta_filter.py `SemRolesTest.test_header_and_stored_roles_with_no_row_read` asserts the scan's roles before the load and the load's after; the Request to builder-ui for `_member_roles` (registry.py) said "by_dataset's NOTE shows as Feature until loaded".

Lessons: L-250

### Compute a default that reads stored state from all sources or refuse

A default such as `carearea=None` that is resolved from the workspace must give the same answer whatever was cached or summarised before: compute it from all sources (summarise what is missing) or raise DataError naming the choices. Test the call before and after a summary.

Why: the project care area came from whichever summaries existed, so one call answered "" before a csv was summarised and "LE500" after, and a project alignment saved early became invisible.

Example: `store._project_carearea` takes the union over all non-missing SEM csv, summarising any not summarised; two care areas raise DataError naming them.

Lessons: L-78

### Attribute a rule to the decision that set it, and raise a Request when it removes real data

In a handoff name the D-number or main as a rule's source, and the owner only with a quote. When a cost you note shows that a rule drops real data, write it as a Request to main in the same run, not under `## left`.

Why: the E-131 build followed main's rule "any text makes a column not a feature" and the handoff called it the owner's; the cost noted under left (one ERR removes a feature for a whole wafer) was the sign the rule was wrong, and D-33 replaced it one run later.

Example: run 20261215-015855-03e724 (D-33) wrote "Rule (D-33, main's decision)" and sent the contract sentences to main under Requests.

Lessons: L-105

### Build a channel or feature name from the pattern or constant that owns it, and run test_names with the first module batch

semlab/data spells no channel name: a name a decision gives (D-50's four Topography channels, say) is built from the built-in pattern or constant that owns it. Put tests/data/test_names.py in the first batch of touched modules you run, not only the module under work.

Why: `NothingNamesAChannelTest` greps semlab/data for channel literals; the first `SUM_EXTERNAL_OF`, written with the four names, failed it, and the failure showed only when the touched modules ran together (116 tests, 1 failure), late in the run.

Example: `SUM_EXTERNAL_OF` in semlab/data/images.py is built from `DEFAULT_IMAGE_PATTERNS[0].channel` with `{k}` replaced by 1 to 4 (run 20261216-223036-2840e2).

Lessons: L-307

### Drop a Pillow Image before writing over the file it was read from

Copy the pixels you need (`np.asarray(im)`), then `del` the Image or read it in a `with` block, before a test or semlab/data code writes over the same path.

Why: on Windows Pillow memory-maps an uncompressed tiff and the map lives as long as the Image object, so the write fails with OSError Errno 22 on the owner's machine, while a platform that does not lock the file passes.

Example: a test in W8-image-positions (run 20261216-223036-2840e2) wrote over a tiff it had just read and failed with Errno 22 until the image was deleted first.

Lessons: L-308

## Before hand-back

- A test with a late text cell (past the sample) and one with hand-set roles pass; `py -3.12 -I checks\builder-data.py` and `.venv` tests/data are OK.
- Grep semlab/data for `[^\x00-\x7F]`: nothing new. Any new `pd.to_numeric(` in the diff reads frames already loaded (ORD, SITE, keys), never text from a file; file text goes through `to_float`.
- After a parse change, the handoff quotes `load_sem_csv` on 30,000 rows before and after.
- A new call that reads no row has a test before the first load and after it, and its difference is in the Request to its caller.
- tests/data/test_names.py ran with the first batch of touched modules; a test that reads and then writes an image file passes under `.venv` on Windows.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- data-code-map: where the loader, `text_cells`, `to_float` and the roles flag live.
