"""Alignment (ui.md section 5): how the TEM structures map onto the SEM positions, why, and the fix by hand.

The search reruns 150 ms after any change as a thread job keyed `alignment.search`. The grid is the
feature's `position_grid` over **every die of the csv** (Prepared.grid; inbox E-12); one die is picked
with `search_alignment(die=...)`, never with a grid of its own. The project's alignment is the default
for every csv (D-9); re-aligning one csv is an ordinary action stored for that csv and TEM dataset.

test_state() keys:
    message          the empty state or error shown ("" when there are candidates)
    tem_dies         [(lot, wafer, x, y)] the dies with TEM in this csv (the only ones that can be picked)
    die              the picked die
    scope            "This die" | "All dies with TEM"
    feature          the current feature;  group: {"key", "name", "n_features"}
    options          {"pool", "tolerance", "min_pairs", "slope", "series"}
    candidates       [{"series", "direction", "offset", "pairs", "r2", "chance", "r2_raw", "slope", "mark"}]
                     best first ("mark": "in use" / "best" / "")
    n_candidates     how many were scored
    best             the best candidate's label (e.g. "Row 7, forward, offset +0") or None
    selected         the label of the selected candidate
    fit              the fit annotation ("R2 = 0.93 (chance 0.08)   n = 66"; the slope is in the line under it)
    diagram          {"n_points", "n_labelled"} of the position diagram of the picked die
    disagree         [die labels] dies whose own best differs and is above its chance level
    undetermined     how many dies are under their chance level
    in_use           {"label", "origin", "r2_here", "rows"} or None: the bottom line
    in_use_text      the bottom line as shown
    notice           {"kind": "amber"|"red", "text", "choices": [...]} or None
    use_scope        the scope drop-down beside "Use this alignment"
    can_realign      "Re-align this csv" is shown;  can_go_back: "Back to the project's alignment" is shown
    messages         the search's messages, as shown
    groups           [{"name", "n_features", "label", "origin"}] what every location group resolves to
    positions        the title of the positions diagram ("Die LOT01 / W01 (-3,-2): 600 points"; with no
                     TEM in this csv: this csv's die and the inherited series marked)
    die_box          the die shown in the die box ("" when no die of this csv has TEM)

test_action(...) names:
    pick_die(die) / set_scope(scope) / set_feature(name)
    set_option(pool=, tolerance=, min_pairs=, slope=, series=)     ("Auto" | "Rows only" | "Columns only" | "Row 7"
                                          | "Col 3"; D-43: the series is stored for the TEM dataset and care area,
                                          and Suggest, Align all and the check per wafer keep to it)
    select_candidate(index)               Click a row of the candidates table
    use_alignment(scope=None, confirm=None)   "Use this alignment" with the drop-down's scope
                                          ("Project" | "This csv and TEM dataset only" | "This wafer only")
    keep_project() / use_preferred(scope)     The amber line's choices ("csv" or "project")
    realign_csv() / back_to_project(confirm=None)
    align_all_groups()                    Pooled search for every group with no alignment, stored as auto
    pick_disagreeing(index)               Click a die in "Dies that disagree"
    set_main_feature(feature)             The Main feature box (D-32), stored per TEM dataset and care area
    align_all() / use_pooled()            Align all in the status card; "Use it for the project"
    pick_status_wafer(index)              A row of the Alignment status card: that wafer for the search
    show_wafers(show)                     Show or fold the status card's wafer table (folded on a short window)
    assign_tem_wafer(lot=None, wafer=None)    "Assign this TEM file to a wafer..." (guess_tem_wafer); under Each csv
                                         "Assign this TEM file to a csv...": the Registry's dialog (temassign),
                                         test_state "assign_dialog" (its page_state) and "assign_text"

More test_state() keys: main_feature; status_head; status [{"wafer", "source", "n_tem", "n_matched",
"die_level", "str_level", "r2", "n_pairs", "chance", "check", "note", "own"}] (Alignment status, D-25;
"check": R2 not above the wafer's own chance level); pooled {"label", "r2", "n_pairs"} after Align all;
feature_groups {feature: the location group in words}; suggestions [{"feature", "r2", "chance",
"margin", "level", "ok", ...}] after Suggest; found_note ("aligned with X; the main feature is now
Y: align again?" or ""); main_note (the request for a main feature, "" when hidden); options_shown.

More actions: suggest() / choose_suggestion(index) (D-32); show_options(show) (the folded search options);
show_chart(page) ("positions" / "fit": the page shown on a short tab, CHARTS_FOLD_HEIGHT).

D-48 (the data scope's Rows condition, `semlab.ui.scope`): the table is read under it (`App.prepared`), the status
card's dies are matched under it (`tem_coverage(where=)`) and every alignment, series and Suggest is stored or read
with it. test_state: where (the condition of the search shown), table_where (of the table read), no_rows (the
empty state when the condition keeps no row, "" otherwise), in_use.found_where ({column: [values]} when the
alignment in use was found under another condition, else None; the amber notice then says both, with "Search
again" / "Keep it"). Actions: search_again(confirm=None) (store the best of the rows kept now for the same place,
with the condition), keep_found().
"""
import contextlib
import re
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Tuple

from semlab.ui import theme
from semlab.ui.project import (carearea_text, csv_label, csv_wafer, die_label, group_labels, group_tip, group_words,
                               is_collection, layout_members, layout_note_of, layout_parts,
                               main_and_series_job, main_feature_of, member_ids, pair_alignments, prep_where,
                               resolved_alignments, SERIES_AUTO, SERIES_COLS, SERIES_ROWS, series_label,
                               series_of, series_only, series_words, set_series_job, wafer_label, where_kw)
from semlab.ui.scope import key as scope_key
from semlab.ui.tabs.base import TabBase
from semlab.ui.widgets.card import Card, card_gap, chart_busy
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.searchlist import SearchList
from semlab.ui.widgets.virtualtable import Column, VirtualTable

SEARCH_DELAY_MS = 150
# the tab's height (px at 100 %) from which the search options show unfolded: at 2048x1100 (tab about 750)
# with the status table's eight rows they left "Dies that disagree" no line (walk, W3-ui-flow)
OPTS_OPEN_HEIGHT = 800
# the Die card's height (px at 100 %) below which the charts give their title line to the plot: the tab's
# height was not enough to know, the pooled line under the status table left the die map and the positions
# "Too small" at 2048x1100 (walk, W3-ui-flow)
TITLES_HEIGHT = 200
# a chart's own height (px at 100 %) from which it keeps its title line (W3-ui-train-facts). The plot's
# layout (semlab.plot.core: 12 above, the title 28, the tick labels about 26, the smallest plot 40, an axis
# label about 20) gives the fit about 126 with its title and 98 without, the maps (no axis labels) about
# 106 and 78. Measured at 125 %: the fit read "Too small" under its title at 143 px (1280x775) and drew it at
# 166 px (2048x1100); the wafer map and the positions drew theirs at 162 to 184 px (walk2 of W3-ui-train-facts).
# The fit's "R2 =" caption (acceptance D5) is drawn under its plot since W5-plot-outside and gives way
# first: at 1280x775 (100 %) the fit was 467 x 133 px with its title and left the caption out (W4-ui-budgets
# item 4). The title repeats the card's head ("5 Fit: <feature>"), so it is the one that gives way: 130 for
# the title, about 25 for the caption line.
# W6-ui-after-scope (E-430): the positions diagram (its row and column names above the plot, the colour bar
# beside it) read "Too small" under its title at 159 px at 125 % (1280x750, RECIPE = A with the amber notice)
# and drew it at 169; without its title it drew at 149. 140 (175 px at 125 %) keeps the title from 175 px only.
CHART_TITLE_HEIGHT = {"fit": 155, "wmap": 120, "diagram": 140}
# W7-ui-layout-rest (D-55 leftovers): a tab lower than this (px at 100 %) is the short size class. There "3 Positions"
# and "5 Fit" are two pages of one card the height of both rows, and the amber notice stands over the foot of the
# Candidates card instead of a slot of its own. At 1280x775 (125 %, tab 611 px) the positions' plot was about 80
# x 60 px of a 309 x 184 chart (a die of 30 rows is tall) and the Candidates table showed 2 rows above the empty
# slot. Decided by the tab's height alone, never by the data. 700: 1280x775 at 100 % (tab about 640) folds too;
# 2048x1152 (tab 988 at 125 %) does not.
CHARTS_FOLD_HEIGHT = 700
CHART_PAGES = ("positions", "fit")
# D-32 (ui.md 5): with no main feature stored no search starts on a feature the user did not choose
MAIN_ASK = "Choose the feature that corresponds to this TEM: the Main feature box above, or Suggest."
MAIN_WAIT = ("No main feature for this TEM dataset in this care area yet. Choose it above (Main feature, or "
             "Suggest), or click a feature in the list to search it for a look.")
# the panes say it short: the long text wrapped letter by letter in the narrow Positions and Fit cards and
# ran off the candidates table at 1280x775 (walk, W3-ui-flow); the long one is self.message and the note
MAIN_WAIT_SHORT = "No main feature yet: choose it in 2 Feature"
# E-408: what the candidates table and the fit say when the collection's csv read different grids (the note
# itself stands in the red notice of 4 Candidates)
LAYOUTS_EMPTY = "No search: the csv do not share one layout"
STATUS_OPEN_HEIGHT = 560    # the tab's height (px at 100 %) from which the status card shows its wafer table
STATUS_MAX_ROWS = 8         # the wafer table grows with its rows up to this many, then scrolls
STATUS_ROWS_HEIGHT = 760    # px at 100 %: (before D-55) a tab this high gave the table more than four rows
STATUS_ROWS = 4             # D-55: the wafer table's rows beside the charts, whatever the data (it scrolls)
STATUS_DELAY_MS = 400      # the status card waits for a quiet moment after the search and the preview
BUSY_JOBS = ("Alignment search", "Alignment preview", "Loading the SEM table", "Loading the SEM collection",
             "Reading the dies with TEM of the SEM collection", "Reading the facts of the SEM collection",
             "Position diagram", "Wafer map", "Across structures", "Scatter", "Distribution")
SCOPES = ["This die", "All dies with TEM"]
USE_SCOPES = ["Project (default for every csv)", "This csv and TEM dataset only", "This wafer only"]
SLOPES = {"Any": 0, "Positive": 1, "Negative": -1}
# W3-ui-tabs-f: what each number of the Candidates table answers (the header's tooltip)
CAND_TIPS = {
    "Series": "the row or column of SEM positions in the die that the TEM sites are matched along",
    "Dir": "the direction the TEM sites run along that series: forward or backward",
    "Off": "how many positions the TEM sites are shifted along the series",
    "Pairs": "how many SEM-TEM pairs this choice gives over the dies searched",
    "R2 pooled": "how well this choice lines the feature up with TEM across all dies, each die's mean "
                 "removed; 1 is perfect, Random is what a random choice gives here",
    "Chance": "the Match a random choice of positions gives on these dies: a Match near it says nothing",
    "R2 raw": "the Match with each die's mean left in: a die-to-die offset counts for or against it",
    "Slope": "how much TEM changes per unit of the feature under this choice (its sign: the direction)",
}
IN_USE_TIP = ("match: how well the alignment in use lines the feature up with TEM over the dies searched, each "
              "die's mean removed; 1 is perfect, \"by chance\" is what a random choice of positions gives here")
ORIGIN = {"pair": "this csv", "project": "project", "project-similar": "project (similar features)"}
FEW_PAIRS = 5
AMBER = "#fff4e5"
RED = "#fdecea"


def spec_series(spec: Any) -> str:
    if spec.kind == "die":
        return "One value per die"
    return "%s %d" % ("Row" if spec.axis == "row" else "Col", spec.index)


def _fmt(v: Any, nd: int = 3) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if f != f else ("%." + str(nd) + "f") % f


# ------------------------------------------------------------------------------------ job functions

def resolve_here(grid: Any, spec: Any) -> Tuple[Any, str]:
    """A stored spec in the numbers of the grid at hand (E-140/E-149: `resolve_spec`; the project's
    alignment found on "All SEM csv" is Row 8 there and Row 7 on LOT01_grid alone): (the resolved
    spec, "") or (None, why it is not in this data, builder-data's words)."""
    if spec is None:
        return None, "no alignment"
    if spec.kind == "die":
        return spec, ""
    from semlab.data import AlignmentError, resolve_spec
    try:
        here = resolve_spec(spec, grid)
    except AlignmentError as exc:
        return None, str(exc)
    try:
        n = len(grid.series_cells(here.axis, here.index))
    except Exception:  # noqa: BLE001 - AlignmentError: out of range (a spec made before anchors)
        n = 0
    if n < 2:
        axis, count = ("rows", grid.n_rows) if here.axis == "row" else ("columns", grid.n_cols)
        return None, "%s does not exist in this data (%s 0..%d)" % (spec_series(here), axis, count - 1)
    return here, ""


def _series_exists(grid: Any, spec: Any) -> bool:
    return resolve_here(grid, spec)[0] is not None


def is_old_spec(spec: Any) -> bool:
    """An alignment stored before anchors (E-140): read in the grid's numbers, to be checked."""
    return spec is not None and spec.kind == "series" and spec.anchor is None


