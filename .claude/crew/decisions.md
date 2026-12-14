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
