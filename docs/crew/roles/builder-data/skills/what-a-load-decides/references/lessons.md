# Lessons behind lessons-builder-data-what-a-load-decides

## L-69 — 2026-12-14 — [crew-builder-data] main's probe showed the fault was not only in parse_die_labe
- What: [crew-builder-data] main's probe showed the U+2212 fault was not only in parse_die_label: `_numeric_share` and the SEM loader missed the same numbers => rule: when a text-reading fault is found in one parser, grep every `pd.to_numeric` / text-to-number call in semlab/data and route them through the one reader (`schema.to_float`)
- Why: U+2212 broke parse_die_label, and the same text made `_numeric_share` miss a number (a U+2212 price column would again be guessed as the die column, E-27) and made SEM rows with U+2212 in XINDEX/YINDEX drop; each reader had its own pd.to_numeric (run 20261214-233357-90b06c)
- How to apply: when one parser misreads text, Grep semlab/data for `pd.to_numeric(` and other text-to-number calls and route each through `schema.to_float` (it normalises with `normalize_number_text`); add a test per reader with the faulty text
- Rule: Route every text-to-number read in semlab/data through schema.to_float, and grep for the other readers when one parser misreads text
- Source: handoff-rule of run 20261214-233357-90b06c#08c5f7be4a

## L-70 — 2026-12-14 — [crew-builder-data] the Edit tool wrote `−` escapes as the literal characters, i
- What: [crew-builder-data] the Edit tool wrote `−` escapes as the literal characters, invisible in a diff => rule: build non-ASCII characters in source with chr(0x....) or a code-point tuple, and grep `[^\x00-\x7F]` over semlab/data before the check
- Why: the Edit tool wrote the `\u2212` escapes as the literal characters, so the source held non-ASCII dashes that look like ASCII in a diff and in review (run 20261214-233357-90b06c)
- How to apply: write non-ASCII characters in semlab/data as code points (`chr(0x2212)`, or a tuple like `schema.MINUS_DASHES`) and Grep `[^\x00-\x7F]` over semlab/data before the check
- Rule: Write non-ASCII characters in source as code points and grep semlab/data for non-ASCII bytes before the check
- Source: handoff-rule of run 20261214-233357-90b06c#7d9369366d

## L-78 — 2026-12-15 — [crew-builder-data] The project care area for `carearea=None` was first taken fr
- What: [crew-builder-data] The project care area for `carearea=None` came from whichever summaries existed, so one call answered "" before a csv was summarised and "LE500" after => rule: a default that resolves from stored state must not depend on which caches or summaries happen to exist; compute it from all sources (summarise what is missing) or refuse
- Why: `carearea=None` resolved from the summaries that existed, so the same call gave "" before a csv was summarised and "LE500" after, and a project alignment saved early became invisible (run 20261214-235808-618ee0)
- How to apply: compute a default that reads stored state from all sources (summarise any csv not yet summarised, as `store._project_carearea` does) or raise DataError naming the choices; test the call before and after a summary
- Rule: Compute a default that reads stored state from all sources or refuse, never from whichever caches or summaries exist
- Source: handoff-rule of run 20261214-235808-618ee0#ac68785d7a

## L-100 — 2026-12-15 — [crew-builder-data] pandas reads TRUE/FALSE next to empty cells as Python boolea
- What: [crew-builder-data] pandas reads TRUE/FALSE next to empty cells as Python booleans, which `pd.to_numeric` turns into 1.0/0.0, so a parse-failure test calls them numbers => rule: check object columns for bool cells separately before calling a column numeric
- Why: pandas reads TRUE/FALSE next to empty cells as Python booleans, and pd.to_numeric turns them into 1.0/0.0, so a parse-failure count called a boolean column numeric (run 20261215-014430-d8aec1)
- How to apply: count bool cells as text before calling a column numeric, as `schema.text_cells` does, and keep a TRUE/FALSE case in test_text_columns
- Rule: Count bool cells as text before calling a column numeric
- Source: handoff-rule of run 20261215-014430-d8aec1#9f718b681c

## L-105 — 2026-12-15 — [crew-builder-data] The E-131 build followed a rule main wrote ("any text makes
- What: [crew-builder-data] My handoff called main's E-131 rule ("any text makes a column not a feature") the owner's, and the cost I noted under left was the sign it was wrong => rule: attribute a rule to the decision that set it (D-number or main), never to the owner unless it quotes the owner; when a rule removes real data, raise a Request to main in the same run
- Why: the E-131 build followed main's rule "any text makes a column not a feature" and the handoff called it the owner's; the cost noted under left (one ERR removes a feature for a whole wafer) was the sign the rule was wrong, and D-33 replaced it one run later (run 20261215-015855-03e724)
- How to apply: in a handoff name the D-number or main as a rule's source, the owner only with a quote; when a cost you note shows a rule drops real data, write it as a Request to main in the same run, not under left
- Rule: Attribute a rule to the decision that set it, and raise a Request to main in the same run when it removes real data
- Source: handoff-rule of run 20261215-015855-03e724#2ce2a750ca

## L-106 — 2026-12-15 — [crew-builder-data] Reading every non-key column over the whole file put to_nume
- What: [crew-builder-data] Reading every non-key column over the whole file put to_numeric on text columns and cost 0.04 s per 30,000-row csv. Reading each distinct value once (`pd.factorize`) brought the load back to 0.137 s => rule: when a per-cell parse widens to text columns, parse distinct values and map back by code, and bench before and after
- Why: reading every non-key column over the whole file put to_numeric on text columns: 0.171 s per 30,000-row csv against 0.132 s before; reading each distinct value once with `pd.factorize` brought it to 0.137 s (run 20261215-015855-03e724)
- How to apply: when a per-cell parse widens to text columns, parse the distinct values and map back by code (`semcsv._read_column`), and bench `load_sem_csv` on 30,000 rows x 44 columns before and after
- Rule: When a per-cell parse widens to text columns, parse distinct values once and map back by code, and bench before and after
- Source: handoff-rule of run 20261215-015855-03e724#b89f38afa3

## L-250 — 2026-12-15 — [crew-builder-data] `sem_roles` reads no row, so before a csv's first load it ca
- What: [crew-builder-data] `sem_roles` reads no row, so before a csv's first load it can only give the scan's roles, which the load may change (D-33: NOTE from feature to metadata). My first test assumed equality with `load_sem(...).roles` and failed => rule: when a no-read call replaces a read, test it before the first load and after, and report any difference to the caller
- Why: `Workspace.sem_roles` (E-337) gives each csv's header and stored roles with no row read: 0.02 s on 20 x 237,780 against 0.57 to 0.66 s for `sniff_csv` plus `load_sem().roles`. Before a csv's first load the stored roles are the scan's, and the load decides over the whole file (D-33): by_dataset's NOTE is empty in its first 50 rows, so the scan calls it a feature and the load makes it metadata. The first test assumed equality and failed.
- How to apply: when a call that reads no row replaces one that does, test it on a fresh workspace before the first load and again after it, assert the difference you expect (tests/data/test_meta_filter.py `SemRolesTest`), and write the difference into the Request to the caller (builder-ui's `_member_roles`) and into the contract text.
- Rule: When a call that reads no row replaces one that reads, test it before the first load and after, and tell the caller any difference
- Source: handoff-rule of run 20261215-183340-1191ad#74e807cdd1