def _search_job(ctx: Any, ws: Any, tem_cache: Any, prep: Any, sem_id: int, tem_id: int, feature: str,
                die: Any, all_dies: bool, pool: bool, tol: Optional[float], min_pairs: int, slope: int,
                only: Optional[Tuple[str, int]], wafer: Any) -> Dict[str, Any]:
    import math
    from semlab.data import AlignmentError, resolve_alignments, search_alignment
    tem = tem_cache.get(ws, tem_id, prep.dataset_id)
    pts, grid = prep.grid(feature, tol, tol)
    keys = set((str(a), str(b), int(c), int(d)) for a, b, c, d in
               tem[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates().itertuples(index=False))
    tem_dies = sorted(k for k in keys if k in set(prep.dies))
    # W3-ui-tabs-f: the tolerance is the tooltip's, not the line's
    out = {"tem_dies": tem_dies, "grid": "%d rows x %d columns" % (grid.n_rows, grid.n_cols),
           "grid_tip": "Positions closer than %.3g in x and %.3g in y count as one row or column" % (
               grid.tol_x, grid.tol_y), "n_rows": grid.n_rows, "n_cols": grid.n_cols}
    group = prep.group_of.get(feature)
    out["group"] = {"key": group.key, "name": group.name, "n_features": len(group.features),
                    "features": list(group.features)} if group is not None else None
    # what each group resolves to (the bottom line and the groups list)
    ca = prep.area
    project = ws.project_alignments(carearea=ca)
    pair, overrides = pair_alignments(ws, prep, tem_id)
    resolved = resolve_alignments(prep.groups, project, pair)
    src = {}
    found = {}      # D-48: the condition each stored alignment was found under, when it is not the scope's
    wk = where_kw(prep_where(prep))
    for mid in member_ids(prep):
        rows = ws.alignment_rows(tem_id, mid, carearea=ca, **wk)
        for r in rows.itertuples():
            if str(r.carearea) == str(ca):
                src[("pair", r.group_key, r.wafer_key or "")] = r.source
                if bool(getattr(r, "where_differs", False)):
                    found[("pair", r.group_key, r.wafer_key or "")] = dict(getattr(r, "where", None) or {})
    prow = ws.project_alignment_rows(carearea=ca, **wk)
    for r in prow.itertuples():
        if str(r.carearea) == str(ca):
            src[("project", r.group_key, "")] = r.source
            if bool(getattr(r, "where_differs", False)):
                found[("project", r.group_key, "")] = dict(getattr(r, "where", None) or {})
    out["groups"] = []
    out["labels"] = group_labels(ws, prep, tem_id)        # D-31 words (semlab.data.label_groups)
    for g in prep.groups:
        ra = resolved.get(g.key)
        # E-149: a stored alignment is named by its place in the die, the same on every selection
        out["groups"].append({"key": g.key, "name": g.name, "n_features": len(g.features),
                              "label": ra.spec.place_label() if ra else "none",
                              "origin": ORIGIN.get(ra.origin, ra.origin) if ra else ""})
    out["has_project"] = group is not None and group.key in project
    out["has_pair"] = group is not None and group.key in pair
    in_use = None
    if group is not None:
        w = tuple(wafer) if wafer is not None else None
        if w is not None and group.key in overrides.get(w, {}):
            k = ("pair", group.key, _wafer_key(csv_wafer(prep, w)))
            in_use = {"spec": overrides[w][group.key], "origin": "this wafer", "source": src.get(k, ""),
                      "found_where": found.get(k)}
        elif group.key in resolved:
            ra = resolved[group.key]
            kind = "pair" if ra.origin == "pair" else "project"
            k = (kind, ra.group_key, "")
            in_use = {"spec": ra.spec, "origin": ORIGIN.get(ra.origin, ra.origin), "source": src.get(k, ""),
                      "found_where": found.get(k)}
    out["where"] = prep_where(prep)
    out["others_using_project"] = 0
    if group is not None and group.key in project:
        n = 0
        mine = set(member_ids(prep))
        for r in ws.sem_datasets().itertuples():
            if int(r.id) not in mine and group.key not in ws.alignments(tem_id, int(r.id), carearea=ca)[0]:
                n += 1
        out["others_using_project"] = n
    if in_use is not None:          # every path below shows it: label and existence first
        # E-149: what is drawn and scored is what the tables use, the stored spec resolved on this grid;
        # it is named by its place in the die ("Row at y 2.95, ..."), its numbers here beside it
        stored = in_use["spec"]
        here, why = resolve_here(grid, stored)
        in_use["stored"] = stored
        in_use["label"] = stored.place_label()
        in_use["old"] = is_old_spec(stored)
        in_use["exists"] = here is not None
        in_use["why"] = why
        if here is not None:
            in_use["spec"] = here
            in_use["here"] = here.label()
    out["in_use"] = in_use
    if not tem_dies:
        # TEM was cut on another csv: nothing to search or score here; show this csv's current die
        # with the inherited series marked, never the previous csv's numbers (ui.md 5, D11)
        names = ws.tem_datasets()
        hit = names.loc[names["id"] == tem_id]
        tem_name = str(hit["name"].iloc[0]) if len(hit) else "this TEM dataset"
        out["empty"] = "No die of this csv has TEM in %s." % tem_name
        out["no_tem"] = True
        show = tuple(die) if die is not None and tuple(die) in set(prep.dies) else _central_die(prep.dies, wafer)
        out["show_die"] = show
        if show is not None:
            # W3-ui-align-large: on a collection's facts only this die's rows are read, now that it is shown
            dpts = prep.die_points(ws, show, feature) if hasattr(prep, "die_points") else pts
            out["die_points"] = _die_points(dpts, grid, show, in_use["spec"] if in_use and in_use["exists"] else None)
        return out
    if die is None or tuple(die) not in tem_dies:
        die = tem_dies[0]
    out["die"] = die
    search_die = None if all_dies else tuple(die)
    ctx.check()
    try:
        res = search_alignment(pts, tem, grid, feature, min_pairs=min_pairs, die=search_die,
                               slope_sign=slope, only=only)
    except AlignmentError as exc:
        out["empty"] = str(exc)
        return out
    cands = list(res.candidates)
    pooled = None
    if pool and group is not None and len(group.features) > 1:
        sums = {}   # type: Dict[Any, List[float]]
        for f in group.features:
            ctx.check()
            if f == feature:
                r = res
            else:
                p2, g2 = prep.grid(f, tol, tol)
                try:
                    r = search_alignment(p2, tem, g2, f, min_pairs=min_pairs, die=search_die, slope_sign=slope,
                                         only=only)
                except AlignmentError:
                    continue
            for c in r.candidates:
                sums.setdefault(c.spec, []).append(c.r2)
        pooled = {s: sum(v) / len(v) for s, v in sums.items()}
        cands.sort(key=lambda c: -pooled.get(c.spec, -1.0))
    out["candidates"] = cands
    out["pooled"] = pooled
    out["best"] = cands[0] if cands else None
    out["n_candidates"] = res.n_candidates
    out["messages"] = list(res.messages)
    if not all_dies and res.best is not None and res.best.r2_chance > 0.5:
        out["messages"].append("One die with %d pairs: any alignment can reach R2 %.2f by chance. Use All dies "
                               "with TEM." % (res.best.n_pairs, res.best.r2_chance))
    bd = res.by_die
    dis, und = [], 0
    if len(bd):
        for r in bd.itertuples():
            det = bool(getattr(r, "determined", True))
            if not det:
                und += 1
            elif not bool(r.agrees) and r.r2 == r.r2:
                dis.append((str(r.LOTID), str(r.WAFERID), int(r.XINDEX), int(r.YINDEX)))
    out["disagree"] = dis
    out["undetermined"] = und
    if in_use is not None:
        spec = in_use["spec"]
        hit = next((c for c in res.candidates if c.spec == spec), None)
        in_use["r2_here"] = hit.r2 if hit is not None else float("nan")
        in_use["chance"] = hit.r2_chance if hit is not None else float("nan")
        in_use["rows"] = hit.n_pairs if hit is not None and in_use["exists"] else 0
        in_use["n_dies"] = int(hit.n_dies) if hit is not None else 0
    return out


def _rows_said(where: Any) -> str:
    """D-48: "every row" or "the rows where RECIPE = A"."""
    from semlab.ui.rows import clean_where, where_words
    w = clean_where(where)
    return "the rows where %s" % where_words(w) if w else "every row"


def _central_die(dies: List[Any], wafer: Any) -> Optional[Tuple[str, str, int, int]]:
    """The die nearest the centre of the context's wafer (or of the csv's first wafer)."""
    pick = [d for d in dies if wafer is None or (d[0], d[1]) == tuple(wafer)] or list(dies)
    if not pick:
        return None
    first = (pick[0][0], pick[0][1])
    pick = [d for d in pick if (d[0], d[1]) == first]
    return min(pick, key=lambda d: (abs(d[2]) + abs(d[3]), d[2], d[3]))


def _die_points(pts: Any, grid: Any, die: Any, spec: Any) -> Dict[str, Any]:
    """The feature's points in one die and, when `spec` is given, the positions of its series
    (labelled by their place along it, in the direction of the alignment)."""
    d = tuple(die)
    p = pts.loc[(pts["LOTID"] == d[0]) & (pts["WAFERID"] == d[1]) & (pts["XINDEX"] == d[2]) & (pts["YINDEX"] == d[3])]
    out = {"px": p["XLOCAL"].to_numpy(), "py": p["YLOCAL"].to_numpy(), "prow": p["ROW"].to_numpy(),
           "pcol": p["COL"].to_numpy(), "pval": p["value"].to_numpy(), "lx": [], "ly": [], "labels": []}
    if spec is not None and spec.kind != "die":
        cells = grid.series_cells(spec.axis, spec.index)
        if spec.reverse:
            cells = list(reversed(cells))
        for k, (r, c) in enumerate(cells):
            q = p.loc[(p["ROW"] == r) & (p["COL"] == c)]
            if len(q):
                out["lx"].append(float(q["XLOCAL"].iloc[0]))
                out["ly"].append(float(q["YLOCAL"].iloc[0]))
                out["labels"].append("%d" % (k + 1))
    return out


def _preview_job(ctx: Any, ws: Any, tem_cache: Any, prep: Any, tem_id: int, feature: str, spec: Any,
                 die: Any, all_dies: bool, tol: Optional[float]) -> Dict[str, Any]:
    from semlab.data import alignment_pairs
    tem = tem_cache.get(ws, tem_id, prep.dataset_id)
    pts, grid = prep.grid(feature, tol, tol)
    d = tuple(die)
    pairs = alignment_pairs(pts, tem, grid, spec, die=None if all_dies else d)
    mine = (pairs["LOTID"] == d[0]) & (pairs["WAFERID"] == d[1]) & (pairs["XINDEX"] == d[2]) & (pairs["YINDEX"] == d[3])
    p = pts.loc[(pts["LOTID"] == d[0]) & (pts["WAFERID"] == d[1]) & (pts["XINDEX"] == d[2]) & (pts["YINDEX"] == d[3])]
    lab = pairs.loc[mine]
    return {"tem": pairs["TEM"].to_numpy(), "sem": pairs["SEM"].to_numpy(), "mine": mine.to_numpy(),
            "px": p["XLOCAL"].to_numpy(), "py": p["YLOCAL"].to_numpy(), "prow": p["ROW"].to_numpy(),
            "pcol": p["COL"].to_numpy(), "pval": p["value"].to_numpy(),
            "lx": lab["XLOCAL"].to_numpy(), "ly": lab["YLOCAL"].to_numpy(),
            "labels": [str(s) for s in lab["STRUCTURE"]], "n_pairs": int(len(pairs))}


def csv_of(prep: Any, wafer: Any) -> int:
    """The SEM dataset an alignment "for this csv" is stored for: the csv itself, or in a collection
    the csv the wafer comes from (the first member when no wafer is given)."""
    if prep.collection is None:
        return int(prep.dataset_id)
    if wafer is not None and tuple(wafer) in prep.wafer_source:
        return int(prep.wafer_source[tuple(wafer)][0])
    ids = member_ids(prep)
    if not ids:
        raise ValueError("The collection has no csv left in this care area.")
    return ids[0]


def _store_job(ctx: Any, ws: Any, what: str, prep: Any, tem_id: int, group: Dict[str, Any], spec: Any,
               score: Dict[str, Any], wafer: Any, source: str = "user", feature: str = "") -> str:
    """`feature` (D-32): the feature the alignment was found with, "" for a search pooled over the group. D-48:
    stored with the scope's Rows condition the table was read under (the rows it was found on)."""
    ca = prep.area
    wk = where_kw(prep_where(prep))
    if what == "project":
        ws.save_project_alignment(group["key"], spec, group["features"], score=score, source=source, carearea=ca,
                                  feature=feature or "", **wk)
    elif what == "csv":
        ws.save_alignment(tem_id, csv_of(prep, wafer), group["key"], spec, score=score, source=source, carearea=ca,
                          feature=feature or "", **wk)
    elif what == "wafer":
        # D-41, D-45: stored for the csv under its own lot and wafer; the collection names it by the csv
        ws.save_alignment(tem_id, csv_of(prep, wafer), group["key"], spec, score=score, source=source,
                          wafer=csv_wafer(prep, wafer), carearea=ca, feature=feature or "", **wk)
    elif what == "delete_csv":
        for mid in ([csv_of(prep, wafer)] if wafer is not None else member_ids(prep)):
            ws.delete_alignment(tem_id, mid, group["key"], carearea=ca)
    return what


def _align_all_job(ctx: Any, ws: Any, tem_cache: Any, prep: Any, tem_id: int, min_pairs: int,
                   tol: Optional[float]) -> List[str]:
    from semlab.data import search_alignment
    tem = tem_cache.get(ws, tem_id, prep.dataset_id)
    resolved, _pair, _ = resolved_alignments(ws, prep, tem_id)
    main = main_feature_of(ws, tem_id, prep.area)
    only = series_of(ws, tem_id, prep.area)        # D-43: every automatic search keeps to the stored series
    done = []
    for k, g in enumerate(prep.groups):
        ctx.check()
        ctx.progress(k / max(1, len(prep.groups)), g.name)
        if g.key in resolved:
            continue
        f = main if main in g.features else g.features[0]       # D-32: the main feature leads its group
        pts, grid = prep.grid(f, tol, tol)
        res = search_alignment(pts, tem, grid, f, min_pairs=min_pairs, only=only)
        if res.best is None:
            continue
        b = res.best
        ws.save_project_alignment(g.key, b.spec, g.features, score={"r2": b.r2, "n_pairs": b.n_pairs,
                                                                     "r2_chance": b.r2_chance}, source="auto",
                                  carearea=prep.area, feature=f, **where_kw(prep_where(prep)))
        done.append("%s: %s" % (g.name, b.spec.label()))
    return done


SUGGEST_TOP = 5


def _suggest_job(ctx: Any, ws: Any, tem_cache: Any, prep: Any, tem_id: int) -> List[Dict[str, Any]]:
    """Suggest (D-32): the features of the care area ranked by how far their best alignment scores above
    its chance level over the dies with TEM (`suggest_main_feature`); the first five."""
    import math
    from semlab.data import suggest_main_feature
    tem = tem_cache.get(ws, tem_id, prep.dataset_id)
    # W3-ui-align-large: on a collection's facts `df` holds the dies with TEM and the grids are the facts'
    facts = getattr(prep, "facts", None)
    kw = {"facts": facts} if facts is not None else {}
    kw.update(where_kw(prep_where(prep)))           # D-48: facts read under the scope's Rows go with them
    only = series_of(ws, tem_id, prep.area)        # D-43: the suggestion keeps to the stored series
    if only is not None:
        kw["only"] = only
    res = suggest_main_feature(prep.df, list(prep.features), tem, top=SUGGEST_TOP, cancel=ctx.cancelled,
                               progress=ctx.progress, **kw)
    out = []
    for r in res.itertuples(index=False):
        margin = float(r.margin)
        out.append({"feature": str(r.feature), "group": str(r.group), "r2": float(r.r2), "chance": float(r.r2_chance),
                    "margin": margin, "level": str(r.level or ""), "ok": math.isfinite(margin),
                    "label": r.spec.label() if r.spec is not None else ""})
    return out


def suggest_text(s: Dict[str, Any]) -> str:
    """One suggested main feature as the button shows it: R2 and, in brackets, the margin over chance
    (the head above the buttons says so; the short text keeps all five in view at 1280x775)."""
    if not s["ok"]:
        return "%s: none found" % s["feature"]
    return "%s  %.2f (%+.2f)%s" % (s["feature"], s["r2"], s["margin"], "  DIE only" if s["level"] == "DIE" else "")


def _main_feature_job(ctx: Any, ws: Any, tem_id: int, carearea: Any, feature: Optional[str]) -> Optional[str]:
    ws.set_main_feature(int(tem_id), feature or None, carearea=carearea)
    return feature


def _r2(x: Any, y: Any) -> float:
    import numpy as np
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3 or np.std(x[ok]) == 0 or np.std(y[ok]) == 0:
        return float("nan")
    return float(np.corrcoef(x[ok], y[ok])[0, 1] ** 2)


def _wafer_score(p: Any) -> Tuple[float, int, int]:
    """(R2, pairs, dies) of an alignment's pairs on one wafer, scored as the search scores it: centred
    per die when several dies take part (dies with fewer than 2 pairs left out)."""
    import numpy as np
    keys = ["XINDEX", "YINDEX"]
    p = p.loc[np.isfinite(p["TEM"].to_numpy(dtype=float)) & np.isfinite(p["SEM"].to_numpy(dtype=float))]
    sizes = p.groupby(keys, observed=True)["TEM"].transform("size")
    n_dies = int(p[keys].drop_duplicates().shape[0])
    if n_dies > 1:
        p = p.loc[sizes.to_numpy() >= 2]
        n_dies = int(p[keys].drop_duplicates().shape[0])
        t = p["TEM"] - p.groupby(keys, observed=True)["TEM"].transform("mean")
        s = p["SEM"] - p.groupby(keys, observed=True)["SEM"].transform("mean")
        return _r2(t, s), int(len(p)), n_dies
    return _r2(p["TEM"], p["SEM"]), int(len(p)), n_dies


def _wafer_chance(n_pairs: int, n_dies: int) -> float:
    """The R2 one fixed alignment reaches by luck on a wafer with these pairs (`chance_r2` with one
    candidate: an inherited alignment is not chosen on the wafer it is checked on)."""
    from semlab.data import chance_r2
    if n_pairs <= 0:
        return float("nan")
    return float(chance_r2(n_pairs, max(1, n_dies), 1)[0])


def _found_with(ws: Any, prep: Any, tem_id: int, group: Any, resolved: Dict[str, Any]) -> str:
    """The feature the alignment the anchor group resolves to was found with (D-32; "" when it was
    pooled, stored before the feature was recorded, or there is none)."""
    ra = resolved.get(group.key)
    if ra is None:
        return ""
    ca = prep.area
    try:
        if ra.origin == "pair":
            for mid in member_ids(prep):
                rows = ws.alignment_rows(tem_id, mid, carearea=ca)
                hit = rows.loc[(rows["group_key"] == ra.group_key) & (rows["wafer_key"] == "")
                               & (rows["carearea"].astype(str) == str(ca))]
                if len(hit):
                    return str(hit["feature"].iloc[0] or "")
            return ""
        rows = ws.project_alignment_rows(carearea=ca)
        hit = rows.loc[(rows["group_key"] == ra.group_key) & (rows["carearea"].astype(str) == str(ca))]
        return str(hit["feature"].iloc[0] or "") if len(hit) else ""
    except Exception:  # noqa: BLE001 - an older workspace without the column: nothing to say
        return ""


def _status_job(ctx: Any, ws: Any, tem_cache: Any, prep: Any, tem_id: int, feature: Optional[str],
                own_best: bool = False, min_pairs: int = 3) -> Dict[str, Any]:
    """The Alignment status card (ui.md 5, D-25): one row per wafer of the TEM dataset and of the SEM
    data at hand, from `tem_coverage` in the care area, with the alignment the anchor group resolves
    to on the wafer and the R2 it scores there. `own_best` (Align all): also the pooled best over every
    wafer with TEM and each wafer's own best."""
    from semlab.data import alignment_pairs, search_alignment
    ca = prep.area
    wk = where_kw(prep_where(prep))         # D-48: a die is matched when it has a row the scope's Rows keep
    if prep.collection is not None:
        cov = ws.tem_coverage(int(tem_id), collection_id=prep.collection, carearea=ca, **wk)
    else:
        cov = ws.tem_coverage(int(tem_id), dataset_id=int(prep.dataset_id), carearea=ca, **wk)
    main = main_feature_of(ws, tem_id, ca)
    anchor_feature = main if main in prep.group_of else (feature if feature in prep.group_of else None)
    resolved, _pair, overrides = resolved_alignments(ws, prep, tem_id)
    group = prep.group_of.get(anchor_feature) if anchor_feature else None
    if group is None:
        group = next((g for g in prep.groups if g.key in resolved), prep.groups[0] if prep.groups else None)
        anchor_feature = group.features[0] if group is not None else None
    tem = tem_cache.get(ws, tem_id, prep.dataset_id)
    pts = grid = None
    if anchor_feature is not None:
        pts, grid = prep.grid(anchor_feature)
    scores = {}          # spec -> {(lot, wafer): (r2, n)}

    def score(spec: Any) -> Dict[Any, Any]:
        if spec not in scores:
            out = {}
            try:
                pairs = alignment_pairs(pts, tem, grid, spec)
                for (lot, waf), p in pairs.groupby(["LOTID", "WAFERID"], observed=True):
                    r2, n, nd = _wafer_score(p)
                    out[(str(lot), str(waf))] = (r2, n, _wafer_chance(n, nd))
            except Exception:  # noqa: BLE001 - a series this grid does not have scores nothing
                pass
            scores[spec] = out
        return scores[spec]

    rows = []
    for r in cov.itertuples():
        ctx.check()
        w = (str(r.LOTID), str(r.WAFERID))
        n_tem, n_m = int(r.n_tem_dies or 0), int(r.n_matched or 0)
        if n_tem == 0:
            die_level = "no TEM: prediction only"
        elif n_m == n_tem:
            die_level = "ready"
        elif n_m > 0:
            die_level = "%d of %d dies" % (n_m, n_tem)
        else:
            die_level = "not matched"
        spec, origin = None, ""
        if group is not None:
            if group.key in overrides.get(w, {}):
                spec = overrides[w][group.key]
                origin = "this csv" if prep.collection is not None else "this wafer"
            elif group.key in resolved:
                spec = resolved[group.key].spec
                origin = ORIGIN.get(resolved[group.key].origin, resolved[group.key].origin)
        r2, n, chance = (float("nan"), 0, float("nan"))
        if spec is not None and n_m > 0 and pts is not None:
            r2, n, chance = score(spec).get(w, (float("nan"), 0, float("nan")))
        str_level, why, here = "", "", None
        old = is_old_spec(spec)
        if n_m > 0:
            # E-149: named by its place in the die, the same on every selection
            str_level = ("%s %s (%s)" % (group.name, spec.place_label(), origin)) if spec is not None else "no alignment"
            if spec is not None and grid is not None:
                here, why = resolve_here(grid, spec)
                if here is None:
                    str_level += "   not in this data"
        # "check": the alignment does not beat this wafer's own chance level (R2 under it, or no pairs);
        # one stored before anchors is checked too (E-140: "made before anchors: check")
        rows.append({"wafer": w, "source": str(r.SOURCE or "") or "(no csv)", "n_tem": n_tem,
                     "n_matched": n_m if str(r.SOURCE or "") else None, "die_level": die_level,
                     "str_level": str_level, "r2": r2, "n_pairs": n, "chance": chance,
                     "check": bool(spec is not None and n_m > 0 and (r2 != r2 or not (r2 > chance) or old)),
                     "old": bool(old and n_m > 0), "why": why, "spec_here": here,
                     "note": str(r.note or ""), "unmatched": list(r.unmatched or []), "own": "", "own_best": None})
    out = {"rows": rows, "warnings": list(cov.attrs.get("warnings", []) or []), "main": main,
           "anchor": {"feature": anchor_feature, "group": group.name if group is not None else ""},
           "group": {"key": group.key, "name": group.name, "features": list(group.features)} if group is not None else None,
           "carearea": ca, "pooled": None,
           "found_with": _found_with(ws, prep, tem_id, group, resolved) if group is not None else ""}
    only = series_of(ws, tem_id, ca)          # D-43: the check per wafer keeps to the stored series
    out["series"] = series_words(only)
    if own_best and pts is not None:
        ctx.progress(0.3, "the pooled search over every wafer")
        res = search_alignment(pts, tem, grid, anchor_feature, min_pairs=min_pairs, only=only)
        if res.best is not None:
            b = res.best
            out["pooled"] = {"spec": b.spec, "label": b.spec.label(), "r2": b.r2, "chance": b.r2_chance,
                             "n_pairs": b.n_pairs, "feature": anchor_feature, "group": {"key": group.key, "name": group.name,
                                                             "features": list(group.features)}}
        with_tem = [x for x in rows if x["n_matched"]]
        for k, x in enumerate(with_tem):
            ctx.check()
            ctx.progress(0.3 + 0.7 * k / max(1, len(with_tem)), "wafer %s" % wafer_label(*x["wafer"]))
            ob = _own_best(pts, tem, grid, anchor_feature, x["wafer"], min_pairs, only)
            x["own"], x["own_best"] = ob["text"], ob["best"]
    return out


def _tem_wafer_name(r: Dict[str, Any]) -> str:
    """The name of a TEM wafer no csv here has: the csv the TEM file names (tem_coverage's note "TEM names the csv
    'W07_LE' and no member has that name"), else its lot and wafer. On by_dataset every TEM row reads LOT01 / W01,
    so the lot and wafer alone named the wrong wafer (W6-ui-after-scope)."""
    m = re.search(r"the csv '([^']+)'", str(r.get("note") or ""))
    return m.group(1) if m else wafer_label(*r["wafer"])


def _own_best(pts: Any, tem: Any, grid: Any, feature: str, wafer: Any, min_pairs: int,
              only: Any = None) -> Dict[str, Any]:
    """One wafer's own best alignment, searched on the grid of every die (the grid the stored spec
    resolves on), within the stored series (D-43): {"text", "best": {"spec", "label", "r2", "chance", "n_pairs",
    "feature"} or None}."""
    from semlab.data import search_alignment
    sub = pts.loc[(pts["LOTID"] == wafer[0]) & (pts["WAFERID"] == wafer[1])]
    try:
        own = search_alignment(sub, tem, grid, feature, min_pairs=min_pairs, only=only).best
    except Exception:  # noqa: BLE001 - too few pairs on one wafer
        own = None
    if own is None:
        return {"text": "-", "best": None}
    return {"text": "%s (R2 %.2f)" % (own.spec.label(), own.r2),
            "best": {"spec": own.spec, "label": own.spec.label(), "place": own.spec.place_label(), "r2": own.r2,
                     "chance": own.r2_chance, "n_pairs": own.n_pairs, "feature": feature}}


def _own_best_job(ctx: Any, ws: Any, tem_cache: Any, prep: Any, tem_id: int, feature: str, wafer: Any,
                  min_pairs: int) -> Dict[str, Any]:
    """The own best of one wafer marked "check" (W3-ui-models: filled as soon as its score is known, one
    wafer at a time after the status)."""
    tem = tem_cache.get(ws, tem_id, prep.dataset_id)
    pts, grid = prep.grid(feature)
    out = _own_best(pts, tem, grid, feature, wafer, min_pairs, series_of(ws, tem_id, prep.area))
    out["wafer"] = tuple(wafer)
    return out


def _wafer_key(wafer: Any) -> str:
    return "%s|%s" % (wafer[0], wafer[1])


def _use_own_job(ctx: Any, ws: Any, prep: Any, tem_id: int, group: Dict[str, Any], wafer: Any,
                 best: Dict[str, Any]) -> Dict[str, Any]:
    """"Use own best": the wafer's own alignment stored for that wafer (source user). Returns what Undo
    needs: the wafer's alignment row before (None when it had none)."""
    ca = prep.area
    csv = csv_of(prep, wafer)
    own = csv_wafer(prep, wafer)           # the csv's own lot and wafer (D-41, D-45)
    before = None
    rows = ws.alignment_rows(tem_id, csv, carearea=ca)
    hit = rows.loc[(rows["group_key"] == group["key"]) & (rows["wafer_key"] == _wafer_key(own))
                   & (rows["carearea"].astype(str) == str(ca))]
    if len(hit):
        h = hit.iloc[0]
        before = {"spec": h["spec"], "score": h["score"], "source": str(h["source"] or "user"),
                  "feature": str(h["feature"] or ""),
                  "where": dict(h["where"] or {}) if "where" in hit.columns else {}}
    score = {"r2": float(best["r2"]), "n_pairs": int(best["n_pairs"]), "r2_chance": float(best["chance"])}
    ws.save_alignment(tem_id, csv, group["key"], best["spec"], score=score, source="user",
                      wafer=own, carearea=ca, feature=best.get("feature") or "", **where_kw(prep_where(prep)))
    return {"before": before, "csv": csv, "wafer": tuple(wafer), "own": own, "group": group, "carearea": ca,
            "tem_id": tem_id}


def _undo_own_job(ctx: Any, ws: Any, done: Dict[str, Any]) -> str:
    """Undo of "Use own best": the wafer's row as it was (deleted when there was none)."""
    b = done["before"]
    own = tuple(done.get("own") or done["wafer"])
    if b is None:
        ws.delete_alignment(done["tem_id"], done["csv"], done["group"]["key"], wafer=own,
                            carearea=done["carearea"])
    else:
        ws.save_alignment(done["tem_id"], done["csv"], done["group"]["key"], b["spec"], score=b["score"],
                          source=b["source"] if b["source"] in ("auto", "user") else "user", wafer=own,
                          carearea=done["carearea"], feature=b["feature"], **where_kw(b.get("where")))
    return wafer_label(*done["wafer"])


def _assign_tem_wafer_job(ctx: Any, ws: Any, tem_cache: Any, tem_id: int, lot: str, wafer: str) -> int:
    """Assign this TEM file to a wafer: every TEM value without a lot and wafer takes the given one."""
    t = ws.tem_values(int(tem_id)).copy()
    empty = (t["LOTID"].astype(str) == "") & (t["WAFERID"].astype(str) == "")
    t.loc[empty, "LOTID"] = str(lot)
    t.loc[empty, "WAFERID"] = str(wafer)
    ws.replace_tem_values(int(tem_id), t)
    tem_cache.drop(int(tem_id))
    return int(empty.sum())


def _csv_choices_job(ctx: Any, ws: Any, tem_id: int) -> Dict[str, Any]:
    """The TEM dataset's name and every registered SEM csv with its path (Assign to csv..., W5-ui-meta-filter)."""
    import os
    names = ws.tem_datasets()
    hit = names.loc[names["id"] == int(tem_id)]
    sem = ws.sem_datasets()
    csvs = [{"id": int(r.id), "name": os.path.basename(str(r.path)), "path": os.path.dirname(str(r.path))}
            for r in sem.itertuples()]      # as the Registry's Files table names them (sem_csv_list)
    return {"tem_id": int(tem_id), "tem_name": str(hit["name"].iloc[0]) if len(hit) else str(tem_id), "csvs": csvs}


def _guess_wafer_job(ctx: Any, ws: Any, tem_id: int) -> Dict[str, Any]:
    names = ws.tem_datasets()
    hit = names.loc[names["id"] == int(tem_id)]
    path = str(hit["path"].iloc[0]) if len(hit) and "path" in hit.columns and hit["path"].iloc[0] else ""
    guess, why = (None, "the TEM dataset has no file") if not path else ws.guess_tem_wafer(path)
    return {"path": path, "guess": guess, "why": why}


# ------------------------------------------------------------------------------------ the tab

class Tab(TabBase):
    name = "alignment"
    title = "Alignment"

    def __init__(self, app: Any, frame: Any) -> None:
        super(Tab, self).__init__(app, frame)
        self.prep = None            # type: Any
        self.result = None          # type: Optional[Dict[str, Any]]
        self.preview = None         # type: Optional[Dict[str, Any]]
        self.sel = 0
        self.message = ""
        self.fit_text = ""
        self.notice = None          # type: Optional[Dict[str, Any]]
        self.layout_note = ""       # E-408: the collection's layouts note when it stopped the search
        self.dismissed = set()      # type: set
        s = app.settings
        self.scope = s.get("alignment.scope")        # None: decided from the number of TEM dies
        self.opts = {"pool": bool(s.get("alignment.pool") or False),
                     "tolerance": s.get("alignment.tolerance") or "auto",
                     "min_pairs": int(s.get("alignment.min_pairs") or 3),
                     "slope": s.get("alignment.slope") or "Any", "series": "Auto"}
        self.charts_ready = False
        self.found_note = ""
        self.best_note = ""

    # ------------------------------------------------------------------ building

    def build_content(self) -> None:
        f = self.frame
        P = theme.px
        # the charts' column keeps a minimum: at 1280x775 the Feature card's title line (Main feature,
        # Suggest, Options) took the width and left "3 Positions" 80 px and "Too small" (walk, W3-ui-flow);
        # the title line is shorter now (Options went to the Candidates card) and the candidates give way
        # D-55: one uniform group, so the split of the width follows the weights, never what the cards ask (the
        # amber notice's words made the Candidates 55 px wider at 2048 and the charts beside them narrower)
        f.columnconfigure(1, weight=3, minsize=P(150), uniform="align")
        # 380, not 450: at 1280x775 the charts' column had 240 px and the positions diagram read "Too small"
        # (walk1 of W3-ui-experiments); the candidates' first five columns still show, the rest scroll
        f.columnconfigure(2, weight=2, minsize=P(380), uniform="align")
        # both rows share the height: at 1280x775 (125 %) a 270 px minimum for the top row left the
        # feature list no room at all (walk, W3-ui-cloak)
        # with the status card above (D-25) the feature list needs the larger share (1280x775 walk)
        # the lower row (feature list, fit) has the larger need: at 1280x775 the fit was "Too small" under its
        # title and caption while the die map above had room to spare (walk, W3-ui-flow)
        f.rowconfigure(1, weight=1, minsize=P(130))
        f.rowconfigure(2, weight=3, minsize=P(190))
        # 1 Die
        # every section is a Card (D-24), CARD_GAP apart
        g = card_gap()
        self.cards = {}     # type: Dict[str, Card]
        # Alignment status (D-25): one row per wafer; alignment comes before training, at both levels
        stc = self.cards["status"] = Card(f, "Alignment status")
        stc.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, g))
        f.rowconfigure(0, weight=0)
        # D-55: the head line takes the room the title and the buttons leave, one line on a short tab and two on a
        # tall one whatever it says, cut after a whole word (the whole in the tooltip); it ran off the right edge at
        # 1280 (W3-ui-tabs-c) and wrapped to as many lines as the data had at 2048
        self.status_head = CutLabel(stc.head, text="", style="CardMuted.TLabel")
        self.status_head.pack(side="left", fill="x", expand=True, padx=(P(10), 0))
        stc.head.bind("<Configure>", lambda e: self._wrap_status_head(e.width), add="+")
        self.align_all_btn = stc.add_action("Align all", lambda: self.act_align_all())
        self.assign_btn = stc.add_action("Assign this TEM file to a wafer...", lambda: self.act_assign_tem_wafer())
        self.assign_btn.pack_forget()
        # on a short window the wafer table folds away by itself (the 1280x775 walk left the die map and
        # the fit "Too small" under it); the button opens or folds it for good
        self.status_open = None     # type: Optional[bool]
        self.wafers_btn = stc.add_action("Show wafers", lambda: self.act_show_wafers(not self._status_shown()))
        # a wafer marked "check" gets its fix in one step: its own best, stored for that wafer (W3-ui-models)
        self.own_btn = stc.add_action("Use own best", lambda: self.act_use_own_best())
        self.own_btn.pack_forget()
        self._own_queue = []        # type: List[Any]   wafers whose own best is still to search
        self._own_done = None       # type: Optional[Dict[str, Any]]   the last "Use own best", for Undo
        sb = stc.body
        sb.columnconfigure(0, weight=1)
        scols = [Column("Wafer", width=P(110)), Column("csv", width=P(120)), Column("TEM dies", width=P(72), anchor="e"),
                 Column("Matched", width=P(64), anchor="e"), Column("DIE level", width=P(130)),
                 # the scores before the alignment's long place label (E-149): at 1280 they were off the
                 # right edge behind "Row at y 2.95, forward, first TEM structure at x 1.4" (walk4)
                 # "R2 wafer": the alignment this wafer resolves to, on this wafer's dies only (die means
                 # removed); the In use line and the Candidates say "pooled" (all searched dies at once)
                 Column("R2 wafer", width=P(70), anchor="e"), Column("", width=P(44)), Column("Own best", width=P(200)),
                 Column("STR level", width=P(250), minwidth=P(250))]
        # D-55: the widths are set here, not from the rows (fit_columns on every fill moved DIE level from 374 to
        # 477 px between one csv and the collection); STR level, the last, takes the width the others leave
        host = self.status_host = ttk.Frame(sb, height=P(92))          # four rows
        host.grid(row=0, column=0, sticky="ew")
        host.grid_propagate(False)
        host.columnconfigure(0, weight=1)
        host.rowconfigure(0, weight=1)
        self.status_table = VirtualTable(host, scols, jobs=self.app.jobs, show_filter=False, selectmode="browse",
                                         on_select=self._status_clicked, empty_text="No TEM dataset",
                                         job_name="Alignment status")
        self.status_table.grid(row=0, column=0, sticky="nsew")
        self.status_table.keep_filled("STR level")
        self.pooled_frame = ttk.Frame(sb)
        self.pooled_label = ttk.Label(self.pooled_frame, text="")
        self.pooled_label.grid(row=0, column=0, sticky="w")
        self.pooled_btn = ttk.Button(self.pooled_frame, text="Use it for the project", width=-4,
                                     command=lambda: self.act_use_pooled())
        self.pooled_btn.grid(row=0, column=1, padx=(P(6), 0))
        self.over_note = ttk.Label(sb, text="The charts are folded while the wafers show on this short window: "
                                            "pick a wafer, or Hide wafers.", style="Muted.TLabel")
        self.over_note.grid(row=2, column=0, sticky="w", pady=(P(4), 0))
        self.over_note.grid_remove()
        self.status_data = None     # type: Optional[Dict[str, Any]]
        self.status_rows = []       # type: List[Dict[str, Any]]
        f.bind("<Configure>", lambda e: (self._fit_status(), self._fit_opts(), self._fit_fold(), self._fit_titles()),
               add="+")
        dc = self.cards["die"] = Card(f, "1 Die")
        dc.grid(row=1, column=0, sticky="nsew", padx=(0, g), pady=(0, g))
        dc.bind("<Configure>", lambda e: self._fit_titles(), add="+")
        d = dc.body
        d.columnconfigure(0, weight=1)
        d.rowconfigure(0, weight=1)          # the die map grows with the pane
        self.map_host = ttk.Frame(d, width=P(230), height=P(100))
        self.map_host.grid(row=0, column=0, sticky="nsew")
        self.map_host.grid_propagate(False)
        self.die_var = tk.StringVar()
        self.die_combo = ttk.Combobox(d, textvariable=self.die_var, state="readonly", width=28)
        self.die_combo.grid(row=1, column=0, sticky="ew", pady=(P(4), 0))
        self.die_combo.bind("<<ComboboxSelected>>", lambda e: self._die_combo())
        self.scope_var = tk.StringVar(value=self.scope or SCOPES[1])
        # both scopes on the card's title line: the die map keeps the height (1280x775 walk: on a line of
        # their own under the die box the map read "Too small" while the pooled line showed, W3-ui-flow)
        sc = ttk.Frame(dc.head, style="CardBody.TFrame")
        sc.pack(side="left", padx=(P(12), 0))
        for i, s in enumerate(SCOPES):
            ttk.Radiobutton(sc, text=s, value=s, variable=self.scope_var,
                            command=lambda: self.act_set_scope(self.scope_var.get())).grid(
                row=0, column=i, sticky="w", padx=(0, P(8)))
        # 2 Feature
        fc = self.cards["feature"] = Card(f, "2 Feature")
        fc.grid(row=2, column=0, sticky="nsew", padx=(0, g))
        fe = fc.body
        fe.columnconfigure(0, weight=1)
        fe.rowconfigure(1, weight=1)
        # D-32: the main feature, the one that measures what TEM measures; stored per TEM dataset and
        # care area; every automatic search and Align all use it
        # on the card's title line: at 1280x775 a row of its own left the feature list its header only
        mf = ttk.Frame(fc.head, style="CardBody.TFrame")
        mf.pack(side="left", padx=(P(12), 0))
        ttk.Label(mf, text="Main feature", style="CardMuted.TLabel").grid(row=0, column=0, sticky="w",
                                                                         padx=(0, P(6)))
        self.main_var = tk.StringVar()
        self.main_combo = ttk.Combobox(mf, textvariable=self.main_var, state="readonly", width=13)
        self.main_combo.grid(row=0, column=1, sticky="ew")
        self.main_combo.bind("<<ComboboxSelected>>", lambda e: self.act_set_main_feature(self.main_var.get()))
        self.suggest_btn = ttk.Button(mf, text="Suggest", style="Small.TButton", width=-4,
                                      command=lambda: self.act_suggest())
        self.suggest_btn.grid(row=0, column=2, sticky="w", padx=(P(4), 0))
        self.main_note = ttk.Label(fe, text="", style="CardMuted.TLabel", wraplength=P(330), justify="left")
        self.main_feature = None    # type: Optional[str]
        self._main_known = False    # the stored main feature has been read for this context
        self._picked = None         # type: Optional[str]   a feature the user clicked for a look
        # Suggest (D-32): the first five with their R2 and margin; a click makes one the main feature
        self.suggest_frame = ttk.Frame(fe)
        self.suggest_frame.columnconfigure(0, weight=1)
        self.suggestions = []       # type: List[Dict[str, Any]]
        self.suggest_buttons = []   # type: List[Any]
        self.flist = SearchList(fe, checkable=False, height=3, on_current=self._feature_clicked,
                                extra_title="Location group", extra_width=118, extra_tip=self._group_tip, hscroll=True)
        self.flist.grid(row=1, column=0, sticky="nsew")
        self.opt_vars = {}          # type: Dict[str, Any]
        # 4 Candidates is built first so that the search options (what the candidates come from) sit in
        # its card; they fold away on a short window (1280x775: the feature list was down to its header)
        cc = self.cards["candidates"] = Card(f, "4 Candidates")
        self.opts_open = None       # type: Optional[bool]
        self.opts_btn = cc.add_action("Search options", lambda: self.act_show_options(not self._opts_shown()))
        self.opts_frame = of = ttk.Frame(cc.body)
        # under the candidates table (row 2): at the card's foot it was cut off at 2048x1100 (walk)
        of.grid(row=2, column=0, sticky="w", pady=(P(6), 0))
        pv = tk.BooleanVar(value=self.opts["pool"])
        ttk.Checkbutton(of, text="Pool over group", variable=pv,
                        command=lambda: self.act_set_option(pool=pv.get())).grid(row=0, column=0, sticky="w")
        self.opt_vars["pool"] = pv
        opts = ttk.Frame(of)          # two options per line: the pane stays short on a small window
        opts.grid(row=1, column=0, sticky="w")
        for r, (key, label, widget) in enumerate((("tolerance", "Tolerance", "entry"),
                                                  ("min_pairs", "Min pairs", "spin"),
                                                  ("slope", "Slope", list(SLOPES)),
                                                  ("series", "Series", ["Auto"]))):
            ttk.Label(opts, text=label).grid(row=r // 2, column=2 * (r % 2), sticky="w",
                                             padx=(P(10) if r % 2 else 0, P(4)))
            var = tk.StringVar(value=str(self.opts[key]))
            if widget == "entry":
                w = ttk.Entry(opts, textvariable=var, width=6)
                w.bind("<Return>", lambda e, k=key, v=var: self.act_set_option(**{k: v.get()}))
                w.bind("<FocusOut>", lambda e, k=key, v=var: self.act_set_option(**{k: v.get()}))
            elif widget == "spin":
                w = ttk.Spinbox(opts, from_=3, to=50, textvariable=var, width=4,
                                command=lambda k=key, v=var: self.act_set_option(**{k: v.get()}))
            else:
                w = ttk.Combobox(opts, textvariable=var, values=widget, state="readonly", width=8)
                w.bind("<<ComboboxSelected>>", lambda e, k=key, v=var: self.act_set_option(**{k: v.get()}))
            w.grid(row=r // 2, column=2 * (r % 2) + 1, sticky="w", pady=1)
            self.opt_vars[key] = var
            if key == "series":
                self.series_combo = w
        # 3 Positions and 5 Fit
        # the die is the diagram's title, the rest a wrapping caption under it: in the frame's label it
        # ran into "4 Candidates", and as one chart title it was cut at 1280x775 (walk, W3-ui-cloak)
        self.positions_text = ""
        pc = self.cards["positions"] = Card(f, "3 Positions")
        pc.grid(row=1, column=1, sticky="nsew", pady=(0, g))
        self.pos_frame = pc.body
        self.pos_frame.columnconfigure(0, weight=1)
        self.pos_frame.rowconfigure(0, weight=1)
        self.pos_caption = self._caption(self.pos_frame)
        tc = self.cards["fit"] = Card(f, "5 Fit")
        tc.grid(row=2, column=1, sticky="nsew")
        self.fit_frame = tc.body
        self.fit_frame.columnconfigure(0, weight=1)
        self.fit_frame.rowconfigure(0, weight=1)
        self.fit_caption = self._caption(self.fit_frame)
        # W7-ui-layout-rest: on a short tab the two are pages of one place (CHARTS_FOLD_HEIGHT); each card's head
        # then has the button to the other
        self.chart_page = "positions"
        self._fold_key = None       # type: Optional[Tuple[bool, str]]
        self.to_fit_btn = pc.add_action("Show fit", lambda: self.act_show_chart("fit"))
        self.to_pos_btn = tc.add_action("Show positions", lambda: self.act_show_chart("positions"))
        self.to_fit_btn.pack_forget()
        self.to_pos_btn.pack_forget()
        # 4 Candidates
        cc.grid(row=1, column=2, rowspan=2, sticky="nsew", padx=(g, 0))
        c = cc.body
        c.columnconfigure(0, weight=1)
        # with the options open the table gives way first; D-55: under the notice's slot it keeps a header and two rows
        c.rowconfigure(0, weight=1, minsize=P(80))
        # W3-ui-tabs-f: headers in words, each with a tooltip that says what its number answers
        cols = [Column("Series", width=P(56), tip=CAND_TIPS["Series"]),
                Column("Dir", width=P(34), tip=CAND_TIPS["Dir"]),
                Column("Off",width=P(34), anchor="e", tip=CAND_TIPS["Off"]),
                Column("Pairs", width=P(44), anchor="e", tip=CAND_TIPS["Pairs"]),
                Column("R2 pooled", "Match", width=P(64), anchor="e", tip=CAND_TIPS["R2 pooled"]),
                Column("Chance", "Random", width=P(56), anchor="e", tip=CAND_TIPS["Chance"]),
                Column("R2 raw", "Raw", width=P(56), anchor="e", tip=CAND_TIPS["R2 raw"]),
                Column("Slope", width=P(60), anchor="e", tip=CAND_TIPS["Slope"]), Column("Use", width=P(48))]
        self.table = VirtualTable(c, cols, jobs=self.app.jobs, show_filter=False, selectmode="browse",
                                  on_select=self._candidate_clicked, empty_text="No candidate", job_name="Candidates")
        self.table.grid(row=0, column=0, sticky="nsew")
        self.table.fit_headers()     # D-55: the build's widths, at least the titles' ("Pai..." at 1280 without it)
        # D-55 (W7-ui-layout-stable): the notice has a slot of its own from the start, two lines and one row of
        # buttons high; its words are cut to two lines (the whole in the tooltip). Gridded between the table and
        # the rows under it only when it said something, it pushed "Dies that disagree" and the message out of the
        # card at 1280 (walk3 1280 06-alignment-mark) and took 3 rows of the table at 2048.
        import tkinter.font as tkfont
        probe = ttk.Button(c, text="Search again", style="Small.TButton")
        slot_h = 2 * tkfont.nametofont("TkDefaultFont").metrics("linespace") + probe.winfo_reqheight() + 2 * P(4) + P(2)
        probe.destroy()
        self.notice_slot = ttk.Frame(c, height=slot_h)
        self.notice_slot.grid(row=1, column=0, sticky="ew", pady=(P(6), 0))
        self.notice_slot.grid_propagate(False)
        self.notice_slot.columnconfigure(0, weight=1)
        self.notice_slot.rowconfigure(0, weight=1)
        # a child of the card's body: gridded in the slot on a tall tab, placed over the card's foot on a short one
        self.notice_frame = tk.Frame(c, background=AMBER, padx=P(6), pady=P(4))
        self.notice_frame.columnconfigure(3, weight=1)
        self.notice_label = CutLabel(self.notice_frame, text="", lines=2, background=AMBER)
        self.notice_label.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.notice_buttons = []    # type: List[ttk.Button]
        use = ttk.Frame(c)
        use.grid(row=3, column=0, sticky="ew", pady=(P(6), 0))
        self.use_btn = ttk.Button(use, text="Use this alignment", style="Accent.TButton",
                                  command=lambda: self.act_use_alignment())
        self.use_btn.grid(row=0, column=0, sticky="w")
        self.use_scope = tk.StringVar(value=USE_SCOPES[0])
        ttk.Combobox(use, textvariable=self.use_scope, values=USE_SCOPES, state="readonly", width=27).grid(
            row=0, column=1, sticky="w", padx=(P(6), 0))
        self.applies = CutLabel(c, text="", style="Muted.TLabel")
        self.applies.grid(row=4, column=0, sticky="ew")
        # D-55: the undetermined dies' count beside the list's heading, not on a line of its own (at 1280 the card was
        # 12 px short of the message's second line)
        dh = ttk.Frame(c)
        dh.grid(row=5, column=0, sticky="ew", pady=(P(6), 0))
        dh.columnconfigure(1, weight=1)
        ttk.Label(dh, text="Dies that disagree").grid(row=0, column=0, sticky="w")
        col = theme.COLORS
        # two lines (it scrolls): with three the grid line under it was cut at 1280x775 (walk, W3-ui-flow)
        self.dis_list = tk.Listbox(c, height=2, activestyle="none", borderwidth=0, relief="flat",
                                   highlightthickness=1, highlightbackground=col["border"],
                                   highlightcolor=col["border"], background=col["panel"], foreground=col["text"],
                                   selectbackground=col["select"], selectforeground=col["select_text"])
        self.dis_list.grid(row=6, column=0, sticky="ew")
        self.dis_list.bind("<<ListboxSelect>>", lambda e: self._dis_clicked())
        # D-55: one line and two lines of their own, empty or not (the whole words in the tooltip)
        self.und_label = CutLabel(dh, text="", style="Muted.TLabel")
        self.und_label.grid(row=0, column=1, sticky="ew", padx=(P(8), 0))
        self.msg_label = CutLabel(c, text="", lines=2)
        self.msg_label.grid(row=8, column=0, sticky="ew", pady=(P(4), 0))
        # bottom line: the stored alignment, a card without a title line (the 1280x775 window is short)
        sc = self.cards["stored"] = Card(f, "")
        sc.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(g, 0))
        bl = sc.body
        bl.columnconfigure(0, weight=1)
        # the line wraps in the room the buttons leave: with the place in the die and this grid's numbers
        # beside it (E-149) it ran under the toast at 1280x775 (walk1 of W3-ui-models); D-55: on two lines kept
        # from the start (it took one or two with the data and the cards above it moved 11 px), cut after them
        self.in_use_label = CutLabel(bl, text="", lines=2)
        self.in_use_label.grid(row=0, column=0, sticky="ew")
        self.realign_btn = ttk.Button(bl, text="Re-align this csv", command=lambda: self.act_realign_csv())
        self.back_btn = ttk.Button(bl, text="Back to the project's alignment", command=lambda: self.act_back_to_project())
        self.realign_btn.grid(row=0, column=1, padx=P(6))
        # D-55: the column holds the wider of the two, so the In use line keeps its width when they swap
        bl.columnconfigure(1, minsize=max(self.realign_btn.winfo_reqwidth(), self.back_btn.winfo_reqwidth()) + 2 * P(6))
        self.back_btn.grid(row=0, column=1, padx=P(6))
        self.back_btn.grid_remove()
        ttk.Button(bl, text="Align all groups", command=lambda: self.act_align_all_groups()).grid(row=0, column=2)
        self.groups_label = CutLabel(bl, text="", style="Muted.TLabel")
        self.groups_label.grid(row=1, column=0, columnspan=3, sticky="ew")
        from semlab.ui.widgets.tooltip import Tooltip
        self.grid_tip = ""
        # the cut labels' own tooltips say their whole words, then what this tab adds
        self.in_use_label.tip.text_of = lambda w=None: "\n".join(
            s for s in (self.in_use_label.whole_text if self.in_use_label.is_cut() else "",
                        IN_USE_TIP if "match " in self.in_use_label.whole_text else "",
                        self.groups_label.whole_text) if s) or None
        self.msg_label.tip.text_of = lambda w=None: "\n".join(
            s for s in (self.msg_label.whole_text if self.msg_label.is_cut() else "", self.grid_tip) if s) or None
        self._tips = []             # type: List[Any]   the status head's tooltip is its CutLabel's
        self.empty_btn = ttk.Button(bl, text="Go to Registry", command=lambda: self.app.select_tab("registry"))
        self.subscribe("datasets", lambda **kw: self.tracker.changed(frozenset(["*"])))
        self.subscribe("project", lambda **kw: self.tracker.changed(frozenset(["*"])))
        self.app.when_ready(self._build_charts)

    def _build_charts(self) -> None:
        from semlab.plot import DieMap, ScatterChart, WaferMap
        self.wmap = WaferMap(self.map_host)
        self.wmap.place(relwidth=1.0, relheight=1.0)
        self.wmap.set_empty_message("No TEM")
        self.wmap.on_select(self._map_picked)
        self.diagram = DieMap(self.pos_frame)
        self.diagram.grid(row=0, column=0, sticky="nsew")
        self.diagram.set_empty_message("Pick a die with TEM")
        self.fit = ScatterChart(self.fit_frame)
        self.fit.grid(row=0, column=0, sticky="nsew")
        self.fit.set_empty_message("Select a candidate")
        self.fit.set_axis_labels("TEM", "SEM")
        for c in (self.wmap, self.diagram, self.fit):       # each chart's title follows its own height
            c.bind("<Configure>", self._fit_titles, add="+")
        self.charts_ready = True
        if self.visible:
            self.refresh(frozenset(["*"]))
        else:
            self.tracker.changed(frozenset(["*"]))

    # ------------------------------------------------------------------ refreshing

    def refresh(self, changed: Any) -> None:
        if not self.charts_ready:
            return
        st = self.app.state
        if st.sem_dataset is None:
            self.rows_some()
            self._empty("Pick a SEM dataset above")
            return
        want = self._table_for()
        if self.prep is None and self.no_rows_text() and getattr(self, "_prep_for", None) == want \
                and "*" not in changed:
            return                      # D-48: the condition keeps no row; said until it changes
        if self.prep is None or getattr(self, "_prep_for", None) != want or "*" in changed:
            # W3-ui-align-large: a collection is read as its facts and the dies with TEM (no stack), unless a
            # tolerance is typed (the facts hold the automatic grid only)
            self.rows_some()
            self.app.prepared(lambda p, w=want: (setattr(self, "_prep_for", w), self._prepared(p)),
                              key=self.key("table"), alignment=True, tolerance=want[3],
                              on_error=lambda exc, t, w=want: self._prepare_failed(exc, w))
            return
        if "tem_dataset" in changed or "alignment" in changed:
            self._read_main()          # the main feature and the status belong to the TEM dataset
        self.schedule_search()

    def _table_for(self) -> Tuple[Any, ...]:
        """What the tab's table is read for: (SEM, care area, TEM dataset, a typed tolerance, the scope's Rows
        condition, D-48). On a single csv the TEM dataset and the tolerance do not change the table (every row
        is read)."""
        st = self.app.state
        coll = is_collection(st.sem_dataset)
        return (st.sem_dataset, st.carearea, st.tem_dataset if coll else None,
                bool(coll and self._tolerance() is not None), scope_key(self.app))

    def no_rows_host(self) -> Any:
        """D-48: the "no row" note sits in the 3 Positions card (blank in that state); over the middle of the tab it
        covered the Candidates card's left edge and its empty text at 1280 (W6-ui-after-scope)."""
        return self.cards["positions"].body

    def _prepare_failed(self, exc: BaseException, want: Any) -> None:
        """D-48: the scope's Rows condition keeps no row: the tab's empty state says so with "Change rows...";
        any other failure as before."""
        self._prep_for = want
        self.prep = None
        if self.rows_none(exc):
            # never the rows of another condition (D11): the feature list and the status card go too
            self.flist.set_items([], keep_state=True)
            self.status_data = None
            self.status_rows = []
            self.status_table.set_rows([])
            self.status_table.set_empty_text("No row kept")
            self.status_head.configure(text="")
            self._empty(str(exc))
            if self.charts_ready:
                # the note sits over the Positions chart: no half-covered words under it
                self.diagram.show_message("")
            return
        self._empty("Cannot load the dataset: %s" % exc)

    def _prepared(self, prep: Any) -> None:
        self.rows_some()
        self.prep = prep
        g = prep.group_of
        cur = self.app.state.feature
        group = g.get(cur)
        self._fill_flist()
        self.main_combo.configure(values=list(prep.features))
        if cur not in prep.features and prep.groups:
            self._auto_feature = prep.groups[0].features[0]
            self.app.state.set(feature=self._auto_feature)
        self.flist.set_current(self.app.state.feature)
        self._read_main()
        self.schedule_search()

    def _group_tip(self, feature: str) -> Optional[str]:
        if self.prep is None:
            return None
        g = self.prep.group_of.get(feature)
        if g is None:
            return "%s: one value per die" % feature
        lab = None
        for x in (self.result or {}).get("groups", []):
            if x["name"] == g.name:
                lab = "" if x["label"] == "none" else "%s, %s" % (x["label"], x["origin"])
        return group_tip(g, self.prep, lab)

    def _fill_flist(self) -> None:
        """The feature list: a star for the current feature's group, the group in words (D-31), and
        "TEM" beside the main feature (D-32)."""
        prep = self.prep
        if prep is None:
            return
        g = prep.group_of
        group = g.get(self.app.state.feature)
        labels = (self.result or {}).get("labels")      # D-31 words from label_groups, once a search said them
        self.flist.set_items([(f, ("* " if group is not None and g.get(f) is group else "  ") + f
                               + ("   TEM" if f == self.main_feature else ""),
                               group_words(g[f], prep, labels) if f in g else "one value per die")
                              for f in prep.features], keep_state=True)

    # ------------------------------------------------------------------ main feature (D-32)

    def _read_main(self) -> None:
        st = self.app.state
        self._main_known = False
        if self.prep is None or st.tem_dataset is None or self.app.ws is None:
            self._main_in(None)
            return
        # D-43: the stored series choice comes with the main feature (both of the TEM dataset and care area)
        self.submit(main_and_series_job, self.app.ws, st.tem_dataset, self.prep.area, name="Reading the main feature",
                    view="main", on_done=lambda r: (self._series_in(r[1]), self._main_in(r[0])))

    def _series_in(self, only: Any) -> None:
        """The stored Series (D-43) shown in its box; every search of the tab passes it."""
        self.series_stored = only
        lab = series_label(only)
        self.opts["series"] = lab
        var = self.opt_vars.get("series")
        if var is not None and var.get() != lab:
            var.set(lab)

    def _main_in(self, feature: Optional[str]) -> None:
        self.main_feature = feature
        self._main_known = True
        self.main_var.set(feature or "")
        self._fill_flist()
        st = self.app.state
        if feature is None:
            self.main_note.configure(text=MAIN_ASK if st.tem_dataset is not None else "")
            if st.tem_dataset is not None:
                self.main_note.grid(row=4, column=0, sticky="w")
            else:
                self.main_note.grid_remove()
        else:
            self.main_note.grid_remove()
            # the search starts on the main feature unless the user picked another one
            if self.prep is not None and feature in self.prep.features and st.feature != self._picked:
                self._auto_feature = feature
                self.flist.set_current(feature)
                if st.feature != feature:
                    self.app.state.set(feature=feature)
        self._refresh_status()
        self.schedule_search()

    def act_set_main_feature(self, feature: Optional[str]) -> bool:
        """The Main feature box: stored for the TEM dataset and care area at hand (D-32)."""
        st = self.app.state
        if self.prep is None or st.tem_dataset is None or (feature and feature not in self.prep.features):
            return False
        self._picked = None             # the main feature leads again
        self.submit(_main_feature_job, self.app.ws, st.tem_dataset, self.prep.area, feature or None,
                    name="Storing the main feature", view="main_store",
                    on_done=lambda f: (self.status("Main feature of this TEM dataset in %s: %s" % (
                        carearea_text(self.prep.area), f or "none"), "ok"), self._hide_suggestions(), self._main_in(f),
                        self.app.bus.publish("main_feature", feature=f)),
                    on_error=lambda exc, t: self.status("Not stored: %s" % exc, "error"))
        return True

    def act_suggest(self) -> bool:
        """Suggest (D-32): rank the features of the care area as the main feature (a thread job over the
        dies with TEM); the first five are listed with their R2 and margin over chance; the user picks."""
        st = self.app.state
        if self.prep is None or st.tem_dataset is None or self.app.ws is None:
            return False
        self.suggest_btn.state(["disabled"])
        self.submit(_suggest_job, self.app.ws, self.app.tem_cache, self.prep, st.tem_dataset,
                    name="Suggesting the main feature", view="suggest", on_done=self._suggested,
                    on_error=lambda exc, t: (self.suggest_btn.state(["!disabled"]),
                                             self.status("No suggestion: %s" % exc, "error")))
        return True

    def _suggested(self, rows: List[Dict[str, Any]]) -> None:
        self.suggest_btn.state(["!disabled"])
        self._hide_suggestions()
        self.suggestions = rows
        P = theme.px
        sf = self.suggest_frame
        # one line of head and one short button each: all five in view at 1280x775 (walk: with the long
        # text the fifth was cut; two a line made the column wider than the window, W3-ui-flow)
        head = ttk.Label(sf, text="R2 (margin over chance), best first; click one:" if rows
                         else "No feature of this care area finds an alignment.",
                         style="CardMuted.TLabel", justify="left", wraplength=P(290))
        head.grid(row=0, column=0, sticky="w")
        self.suggest_buttons.append(head)
        for i, s in enumerate(rows):
            b = ttk.Button(sf, text=suggest_text(s), style="Small.TButton",
                           command=lambda f=s["feature"]: self.act_set_main_feature(f))
            b.grid(row=1 + i, column=0, sticky="w")
            if not s["ok"]:
                b.state(["disabled"])
            self.suggest_buttons.append(b)
        close = ttk.Button(sf, text="Close", style="Small.TButton", width=-4, command=self._hide_suggestions)
        close.grid(row=1, column=1, sticky="ne")      # beside the first: the head line keeps a label's height
        self.suggest_buttons.append(close)
        self.cards["feature"].paint(sf)
        # the suggestions take the feature list's place until one is picked or Close: under the list at
        # 1280x775 the fourth and fifth were cut off (walk, W3-ui-flow)
        self.flist.grid_remove()
        self.main_note.grid_remove()
        sf.grid(row=0, column=0, rowspan=2, sticky="new", pady=(0, P(4)))

    def _hide_suggestions(self) -> None:
        for w in self.suggest_buttons:
            w.destroy()
        self.suggest_buttons = []
        self.suggest_frame.grid_remove()
        self.flist.grid()
        if self.main_feature is None and self._main_known and self.app.state.tem_dataset is not None:
            self.main_note.grid()

    def act_choose_suggestion(self, index: int) -> bool:
        """A click on the index-th suggestion."""
        if not 0 <= index < len(self.suggestions) or not self.suggestions[index]["ok"]:
            return False
        return self.act_set_main_feature(self.suggestions[index]["feature"])

    # ------------------------------------------------------------------ the search options fold (1280)

    def _opts_shown(self) -> bool:
        if self.opts_open is not None:
            return self.opts_open
        return self.frame.winfo_height() >= theme.px(OPTS_OPEN_HEIGHT)

    def _fit_opts(self) -> None:
        shown = self._opts_shown()
        self.opts_btn.configure(text="Hide search options" if shown else "Search options")
        if shown == bool(self.opts_frame.winfo_manager()):
            return
        if shown:
            self.opts_frame.grid()
        else:
            self.opts_frame.grid_remove()

    def act_show_options(self, show: bool) -> None:
        """The search options (pool, tolerance, min pairs, slope, series): shown or folded away."""
        self.opts_open = bool(show)
        self._fit_opts()

    # ------------------------------------------------------------------ the charts' fold (short size class)

    def _charts_fold(self) -> bool:
        """The short size class (CHARTS_FOLD_HEIGHT): from the tab's height alone."""
        h = int(self.frame.winfo_height())
        return 1 < h < theme.px(CHARTS_FOLD_HEIGHT)

    def charts_paged(self) -> bool:
        """Whether "3 Positions" and "5 Fit" are pages of one place now (one of them shown: `chart_page`)."""
        return bool(self._fold_key and self._fold_key[0])

    def _fit_fold(self, force: bool = False) -> None:
        if "fit" not in self.cards or getattr(self, "_charts_folded", False):
            return                          # not built yet, or the wafer table stands over every chart
        fold = self._charts_fold()
        key = (fold, self.chart_page)
        if key == self._fold_key and not force:
            return
        was = self._fold_key
        self._fold_key = key
        pc, tc = self.cards["positions"], self.cards["fit"]
        g = card_gap()
        if fold:
            pc.grid(row=1, column=1, rowspan=2, sticky="nsew", pady=0)
            tc.grid(row=1, column=1, rowspan=2, sticky="nsew", pady=0)
            (tc if self.chart_page == "positions" else pc).grid_remove()
            self.to_fit_btn.pack(side="left", padx=(theme.px(4), 0))
            self.to_pos_btn.pack(side="left", padx=(theme.px(4), 0))
            self.notice_slot.grid_remove()
            self.dis_list.configure(height=1)       # it scrolls; the line goes to the candidates (5 rows at 100 %)
        else:
            pc.grid(row=1, column=1, rowspan=1, sticky="nsew", pady=(0, g))
            tc.grid(row=2, column=1, rowspan=1, sticky="nsew", pady=0)
            self.to_fit_btn.pack_forget()
            self.to_pos_btn.pack_forget()
            self.notice_slot.grid()
            self.dis_list.configure(height=2)
        if (was is None or was[0] != fold) and getattr(self, "notice", None) is not None:
            self._place_notice()

    def act_show_chart(self, page: str) -> bool:
        """On a short tab: "positions" or "fit" in the place the two share (a tall tab shows both; it is kept for
        when the tab gets short)."""
        if page not in CHART_PAGES:
            return False
        self.chart_page = page
        self._fit_fold()
        return True

    # ------------------------------------------------------------------ alignment status (D-25)

    def _refresh_status(self, own_best: bool = False) -> None:
        """The status is not urgent: it waits until the search and its drawing are done (a thread job of
        pandas beside a chart's redraw made the redraw wait for the GIL: 145 ms against 70 ms)."""
        if own_best:
            self._submit_status(True)
            return
        self._status_wanted = True
        self.debounce("status", STATUS_DELAY_MS, self._status_when_quiet)

    def _status_when_quiet(self) -> None:
        if not getattr(self, "_status_wanted", False):
            return
        busy = [h for h in self.app.jobs.active_jobs() if getattr(h, "name", "") in BUSY_JOBS]
        if busy:
            self.debounce("status", STATUS_DELAY_MS, self._status_when_quiet)
            return
        self._status_wanted = False
        self._submit_status(False)

    def _submit_status(self, own_best: bool) -> None:
        st = self.app.state
        if self.prep is None or self.app.ws is None:
            return
        if st.tem_dataset is None:
            self.status_data = None
            self.status_rows = []
            self.status_table.set_rows([])
            self.status_table.set_empty_text("No TEM dataset: create or load TEM data in Registry.")
            self.status_head.configure(text="")
            return
        self.status_table.set_empty_text("Reading the status...")
        self.submit(_status_job, self.app.ws, self.app.tem_cache, self.prep, st.tem_dataset, st.feature,
                    own_best, int(self.opts["min_pairs"]), name="Align all" if own_best else "Alignment status",
                    view="status", on_done=self._status_in,
                    on_error=lambda exc, t: (self.status_table.set_rows([]),
                                             self.status_table.set_empty_text("No status: %s" % exc)))

    def _status_in(self, s: Dict[str, Any]) -> None:
        self.status_data = s
        rows = s["rows"]
        self.status_rows = rows
        self.status_table.set_rows([self._status_row_text(r) for r in rows])
        # D-55: the widths are the build's, STR level takes the room left (keep_filled); fitted to the rows they
        # moved with every fill (walk10's "G1 Row 8, forward, offset +2 (pro..." cut is the fill column's room now)
        self._size_status_host()
        # the wafers of this SEM data with TEM; a TEM wafer no csv here has (by_dataset's W07_LE) is said apart
        # (W6-ui-after-scope: "0 of 7 wafers" on six csv)
        here = [r for r in rows if r["n_tem"] and r["n_matched"] is not None]
        alone = [_tem_wafer_name(r) for r in rows if r["n_tem"] and r["n_matched"] is None]
        n_ready = sum(1 for r in here if r["die_level"] == "ready")
        a = s["anchor"]
        head = "%s   %d of %d wafers with TEM ready at DIE level" % (carearea_text(s["carearea"]), n_ready, len(here))
        if alone:
            head += "   %s in no csv here: %s" % (
                "1 TEM wafer" if len(alone) == 1 else "%d TEM wafers" % len(alone),
                ", ".join(alone[:3]) + (", ..." if len(alone) > 3 else ""))
        if a.get("group"):
            head += "   STR anchor: %s (%s)" % (a["group"], a["feature"])
        if s.get("series"):           # D-43: a missing candidate is never a puzzle
            head += "   series: %s" % s["series"]
        n_check = sum(1 for r in rows if r["check"])
        n_old = sum(1 for r in rows if r.get("old"))
        if n_check:
            head += "   %d to check (under the wafer's chance level%s)" % (
                n_check, ", or made before anchors" if n_old else "")
        fw, main = s.get("found_with") or "", s.get("main")
        self.found_note = ""
        if fw and main and fw != main:          # D-32: the main feature changed since the alignment was found
            self.found_note = "aligned with %s; the main feature is now %s: align again?" % (fw, main)
            head += "   " + self.found_note
        if s["warnings"]:
            head += "   " + s["warnings"][0]
        self.status_head.configure(text=head)
        nameless = any("no lot or wafer" in (r["note"] or "") for r in rows)
        if nameless:
            # W5-ui-meta-filter: under Each csv the file is given a csv (the Registry's Assign to csv dialog)
            text = "Assign this TEM file to a csv..." if self._each_csv() else "Assign this TEM file to a wafer..."
            if str(self.assign_btn.cget("text")) != text:
                self.assign_btn.configure(text=text)
            self.assign_btn.pack(side="left", padx=(theme.px(4), 0))
        else:
            self.assign_btn.pack_forget()
        self._wrap_status_head()
        p = s.get("pooled")
        if p is not None:
            self.pooled_label.configure(text="Pooled best over every wafer with TEM: %s %s (R2 %.2f, chance %.2f, "
                                             "%d pairs)" % (p["group"]["name"], p["label"], p["r2"], p["chance"],
                                                            p["n_pairs"]))
            self.pooled_frame.grid(row=1, column=0, sticky="w", pady=(theme.px(4), 0))
        else:
            self.pooled_frame.grid_remove()
            self._shrink_status_body()
        # the own best of every wafer marked "check" is searched one wafer at a time, when nothing the
        # user waits for is busy (R-53), and fills the Own best column as it comes
        self._own_queue = [tuple(r["wafer"]) for r in rows if r["check"] and r["n_matched"] and r["own_best"] is None
                           and not r["own"]]
        if self._own_queue and s.get("anchor", {}).get("feature"):
            self.debounce("own", STATUS_DELAY_MS, self._own_next)
        self._fit_own_btn()

    def _status_row_text(self, r: Dict[str, Any]) -> List[Any]:
        # W7 (W6's left): a TEM wafer no csv here has is named as the TEM file names it (by_dataset's "W07_LE"),
        # as the head line and the note do; its lot and wafer read LOT01 / W01 there, the name of another wafer
        name = _tem_wafer_name(r) if r["n_matched"] is None and r["n_tem"] else wafer_label(*r["wafer"])
        return [name, csv_label(name=r["source"]) if r["source"] else r["source"], r["n_tem"], "-" if r["n_matched"] is None else r["n_matched"],
                r["die_level"] if r["die_level"] != "not matched" else (r["note"] or "not matched"),
                _fmt(r["r2"], 2), "check" if r["check"] else "", r["own"], r["str_level"]]

    def relabel(self) -> None:
        """D-49: the wafers and csv named again from what the tab holds: the status rows in place (the selection
        stays), the die list, the die map's title and the dies that disagree. No search runs, nothing is read."""
        if self.status_rows and len(self.status_table.rows) == len(self.status_rows):
            src = self.status_table.rows
            for i, r in enumerate(self.status_rows):
                src[i][:] = self._status_row_text(r)
            self.status_table.refresh()
        r = self.result
        if r is None or self.prep is None or "tem_dies" not in r:
            return
        tem_dies = r["tem_dies"]
        self.die_combo.configure(values=[die_label(k) for k in tem_dies])
        die = self.app.state.die
        self._draw_die_map(tem_dies, tuple(die) if die is not None else r.get("die"))
        self.dis_list.delete(0, "end")
        for k in r.get("disagree", []):
            self.dis_list.insert("end", die_label(k))

    def _own_next(self) -> None:
        """Search the next queued wafer's own best (a thread job), when no search or drawing is busy."""
        if not self._own_queue or self.status_data is None or self.prep is None:
            return
        busy = [h for h in self.app.jobs.active_jobs() if getattr(h, "name", "") in BUSY_JOBS + ("Align all",
                                                                                                    "Alignment status")]
        if busy:
            self.debounce("own", STATUS_DELAY_MS, self._own_next)
            return
        w = self._own_queue.pop(0)
        feature = self.status_data["anchor"]["feature"]
        self.submit(_own_best_job, self.app.ws, self.app.tem_cache, self.prep, self.app.state.tem_dataset, feature,
                    w, int(self.opts["min_pairs"]), name="Own best of a wafer", view="own", on_done=self._own_in,
                    on_error=lambda exc, t: self._own_next())

    def _own_in(self, ob: Dict[str, Any]) -> None:
        for i, r in enumerate(self.status_rows):
            if tuple(r["wafer"]) == tuple(ob["wafer"]):
                r["own"], r["own_best"] = ob["text"], ob["best"]
                # D-55: the Own best column has its room (P(200)) from the start; no fit on a fill
                self.status_table.set_rows([self._status_row_text(x) for x in self.status_rows])
                break
        self._fit_own_btn()
        if self._own_queue:
            self._own_next()

    def _own_target(self, index: Optional[int] = None) -> Optional[int]:
        """The status row "Use own best" acts on: `index`, else the selected row, else the first marked
        "check" whose own best is known and not already in use."""
        def ok(i: int) -> bool:
            r = self.status_rows[i]
            ob = r.get("own_best")
            return bool(r["check"] and ob is not None and (ob["spec"] != r.get("spec_here") or r.get("old")))
        if index is not None:
            return index if 0 <= index < len(self.status_rows) and ok(index) else None
        cur = self.status_table.current()
        if cur is not None and cur < len(self.status_rows) and ok(cur):
            return cur
        return next((i for i in range(len(self.status_rows)) if ok(i)), None)

    def _fit_own_btn(self) -> None:
        i = self._own_target()
        if i is None:
            self.own_btn.pack_forget()
            return
        self.own_btn.configure(text="Use own best: %s" % wafer_label(*self.status_rows[i]["wafer"]))
        if not self.own_btn.winfo_manager():
            self.own_btn.pack(side="left", padx=(theme.px(4), 0))
        self._wrap_status_head()

    def act_use_own_best(self, index: Optional[int] = None) -> bool:
        """"Use own best": the wafer's own best alignment stored for that wafer (source user), with Undo in
        the toast. `index`: the status row (default: the selected one, else the first marked "check")."""
        i = self._own_target(index)
        s = self.status_data or {}
        if i is None or s.get("group") is None or self.prep is None:
            return False
        r = self.status_rows[i]
        best, w = r["own_best"], tuple(r["wafer"])
        text = "%s: its own best %s (R2 %.2f) stored for this wafer" % (wafer_label(*w), best["label"], best["r2"])
        self.submit(_use_own_job, self.app.ws, self.prep, self.app.state.tem_dataset, s["group"], w, best,
                    name="Storing the alignment", view="store",
                    on_done=lambda d: self._own_stored(d, text),
                    on_error=lambda exc, t: self.status("Not stored: %s" % exc, "error"))
        return True

    def _own_stored(self, done: Dict[str, Any], text: str) -> None:
        self._own_done = done
        self.status(text, "ok")
        self.app.toast(text, "Undo", lambda: self.act_undo_own_best(), kind="ok")
        self.schedule_search()
        self._refresh_status()

    def act_undo_own_best(self) -> bool:
        """Undo of the last "Use own best": the wafer's alignment as it was."""
        done, self._own_done = self._own_done, None
        if done is None:
            return False
        self.submit(_undo_own_job, self.app.ws, done, name="Storing the alignment", view="store",
                    on_done=lambda w: (self.status("%s: back to the alignment it had" % w, "ok"),
                                       self.schedule_search(), self._refresh_status()),
                    on_error=lambda exc, t: self.status("Not undone: %s" % exc, "error"))
        return True

    def _wrap_status_head(self, width: Optional[int] = None) -> None:
        # a short tab: one line; a second line left the die map and the positions diagram "Too small" at 1280x775
        # (walk1 of W3-ui-experiments). The lines follow the tab's height, never the text (D-55).
        short = self.frame.winfo_height() < theme.px(STATUS_OPEN_HEIGHT)
        self.status_head.set_lines(1 if short else 2)

    def _size_status_host(self) -> None:
        """The wafer table takes the rows it has, up to STATUS_MAX_ROWS (at 2048 it showed two rows and a
        scroll bar with half the card free); on a short window, opened by hand, at most four."""
        t = self.status_table
        # W5-ui-wafer-by walk1: at 1280x775 and 100 % (tab 621 px) seven wafers took the charts' room and the
        # die map and positions read "Too small": more than four rows only on a tab of STATUS_ROWS_HEIGHT
        # D-55 (W7-ui-layout-stable): the height is the window's, not the rows': four rows (they scroll), all eight
        # only when the table stands over the folded charts; it took 2 to 8 rows from the data and at 2048 the
        # charts under it went from 375 to 308 px when the wafers came (walk3 2048 06-alignment-mark)
        n = STATUS_MAX_ROWS if self._status_over_charts() else STATUS_ROWS
        h = t._head_h + n * t.row_h + t.hsb.winfo_reqheight() + theme.px(4)
        if int(self.status_host.cget("height")) != int(h):
            self.status_host.configure(height=int(h))

    def _status_shown(self) -> bool:
        if self.status_open is not None:
            return self.status_open
        return self.frame.winfo_height() >= theme.px(STATUS_OPEN_HEIGHT)

    def _status_over_charts(self) -> bool:
        """On a short tab the wafer table, opened by hand, stands over the five charts instead of
        squeezing them (W3-ui-experiments: at 1280x775 the positions diagram and the die map read "Too
        small" under it, rule R-49)."""
        short = self.frame.winfo_height() < theme.px(STATUS_OPEN_HEIGHT)
        return bool(short and self._status_shown())

    def _fit_charts_under_status(self) -> None:
        short = self.frame.winfo_height() < theme.px(STATUS_OPEN_HEIGHT)
        gl = getattr(self, "groups_label", None)
        if gl is not None and short == bool(gl.winfo_manager()):
            # the Groups line folds on a short tab (its text in the In use line's tooltip): the rows above
            # need the height (walk1 of W3-ui-experiments)
            if short:
                gl.grid_remove()
            else:
                gl.grid()
        over = self._status_over_charts()
        names = ("die", "feature", "positions", "fit", "candidates")
        cards = [self.cards[n] for n in names if n in self.cards]
        if over == bool(getattr(self, "_charts_folded", False)):
            return
        self._charts_folded = over
        for c in cards:
            if over:
                c.grid_remove()
            else:
                c.grid()
        f = self.frame
        if over:
            # the status card at the top, the free height under it (walk2: a band above the card too)
            f.rowconfigure(1, weight=1, minsize=0)
            f.rowconfigure(2, weight=0, minsize=0)
            f.rowconfigure(0, weight=0)
        else:
            f.rowconfigure(1, weight=1, minsize=theme.px(130))
            f.rowconfigure(2, weight=3, minsize=theme.px(190))
            f.rowconfigure(0, weight=0)
        lab = getattr(self, "over_note", None)
        if lab is not None:
            if over:
                lab.grid()
            else:
                lab.grid_remove()
        if not over:
            self._fit_fold(force=True)      # the page the fold hides stays hidden

    def _fit_status(self) -> None:
        self._size_status_host()
        shown = self._status_shown()
        self.wafers_btn.configure(text="Hide wafers" if shown else "Show wafers")
        self._fit_charts_under_status()
        if shown == bool(self.status_host.winfo_manager()):
            return
        if shown:
            self.status_host.grid()
        else:
            self.status_host.grid_remove()
        self.wafers_btn.configure(text="Hide wafers" if shown else "Show wafers")
        self._shrink_status_body()

    def _shrink_status_body(self) -> None:
        """Tk keeps a frame at its last size when its last grid slave goes: ask for 1 px then."""
        sb = self.cards["status"].body
        if not sb.grid_slaves():
            sb.configure(height=1)

    def act_show_wafers(self, show: bool) -> None:
        """The wafer table of the status card: shown or folded away (on a short window it starts folded)."""
        self.status_open = bool(show)
        self._fit_status()

    def _status_clicked(self) -> None:
        cur = self.status_table.current()
        if cur is None or cur >= len(self.status_rows):
            return
        self._fit_own_btn()
        self.act_pick_status_wafer(cur)

    def act_pick_status_wafer(self, index: int) -> bool:
        """A row of the status card: that wafer becomes the one the search below works on."""
        r = self.status_rows[index]
        if not r["n_matched"]:
            self.status("%s: %s" % (wafer_label(*r["wafer"]), r["note"] or r["die_level"]), "warn")
            return False
        self.app.state.set(wafer=tuple(r["wafer"]))
        if self._status_over_charts():
            # the table stood over the charts: give them back, on the wafer just picked
            self.status_open = None
            self._fit_status()
        return True

    def act_align_all(self) -> None:
        """Align all: the search over every wafer with TEM at once, with each wafer's own best beside it;
        the pooled best is offered as the project's alignment, never stored without the user. It searches
        with the main feature (D-32): with none stored it asks for it and searches nothing."""
        if self.main_feature is None or self.prep is None or self.main_feature not in self.prep.features:
            self.status(MAIN_ASK, "warn")
            return False
        self._refresh_status(own_best=True)
        return True

    def act_use_pooled(self) -> bool:
        s = self.status_data or {}
        p = s.get("pooled")
        if p is None or self.prep is None:
            return False
        score = {"r2": p["r2"], "n_pairs": p["n_pairs"], "r2_chance": p["chance"]}
        self.submit(_store_job, self.app.ws, "project", self.prep, self.app.state.tem_dataset, p["group"], p["spec"],
                    score, None, "user", p.get("feature") or "", name="Storing the alignment", view="store",
                    on_done=lambda w: (self.status("Project alignment of %s: %s" % (p["group"]["name"], p["label"]), "ok"),
                                       self.schedule_search(), self._refresh_status()),
                    on_error=lambda exc, t: self.status("Not stored: %s" % exc, "error"))
        return True

    def _each_csv(self) -> bool:
        """A wafer of the SEM data at hand is its csv (D-41, D-45: a collection, or one csv, under Each csv)."""
        return str(getattr(self.prep, "wafer_by", "ids") or "ids") == "dataset"

    def act_assign_tem_wafer(self, lot: Optional[str] = None, wafer: Optional[str] = None) -> bool:
        """Assign this TEM file to a wafer...: the wafer is proposed from the file's path
        (`guess_tem_wafer`); the user's answer is written to every TEM value without lot and wafer.
        Under Each csv (W5-ui-meta-filter) it is Assign this TEM file to a csv...: the Registry's dialog
        (semlab.ui.widgets.temassign, `ws.assign_tem`) opens here on the TEM dataset at hand (`assign_dialog`)."""
        st = self.app.state
        if st.tem_dataset is None:
            return False
        if self._each_csv() and (lot is None or wafer is None):
            self.submit(_csv_choices_job, self.app.ws, st.tem_dataset, name="Listing the SEM csv", view="assign_csv",
                        on_done=self._open_assign_csv)
            return True
        if lot is not None and wafer is not None:
            self._assign(st.tem_dataset, lot, wafer)
            return True
        self.submit(_guess_wafer_job, self.app.ws, st.tem_dataset, name="Guessing the wafer", view="guess",
                    on_done=lambda g: self._assign_asked(st.tem_dataset, g))
        return True

    def _open_assign_csv(self, r: Dict[str, Any]) -> None:
        from semlab.ui.widgets.temassign import TemAssignDialog
        old = getattr(self, "assign_dialog", None)
        if old is not None and old.alive():
            old.close()
        self.assign_dialog = TemAssignDialog(self.app, r["tem_id"], r["tem_name"], r["csvs"])

    def _assign_asked(self, tem_id: int, g: Dict[str, Any]) -> None:
        guess = g.get("guess")
        initial = "%s/%s" % tuple(guess) if guess else ""
        text = self.app.ask_string("Assign this TEM file to a wafer",
                                   "Lot/wafer of the TEM values without one (%s):" % (g.get("why") or "no guess"),
                                   initial, answer=initial or None)
        if not text or "/" not in text:
            return
        lot, wafer = [x.strip() for x in text.split("/", 1)]
        self._assign(tem_id, lot, wafer)

    def _assign(self, tem_id: int, lot: str, wafer: str) -> None:
        self.submit(_assign_tem_wafer_job, self.app.ws, self.app.tem_cache, tem_id, lot, wafer,
                    name="Assigning the TEM file to a wafer", view="assign",
                    on_done=lambda n: (self.status("%d TEM values now on wafer %s" % (n, wafer_label(lot, wafer)), "ok"),
                                       self.app.bus.publish("datasets", kind="tem")),
                    on_error=lambda exc, t: self.status("Not assigned: %s" % exc, "error"))

    def schedule_search(self) -> None:
        self.debounce("search", SEARCH_DELAY_MS, self._search)

    def _search(self) -> None:
        st = self.app.state
        if self.prep is None or not self.charts_ready:
            return
        if st.tem_dataset is None:
            self._empty("No TEM dataset: create or load TEM data in Registry.", button=True)
            return
        if st.feature is None:
            self._empty("Pick a feature")
            return
        if not self._main_known:
            return                      # the main feature is being read; its arrival searches again
        if self.main_feature is None and st.feature != self._picked:
            self._empty(MAIN_WAIT)      # D-32: never a search on a feature nobody chose
            return
        tol = self._tolerance()
        if tol is not None and hasattr(self.prep, "die_points"):
            return                      # the collection's every row is being read for the typed tolerance
        try:
            only = series_only(self.opts["series"])        # D-43: Auto, Rows only, Columns only, Row r, Col c
        except (ValueError, IndexError):
            only = None
        all_dies = (self.scope or SCOPES[1]) == SCOPES[1]
        chart_busy(self.fit, True)
        self.submit(_search_job, self.app.ws, self.app.tem_cache, self.prep, st.sem_dataset, st.tem_dataset,
                    st.feature, st.die, all_dies, self.opts["pool"], tol, int(self.opts["min_pairs"]),
                    SLOPES.get(self.opts["slope"], 0), only, st.wafer, name="Alignment search", view="search",
                    on_done=self._searched, on_error=lambda exc, t: self._empty("The search failed: %s" % exc))

    def _tolerance(self) -> Optional[float]:
        t = str(self.opts["tolerance"]).strip().lower()
        try:
            return None if t in ("", "auto") else float(t)
        except ValueError:
            return None

    def _empty(self, text: str, button: bool = False, r: Optional[Dict[str, Any]] = None) -> None:
        """Every pane says `text` instead of keeping what it showed for another csv or dataset (D11).
        `r` is a search result without candidates: its bottom line and, when TEM was cut on another
        csv, this csv's die with the inherited series marked."""
        self.message = text
        pane = MAIN_WAIT_SHORT if text == MAIN_WAIT else text
        self.result = r
        self.preview = None
        self.fit_text = ""
        self.sel = 0
        self.table.set_rows([])
        self.table.set_empty_text(pane)
        self.die_combo.configure(values=[])
        self.die_var.set("")
        self.dis_list.delete(0, "end")
        self.und_label.configure(text="")
        self.applies.configure(text="")
        self.best_note = ""
        self.notice = None
        self.layout_note = ""
        self.use_btn.state(["disabled"])
        self._hide_notice()
        if self.charts_ready:
            # W3-ui-train-facts: one render per chart, not one per setter (the die without TEM held the
            # Tk thread 65 ms in nine renders, align_trace_2)
            with contextlib.ExitStack() as held:
                for c in (self.fit, self.wmap, self.diagram):
                    held.enter_context(c.batch())
                self._empty_charts(text, pane, r)
        self.msg_label.configure(text=text)
        if r is not None:
            self._bottom_line(r)
        else:
            self.in_use_label.configure(text="")
            self.groups_label.configure(text="")
        if button:
            self.empty_btn.grid(row=0, column=3, padx=theme.px(6))
        else:
            self.empty_btn.grid_remove()

    def _empty_charts(self, text: str, pane: str, r: Optional[Dict[str, Any]]) -> None:
        self._positions("")
        chart_busy(self.fit, False)
        self.fit.clear()
        self._chart_title("fit", "")
        self.fit_caption.configure(text="")
        self.fit.show_message(pane)
        self.wmap.clear()
        self._chart_title("wmap", "")
        self.wmap.show_message(text if r is not None and r.get("no_tem") else "No TEM")
        self.diagram.clear_alignment()
        self.diagram.clear()
        dp = (r or {}).get("die_points")
        if dp is not None and len(dp["px"]):
            self.diagram.set_points(dp["px"], dp["py"], dp["prow"], dp["pcol"], dp["pval"])
            iu = r.get("in_use")
            if dp["labels"] and iu is not None:
                self.diagram.set_alignment(dp["lx"], dp["ly"], dp["labels"], direction=True)
                self._positions(die_label(r["show_die"]), "%d points, %s marked (no TEM here)" % (
                    len(dp["px"]), spec_series(iu["spec"])))
            else:
                self._positions(die_label(r["show_die"]), "%d points (no TEM here)" % len(dp["px"]))
        else:
            self.diagram.show_message(pane)

    @staticmethod
    def _caption(frame: Any) -> Any:
        """A muted line under a chart that wraps to the pane's width."""
        lab = ttk.Label(frame, text="", style="Muted.TLabel", justify="left")
        lab.grid(row=1, column=0, sticky="ew")
        frame.bind("<Configure>", lambda e: lab.configure(wraplength=max(60, e.width - 12)), add="+")
        return lab

    def _positions(self, die: str, detail: str = "") -> None:
        """Title the diagram with the die; the point count and marks go to the caption under it."""
        self.positions_text = ("Die %s: %s" % (die, detail)) if die else ""
        self._chart_title("diagram", ("Die %s" % die) if die else "")
        self.pos_caption.configure(text=detail)

    # the charts' titles repeat what the die box, the feature list and the card heads say: a chart without
    # the room gives its title line to the plot (1280x775: the die map or the fit read "Too small" under
    # them, walk W3-ui-flow). W3-ui-train-facts: each chart decides from its own height, not from the Die
    # card's: with no alignment in use the bottom card is one line, the Die card was tall enough for the
    # titles and the fit (140 px at 1280x775) read "Too small" under its title.

    def _short(self) -> bool:
        return 1 < self.cards["die"].winfo_height() < theme.px(TITLES_HEIGHT)

    def _title_room(self, key: str) -> Optional[bool]:
        """Whether chart `key` is high enough to keep its title line above a plot; None while it has no
        size yet (it is decided again on its first <Configure>)."""
        c = getattr(self, key, None)
        try:
            h = int(c.winfo_height()) if c is not None else 0
        except tk.TclError:
            return None
        if h <= 1:
            return None
        return h >= theme.px(CHART_TITLE_HEIGHT.get(key, 140))

    def _chart_title(self, key: str, text: str) -> None:
        titles = self.__dict__.setdefault("chart_titles", {})
        titles[key] = text
        shown = self.__dict__.setdefault("_title_shown", {})
        room = self._title_room(key)
        if room is None:
            room = shown.get(key, False)
        shown[key] = room
        from semlab.ui.widgets.titletip import set_title
        set_title(getattr(self, key), text if room else "")     # a cut title is whole in its tooltip (D-49)
        if key == "fit":
            # E-223: the feature stands in the card's head too: a chart that leaves out its one-word title
            # (a small chart at a large plot size) would name it nowhere
            self.cards["fit"].set_title("5 Fit: %s" % text if text else "5 Fit")
        if key == "diagram":
            self._fit_caption()

    def _fit_caption(self) -> None:
        # on a short window the positions' caption gives its line to the diagram too (walk2 of
        # W3-ui-models: 228 x 121 px at 1280x775 read "Too small" under "600 points"); from the Die card's
        # height: from the diagram's own, hiding the caption would grow the diagram and show it again
        short = self._short()
        if self.__dict__.get("_caption_short") == short:
            return
        self.__dict__["_caption_short"] = short
        # the fit's line (the candidate and its slope, the selected row of 4 Candidates) as well: at 1280x775
        # at 125 % it wrapped to two lines and the fit left its "R2 =" caption out (W4-ui-budgets item 4)
        for lab in (self.pos_caption, self.fit_caption):
            if short:
                lab.grid_remove()
            else:
                lab.grid()

    def _fit_titles(self, e: Any = None) -> None:
        titles = self.__dict__.get("chart_titles")
        if not titles:
            return
        shown = self.__dict__.setdefault("_title_shown", {})
        for key, text in list(titles.items()):
            room = self._title_room(key)
            if room is not None and room != shown.get(key):
                self._chart_title(key, text)
        if "diagram" in titles:
            self._fit_caption()

    def _searched(self, r: Dict[str, Any]) -> None:
        self.empty_btn.grid_remove()
        chart_busy(self.fit, False)
        if "empty" in r:
            self._empty(r["empty"], r=r)
            return
        self.result = r
        self._fill_flist()                  # the group words follow the alignments (label_groups)
        tem_dies = r["tem_dies"]
        self.die_combo.configure(values=[die_label(k) for k in tem_dies])
        if self.scope is None:
            self.scope = SCOPES[1] if len(tem_dies) > 1 else SCOPES[0]
            self.scope_var.set(self.scope)
        self._draw_die_map(tem_dies, r.get("die"))
        if r.get("die") is not None and (self.app.state.die is None or tuple(self.app.state.die) != tuple(r["die"])):
            self._set_die_quiet(r["die"])
        self._bottom_line(r)
        self.message = ""
        cands = r["candidates"]
        # E-408 (contracts 1.3, 1.5): the collection's csv read different grids and no search ran on their stack:
        # the note stands in the Candidates card, red, with what to do; no "No candidate reaches 3 pairs"
        self.layout_note = "" if cands else layout_note_of(r.get("messages") or [])
        self.use_btn.state(["!disabled"] if cands else ["disabled"])
        in_use = r.get("in_use")
        use_spec = in_use["spec"] if in_use else None
        rows = []
        for i, c in enumerate(cands):
            warn = c.n_pairs < FEW_PAIRS or (c.r2 == c.r2 and c.r2 < c.r2_chance)
            score = r["pooled"].get(c.spec, c.r2) if r.get("pooled") else c.r2
            mark = "in use" if use_spec is not None and c.spec == use_spec else ("best" if i == 0 else "")
            rows.append((spec_series(c.spec), "rev" if c.spec.reverse else "fwd", "%+d" % c.spec.offset,
                         c.n_pairs, _fmt(score) + (" !" if warn else ""), _fmt(c.r2_chance, 2), _fmt(c.r2_raw),
                         "%+.3g" % c.slope if c.slope == c.slope else "", mark))
        self.table.set_rows(rows)            # D-55: the build's widths, not fitted to each result
        self.table.set_empty_text(LAYOUTS_EMPTY if self.layout_note else
                                  "No candidate reaches %d pairs" % int(self.opts["min_pairs"]))
        # the best is selected, always: with the one in use selected "Use this alignment" stored the old
        # alignment again after a re-search (the walk of W3-ui-tabs-c); the one in use is marked in Use
        pick = 0
        self.sel = pick
        if cands:
            self.table.select([pick])
        g = r["group"]
        self.applies.configure(text="Applies to group %s (%d features)" % (g["name"], g["n_features"]) if g else "")
        self.use_scope.set(USE_SCOPES[1] if r["has_project"] else USE_SCOPES[0])
        self.dis_list.delete(0, "end")
        for k in r["disagree"]:
            self.dis_list.insert("end", die_label(k))
        self.und_label.configure(text="%d undetermined (too few pairs to tell on their own)" % r["undetermined"]
                                 if r["undetermined"] else "")
        said = [m for m in r["messages"][:4] if m != self.layout_note]       # the notice says the layouts note
        self.msg_label.configure(text="\n".join(said + ["Positions of a die: " + r["grid"]]))
        self.grid_tip = r.get("grid_tip", "")
        s_labels = [SERIES_AUTO, SERIES_ROWS, SERIES_COLS] + ["Row %d" % i for i in range(r["n_rows"])] + \
            ["Col %d" % i for i in range(r["n_cols"])]
        self.series_combo.configure(values=s_labels)
        self._notice(r)
        # one line when the best is not the one in use (the amber notice says it in full when it shows)
        self.best_note = ""
        if cands and in_use is not None and in_use.get("exists") and cands[0].spec != use_spec and self.notice is None:
            self.best_note = "The best candidate differs from the alignment in use."
            self.applies.configure(text=self.applies.whole_text + "   " + self.best_note)
        if cands:
            self._preview()
        else:
            self.fit.show_message(LAYOUTS_EMPTY if self.layout_note else
                                  "No candidate reaches %d pairs" % int(self.opts["min_pairs"]))

    def _set_die_quiet(self, die: Any) -> None:
        self._quiet_die = tuple(die)
        self.app.state.set(die=tuple(die))

    def _draw_die_map(self, tem_dies: List[Any], die: Any) -> None:
        if not tem_dies:
            self.wmap.clear()
            return
        w = (die[0], die[1]) if die is not None else (tem_dies[0][0], tem_dies[0][1])
        dies = [d for d in self.prep.dies if (d[0], d[1]) == w]
        tem = set(tem_dies)
        self.wmap.set_dies([d[2] for d in dies], [d[3] for d in dies], [1.0 if d in tem else float("nan") for d in dies],
                           labels=[die_label(d) + (" (TEM)" if d in tem else "") for d in dies],
                           marked=[d in tem for d in dies])
        self._chart_title("wmap", wafer_label(*w))
        self._map_wafer = w
        if die is not None:
            self.wmap.set_selected((die[2], die[3]))
            self.die_var.set(die_label(die))

    def _bottom_line(self, r: Dict[str, Any]) -> None:
        iu = r.get("in_use")
        g = r.get("group")
        if iu is None or g is None:
            txt = "In use: %s has no alignment for this csv and TEM dataset" % (g["name"] if g else "this group")
            self.realign_btn.grid()
            self.back_btn.grid_remove()
        else:
            origin = iu["origin"] + (", " + iu["source"] if iu.get("source") else "")
            # E-149: the place in the die (the same on every selection), then this grid's own numbers
            txt = "In use: %s %s (%s)" % (g["name"], iu["label"], origin)
            if iu.get("here"):
                txt += "   here %s" % iu["here"]
            if iu.get("exists") is False:
                txt += "   not in this csv"
            elif r.get("no_tem"):
                txt += "   no TEM here to score it"
            elif "r2_here" in iu:
                # W3-ui-experiments: two numbers were both "R2 here" (0.61 here, 0.99 in the status table):
                # this one is the alignment in use scored on every searched die at once, die means removed
                # W3-ui-tabs-f: in words; what "match" is stands in the tooltip (IN_USE_TIP)
                n_d = int(iu.get("n_dies") or 0)
                txt += "   match %s over %d die%s (by chance %s), %d pairs" % (
                    _fmt(iu["r2_here"], 2), n_d, "" if n_d == 1 else "s", _fmt(iu["chance"], 2), iu["rows"])
            own = iu["origin"] in ("this csv", "this wafer")
            if own:
                self.realign_btn.grid_remove()
                self.back_btn.grid()
            else:
                self.back_btn.grid_remove()
                self.realign_btn.grid()
        if self.prep is not None:
            txt += "   %s" % carearea_text(self.prep.area)     # D-27: an alignment belongs to its care area
            if prep_where(self.prep):                        # D-48: searched and scored on the rows kept
                txt += ", %s" % _rows_said(prep_where(self.prep))
        self.in_use_label.configure(text=txt)
        self.groups_label.configure(text="Groups: " + ";  ".join(
            "%s (%d) %s%s" % (x["name"], x["n_features"], x["label"], (" [%s]" % x["origin"]) if x["origin"] else "")
            for x in r.get("groups", [])))

    def _notice(self, r: Dict[str, Any]) -> None:
        for b in self.notice_buttons:
            b.destroy()
        self.notice_buttons = []
        self.notice = None
        iu, best, g = r.get("in_use"), r.get("best"), r.get("group")
        lay = self.__dict__.get("layout_note") or ""
        if lay:
            # E-408: the note whole, and a button per layout that opens Group as collection... with its csv ticked
            parts = layout_parts(lay)[:3]
            self.notice = {"kind": "red", "text": lay[:1].upper() + lay[1:],
                           "choices": ["Group the %s csv..." % grid for grid, _names, _cut in parts]}
        elif iu is not None and g is not None and iu.get("found_where") is not None and \
                self._where_mark(r) not in self.dismissed:
            # D-48: the alignment in use was found on other rows: said with both conditions; it stays in use (never
            # dropped) and is searched again only on the user's click
            now = r.get("where") or {}
            match = ""
            if iu.get("r2_here") is not None and iu.get("r2_here") == iu.get("r2_here") and iu.get("exists"):
                match = " Here it matches at R2 %s over %d dies." % (
                    _fmt(iu["r2_here"], 2), int(iu.get("n_dies") or 0))
            self.notice = {"kind": "amber", "choices": ["Search again", "Keep it"],
                           "text": "The alignment in use (%s) was found on %s; the rows now are %s (top bar).%s "
                                   "Search again stores the best of these rows for %s."
                                   % (iu["origin"], _rows_said(iu["found_where"]), _rows_said(now), match,
                                      "the project" if iu["origin"].startswith("project") else iu["origin"])}
        elif iu is not None and g is not None and iu["origin"].startswith("project"):
            if not iu["exists"]:
                # builder-data's reason (resolve_spec), never an empty chart (E-149)
                self.notice = {"kind": "red", "choices": ["Align this csv"],
                               "text": "The project's alignment is not in this csv: %s. Align this csv."
                                       % (iu.get("why") or "it does not resolve here").rstrip(".")}
            elif best is not None and best.spec != iu["spec"] and \
                    (self.app.state.sem_dataset, self.app.state.tem_dataset, g["key"], best.spec) not in self.dismissed:
                lab = spec_series(best.spec) + ", " + ("reversed" if best.spec.reverse else "forward") + \
                    ", offset %+d" % best.spec.offset
                short = spec_series(best.spec)
                self.notice = {"kind": "amber", "text": "A search on this csv prefers %s (R2 %s against %s)." % (
                    lab, _fmt(best.r2, 2), _fmt(iu["r2_here"], 2)),
                    "choices": ["Keep the project's", "Use %s for this csv" % short, "Use %s for the project" % short]}
            elif iu["origin"] == "project-similar":
                # ui.md 3: why names matter is said where it bites (D-15)
                self.notice = {"kind": "amber", "choices": ["Open Names..."],
                               "text": "%s takes the project's alignment because its features are like those of "
                                       "the project's group, not the same names. If they are the same features "
                                       "under other names, tell the project in Names..." % g["name"]}
        if self.notice is None:
            self._hide_notice()
            return
        bg = AMBER if self.notice["kind"] == "amber" else RED
        self.notice_frame.configure(background=bg)
        self.notice_label.configure(text=self.notice["text"], background=bg,
                                    foreground=theme.COLORS["warn"] if bg == AMBER else theme.COLORS["error"])
        acts = {"Keep the project's": self.act_keep_project, "Align this csv": self.act_realign_csv,
                "Search again": self.act_search_again, "Keep it": self.act_keep_found,
                "Open Names...": lambda: self.app.open_names(csv=self.app.state.sem_dataset)}
        for k, ch in enumerate(self.notice["choices"] if lay else []):
            acts[ch] = lambda k=k: self.act_group_layout(k)
        # D-55: the words wrap in the slot's width on two lines (cut after them, the whole in the tooltip), the
        # buttons on one row under them; the slot keeps its size whatever it says
        for i, ch in enumerate(self.notice["choices"]):
            fn = acts.get(ch) or (lambda ch=ch: self.act_use_preferred("csv" if "this csv" in ch else "project"))
            b = ttk.Button(self.notice_frame, text=ch, command=fn, style="Small.TButton", width=-4)
            b.grid(row=1, column=i, sticky="w", padx=(0, theme.px(4)), pady=(theme.px(2), 0))
            self.notice_buttons.append(b)
        self._place_notice()

    def _hide_notice(self) -> None:
        self.notice_frame.grid_remove()
        self.notice_frame.place_forget()

    def _place_notice(self) -> None:
        """The notice in its slot (tall tab) or over the foot of the Candidates card, the dies that disagree and the
        message under it (short tab, CHARTS_FOLD_HEIGHT): either way nothing else moves when it comes (D-55)."""
        nf = self.notice_frame
        if self._charts_fold():
            nf.grid_forget()
            nf.place(in_=self.cards["candidates"].body, relx=0.0, rely=1.0, anchor="sw", relwidth=1.0)
            nf.lift()
        else:
            nf.place_forget()
            nf.grid(in_=self.notice_slot, row=0, column=0, sticky="nsew")

    def act_group_layout(self, index: int = 0) -> bool:
        """E-408: "Group the 30 x 20 csv...": the Registry's Group as collection... with the csv of that layout
        ticked, read from the collection's members (`layout_members` on the facts' sources), so a note that names
        only the first csv of a layout ("... and 3 more") still ticks every csv of it. Only when two layouts' lists
        were cut (the others cannot be told apart) are the named csv ticked alone; the status line says so."""
        parts = layout_parts(self.__dict__.get("layout_note") or "")
        if not 0 <= index < len(parts) or self.app.ws is None:
            return False
        grid = parts[index][0]
        # the members by the facts' names and the Registry's (the note names a csv as its rows' SOURCE)
        sources = list(getattr(getattr(self.prep, "facts", None), "sources", None) or [])
        mine = set(int(i) for i, _n in sources) or (set(member_ids(self.prep)) if self.prep is not None else None)
        for r in self.app.ws.sem_datasets().itertuples():
            if mine is None or int(r.id) in mine:
                sources.append((int(r.id), str(r.name)))
        ids, whole = layout_members(parts, index, sources)
        if not ids:
            return False
        self.app.select_tab("registry")
        self.app.tab("registry").act_group_collection(ids=ids)
        self.status("Group as collection: the %d csv that read %s are ticked%s; name the collection and press OK"
                    % (len(ids), grid, "" if whole else " (the note named only these; tick the others too)"), "info")
        return True

    def _preview(self) -> None:
        r = self.result
        if r is None or not r.get("candidates"):
            return
        c = r["candidates"][min(self.sel, len(r["candidates"]) - 1)]
        st = self.app.state
        all_dies = (self.scope or SCOPES[1]) == SCOPES[1]
        chart_busy(self.fit, True)
        self.submit(_preview_job, self.app.ws, self.app.tem_cache, self.prep, st.tem_dataset, st.feature, c.spec,
                    r["die"], all_dies, self._tolerance(), name="Alignment preview", view="preview",
                    on_done=lambda p: self._previewed(p, c),
                    on_error=lambda exc, t: self.fit.show_message(str(exc), "error"))

    def _previewed(self, p: Dict[str, Any], c: Any) -> None:
        r = self.result
        if r is None or c not in (r.get("candidates") or []) or r.get("die") is None:
            return              # the context moved on while the preview ran: never draw another csv's pairs
        self.preview = p
        die = r["die"]
        with self.diagram.batch():      # points, marks and title in one render (builder-plot's request)
            self.diagram.set_points(p["px"], p["py"], p["prow"], p["pcol"], p["pval"])
            if len(p["labels"]):
                self.diagram.set_alignment(p["lx"], p["ly"], p["labels"], direction=not c.spec.reverse)
            else:
                self.diagram.clear_alignment()
            self._positions(die_label(die), "%d points" % len(p["px"]))
        # the fit in a slice of its own: both charts in one callback held Tk 53 ms with three jobs running
        # (W3-ui-tabs-e)
        self.debounce("fit_draw", 1, lambda: self._draw_fit(p, c))

    def _draw_fit(self, p: Dict[str, Any], c: Any) -> None:
        r = self.result
        if r is None or c not in (r.get("candidates") or []) or self.preview is not p:
            return
        colors = [theme.COLORS["accent"] if m else "#c3c9d2" for m in p["mine"]]
        # two fields, so the caption stands whole at 309 px (1280x775 at 125 %): with the slope as a third
        # field the chart dropped it there, and left the whole caption out under its title at 1280x775 at
        # 100 % (W4-ui-budgets item 4). The slope goes to the line under the chart, beside the candidate.
        self.fit_text = "R2 = %s (chance %s)   n = %d" % (_fmt(c.r2, 2), _fmt(c.r2_chance, 2), c.n_pairs)
        self.fit.set_data(p["tem"], p["sem"], color=colors, fit=True, annotation=self.fit_text)
        self._chart_title("fit", self.app.state.feature or "")
        self.fit_caption.configure(text="%s   slope %+.3g" % (c.spec.label(), c.slope))
        chart_busy(self.fit, False)

    # ------------------------------------------------------------------ user input

    def _feature_clicked(self, key: Optional[str]) -> None:
        if key is not None and key != self.app.state.feature:
            self._picked = key          # chosen by the user: searched even without a main feature
            self.app.state.set(feature=key)

    def _candidate_clicked(self) -> None:
        cur = self.table.current()
        if cur is not None and cur != self.sel:
            self.sel = cur
            self._preview()

    def _die_combo(self) -> None:
        lab = self.die_var.get()
        for k in (self.result or {}).get("tem_dies", []):
            if die_label(k) == lab:
                self.act_pick_die(k)

    def _map_picked(self, xy: Any) -> None:
        if xy is None or self.result is None:
            return
        w = getattr(self, "_map_wafer", None)
        k = (w[0], w[1], int(xy[0]), int(xy[1])) if w else None
        if k in set(self.result.get("tem_dies", [])):
            self.act_pick_die(k)
        else:
            self.status("Only dies with TEM can be picked", "warn")
            if self.result.get("die") is not None:
                self.wmap.set_selected((self.result["die"][2], self.result["die"][3]))

    def _dis_clicked(self) -> None:
        sel = self.dis_list.curselection()
        if sel:
            self.act_pick_disagreeing(int(sel[0]))

    def _refresh(self, changed: Any) -> None:
        if not self.built:
            return
        if changed <= frozenset(["die"]) and self.result is not None:
            d = self.app.state.die
            if d is not None and tuple(d) == getattr(self, "_quiet_die", None):
                return
            if d is not None and tuple(d) in set(self.result.get("tem_dies", [])):
                self.schedule_search()
            return
        if changed <= frozenset(["feature", "die"]) and self.prep is not None:
            self._prepared(self.prep)
            return
        self.refresh(changed)

    # ------------------------------------------------------------------ the test hook and the actions

    def test_state(self) -> Dict[str, Any]:
        r = self.result or {}
        cands = []
        for row in [self.table.rows[i] for i in range(len(self.table.rows))] if self.result else []:
            cands.append(dict(zip(("series", "direction", "offset", "pairs", "r2", "chance", "r2_raw", "slope", "mark"),
                                  row)))
        c = r.get("candidates") or []
        iu = r.get("in_use")
        ad = getattr(self, "assign_dialog", None)
        return {"assign_dialog": ad.page_state() if ad is not None and ad.alive() else None,
                "assign_text": str(self.assign_btn.cget("text")),
                "message": self.message, "tem_dies": list(r.get("tem_dies", [])), "die": r.get("die"),
                "charts_folded": bool(getattr(self, "_charts_folded", False)),
                # W7-ui-layout-rest: on a short tab the page of "3 Positions" / "5 Fit" shown; None: both shown
                "chart_page": self.chart_page if self.charts_paged() else None,
                "scope": self.scope or SCOPES[1], "feature": self.app.state.feature, "group": r.get("group"),
                "options": dict(self.opts), "candidates": cands, "n_candidates": r.get("n_candidates", 0),
                "best": c[0].spec.label() if c else None,
                "selected": c[min(self.sel, len(c) - 1)].spec.label() if c else None,
                "fit": self.fit_text, "diagram": {"n_points": len(self.preview["px"]) if self.preview else 0,
                                                  "n_labelled": len(self.preview["labels"]) if self.preview else 0},
                "disagree": [die_label(k) for k in r.get("disagree", [])], "undetermined": r.get("undetermined", 0),
                "in_use": None if iu is None else {"label": iu["label"] if "label" in iu else iu["spec"].label(),
                                                   "origin": iu["origin"], "r2_here": iu.get("r2_here"),
                                                   "rows": iu.get("rows"), "exists": iu.get("exists"),
                                                   "here": iu.get("here"), "why": iu.get("why", ""),
                                                   "old": iu.get("old", False),
                                                   "found_where": iu.get("found_where")},
                "where": r.get("where", {}) if r else {}, "no_rows": self.no_rows_text(),
                "table_where": prep_where(self.prep) if self.prep is not None else None,
                "in_use_text": self.in_use_label.whole_text, "notice": self.notice,
                "layout_note": self.layout_note, "use_enabled": "disabled" not in self.use_btn.state(),
                "use_scope": self.use_scope.get(), "can_realign": bool(self.realign_btn.winfo_ismapped()
                                                                       or self.realign_btn.grid_info()),
                "can_go_back": bool(self.back_btn.grid_info()), "messages": list(r.get("messages", [])),
                "groups": list(r.get("groups", [])), "positions": self.positions_text,
                "die_box": self.die_var.get(),
                "main_feature": self.main_feature, "status_head": self.status_head.whole_text,
                "status": [dict((k, v) for k, v in x.items() if k != "unmatched") for x in self.status_rows],
                "pooled": dict((k, v) for k, v in ((self.status_data or {}).get("pooled") or {}).items()
                               if k in ("label", "r2", "n_pairs")) or None,
                "feature_groups": {k: x for k, _, x in self.flist._items},
                "suggestions": [dict(s) for s in self.suggestions], "found_note": self.found_note,
                "best_note": self.best_note, "own_button": self.own_btn.cget("text") if self.own_btn.winfo_manager() else "",
                "main_note": self.main_note.cget("text") if self.main_note.winfo_manager() else "",
                "options_shown": bool(self.opts_frame.winfo_manager())}

    def act_pick_die(self, die: Any) -> None:
        self.app.state.set(die=tuple(die))
        self.schedule_search()

    def act_set_scope(self, scope: str) -> None:
        if scope not in SCOPES:
            raise KeyError(scope)
        self.scope = scope
        self.scope_var.set(scope)
        self.app.settings.set("alignment.scope", scope)
        self.schedule_search()

    def act_set_feature(self, name: str) -> None:
        self._picked = name
        self.flist.set_current(name)
        self.app.state.set(feature=name)
        self.schedule_search()

    def act_set_option(self, **options: Any) -> None:
        for k, v in options.items():
            if k not in self.opts:
                raise KeyError(k)
            if k == "min_pairs":
                try:
                    v = max(3, int(v))
                except (TypeError, ValueError):
                    continue
            if k == "pool":
                v = bool(v)
            self.opts[k] = v
            var = self.opt_vars.get(k)
            if var is not None and str(var.get()) != str(v):
                var.set(v)
            if k != "series":
                self.app.settings.set("alignment.%s" % k, v)
            else:
                self._store_series(v)
        if self.prep is not None and getattr(self, "_prep_for", None) != self._table_for():
            self.refresh(frozenset(["options"]))     # a typed tolerance on a collection reads every row
            return
        self.schedule_search()

    def _store_series(self, label: Any) -> None:
        """Series (D-43): stored with the TEM dataset and care area, as the main feature is; the status line
        says it when it is not Auto, and the check per wafer follows it."""
        st = self.app.state
        try:
            only = series_only(label)
        except (ValueError, IndexError):
            return
        if self.prep is None or st.tem_dataset is None or self.app.ws is None:
            return
        if only == getattr(self, "series_stored", None):
            return
        self.series_stored = only
        self.submit(set_series_job, self.app.ws, st.tem_dataset, self.prep.area, only, prep_where(self.prep),
                    name="Storing the series",
                    view="series_store",
                    on_done=lambda o: (self.status("Series of this TEM dataset in %s: %s" % (
                        carearea_text(self.prep.area) if self.prep is not None else "", series_label(o)), "ok"),
                        self._refresh_status()),
                    on_error=lambda exc, t: self.status("Series not stored: %s" % exc, "error"))

    def act_select_candidate(self, index: int) -> None:
        self.table.select([index])
        self.sel = index
        self._preview()

    def _selected(self) -> Any:
        c = (self.result or {}).get("candidates") or []
        return c[min(self.sel, len(c) - 1)] if c else None

    def _store(self, what: str, cand: Any, done: str) -> None:
        r = self.result
        st = self.app.state
        wafer = st.wafer
        score = {"r2": cand.r2, "n_pairs": cand.n_pairs, "r2_chance": cand.r2_chance} if cand is not None else {}
        if wafer is None and r.get("die"):
            wafer = (r["die"][0], r["die"][1])
        # D-32: the feature it was found with ("" when the candidates were pooled over the group)
        found = "" if (r.get("pooled") or self.opts["pool"]) else (st.feature or "")
        self.submit(_store_job, self.app.ws, what, self.prep, st.tem_dataset, r["group"],
                    cand.spec if cand is not None else None, score, wafer, "user", found,
                    name="Storing the alignment", view="store",
                    on_done=lambda w: (self.status(done, "ok"), self.schedule_search(), self._refresh_status()),
                    on_error=lambda exc, t: self.status("Not stored: %s" % exc, "error"))

    def act_use_alignment(self, scope: Optional[str] = None, confirm: Optional[bool] = None) -> bool:
        cand = self._selected()
        r = self.result
        if cand is None or r is None or r.get("group") is None:
            return False
        scope = scope or self.use_scope.get()
        g = r["group"]
        if scope.startswith("Project"):
            iu = r.get("in_use")
            if r["has_project"] and not (iu and iu["origin"] == "project" and iu["spec"] == cand.spec):
                n = r.get("others_using_project", 0)
                if not self.app.confirm("Replace the project's alignment",
                                        "Replace the project's alignment for group %s? %d other csv file%s use%s it."
                                        % (g["name"], n, "" if n == 1 else "s", "s" if n == 1 else ""), answer=confirm):
                    return False
            self._store("project", cand, "%s stored for the project (group %s)" % (cand.spec.label(), g["name"]))
        elif scope.startswith("This csv"):
            self._store("csv", cand, "%s stored for this csv and TEM dataset" % cand.spec.label())
        else:
            self._store("wafer", cand, "%s stored for this wafer" % cand.spec.label())
        return True

    def act_keep_project(self) -> None:
        r = self.result
        if r and r.get("best") is not None and r.get("group"):
            st = self.app.state
            self.dismissed.add((st.sem_dataset, st.tem_dataset, r["group"]["key"], r["best"].spec))
            self._notice(r)

    def _where_mark(self, r: Dict[str, Any]) -> Any:
        """The key "Keep it" dismisses the notice of an alignment found under another condition with."""
        from semlab.ui.rows import where_key
        st = self.app.state
        iu = r.get("in_use") or {}
        return (st.sem_dataset, st.tem_dataset, (r.get("group") or {}).get("key"), "where",
                where_key(iu.get("found_where")), where_key(r.get("where")))

    def act_search_again(self, confirm: Optional[bool] = None) -> bool:
        """D-48, on the user's click only: the alignment in use was found on other rows; the best of the search on
        the rows kept now (the candidates shown) is stored for the same place (the project, this csv or this
        wafer), with the condition at hand. False when no candidate reaches the pairs needed (said)."""
        r = self.result
        if not r or r.get("group") is None:
            return False
        iu = r.get("in_use") or {}
        if r.get("best") is None:
            self.status("No candidate on the rows kept now: the alignment found on %s stays in use."
                        % _rows_said(iu.get("found_where")), "warn")
            return False
        self.sel = 0
        self.table.select([0])
        origin = str(iu.get("origin") or "")
        scope = "Project" if origin.startswith("project") or not origin else \
            ("This wafer" if origin == "this wafer" else "This csv")
        return self.act_use_alignment(scope, confirm=confirm)

    def act_keep_found(self) -> None:
        """D-48: keep the alignment found on other rows; its notice goes until the conditions change."""
        r = self.result
        if r and r.get("group"):
            self.dismissed.add(self._where_mark(r))
            self._notice(r)

    def act_use_preferred(self, scope: str, confirm: Optional[bool] = None) -> bool:
        r = self.result
        if not r or r.get("best") is None:
            return False
        self.sel = 0
        self.table.select([0])
        return self.act_use_alignment("Project" if scope == "project" else "This csv", confirm=confirm)

    def act_realign_csv(self) -> bool:
        return self.act_use_alignment("This csv")

    def act_back_to_project(self, confirm: Optional[bool] = None) -> None:
        r = self.result
        if not r or r.get("group") is None:
            return
        self._store("delete_csv", None, "This csv uses the project's alignment again")

    def act_align_all_groups(self) -> None:
        st = self.app.state
        if self.prep is None or st.tem_dataset is None:
            return
        self.submit(_align_all_job, self.app.ws, self.app.tem_cache, self.prep, st.tem_dataset,
                    int(self.opts["min_pairs"]), self._tolerance(), name="Aligning all groups", view="all",
                    on_done=lambda done: (self.status("Aligned: %s" % ("; ".join(done) or "nothing to do"), "ok"),
                                          self.schedule_search()))

    def act_pick_disagreeing(self, index: int) -> None:
        dis = (self.result or {}).get("disagree", [])
        if 0 <= index < len(dis):
            self.act_pick_die(dis[index])
