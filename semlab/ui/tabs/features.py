"""Features (ui.md section 4): look at SEM features across structures, per die and per wafer.

Every view is computed in a thread job keyed `features.<view>` from the prepared table of the context
(semlab.ui.project); the chart keeps its drawing under "Updating..." until the answer arrives. The
position grid of a feature is the one over every die of the csv (the grid the Alignment tab uses).

test_state() keys:
    dataset          the SEM dataset id in use (None: "Pick a SEM dataset above")
    features         [(feature, group name)] the feature list, in the order shown
    current          the current feature, or None
    checked          the checked features
    view             "map" | "across" | "distribution" | "scatter"
    options          {"statistic", "series", "scope", "per_wafer", "by", "color_by", "fit", "show_tem"}
    series_choices   the Series choices of Across structures ("Row 7 (20)", ...)
    die              the current die (lot, wafer, x, y) or None
    chart            what the visible chart shows: {"kind", "n", "title", "message"}: n is the number
                     of dies (map), lines (across), boxes (distribution) or points (scatter)
    diagram          {"n_points", "die"} of the small position diagram
    selection        the selection line under the chart
    message          the empty or error message shown, or ""
    multiples        the titles of the small multiples shown (one map per wafer with "All wafers"; one
                     Across chart per checked feature of the current feature's group, at most 6), or []
    multiples_grid   (columns, rows) of the wafer maps' last layout, or None
    multiples_scroll the wafer maps scroll (they did not fit at MAP_CELL_W x MAP_CELL_H)
    tem_note        what "Show TEM" says (why TEM is not drawn, or that the series was set to the
                     aligned one), or ""

test_action(...) names:
    set_feature(name) / check(names)     Click a feature / tick features
    set_view(view)                        The view buttons (or keys 1..4)
    set_option(**options)                 Change view options (statistic=, series=, scope=, ...)
    pick_die(die)                         Click a die on the map ((lot, wafer, x, y) or (x, y))
    move_die(dx, dy)                      Arrow keys on the map
    export_png(path)                      Export PNG of the visible chart (the file dialog answers path)
    copy_data()                           Copy data: returns the tab-separated text
"""
import math
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Dict, List, Optional, Tuple

from semlab.ui import theme
from semlab.ui.project import die_label, group_tip, group_words, label_book, prep_where, wafer_label, xy_label
from semlab.ui.rows import where_key, where_text
from semlab.ui.scope import key as scope_key
from semlab.ui.tabs.base import TabBase
from semlab.ui.widgets.card import BUSY_TEXT, Card, card_gap, chart_busy, grid_card
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.onerender import OneRender
from semlab.ui.widgets.titletip import title_tip
from semlab.ui.widgets.searchlist import SearchList
from semlab.ui.widgets.segmented import Segmented

VIEWS = [("map", "Wafer map"), ("across", "Across structures"), ("distribution", "Distribution"),
         ("scatter", "Scatter")]
STATS = ["Mean", "Median", "Std", "Min", "Max", "Count"]
SCOPES = ["Current die", "Current wafer", "All wafers"]
BY = ["Wafer", "Die", "Position", "Care area"]
COLOR_BY = ["Wafer", "Die", "Position"]
DIE_GREY = "#b8bec8"
MEAN_COLOR = "#1f2328"
TEM_COLOR = "#c2410c"
TEM_DIE_COLOR = "#d97706"     # the legend draws no dash: the die's TEM line needs a colour of its own
MAX_MULTIPLES = 6
DIAGRAM_MIN = 230         # px at 100 %: the Positions in die card (title + a drawable die map)
LEFT_W = 400              # px at 100 % (500 at 125 %): the Features and Positions column, whatever the data (D-55)
# the smallest cell (px at 100 %) a wafer map of "All wafers" is given: at 1280x775 at 125 % six maps in four
# columns were 161 x 237 px and each read "Too small" (W5-qa-d45 D15 log, W4-ui-budgets item 5); a map with
# its title and colour bar draws from about 180 x 180 px at 125 %. Fewer columns first, then the maps scroll.
MAP_CELL_W = 150
MAP_CELL_H = 160


# ------------------------------------------------------------------------------------ job functions

def feature_holes(groups: Any) -> Dict[str, Tuple[int, List[str]]]:
    """D-35: {feature: (empty cells inside its group, the group's sentences about it)} from the groups'
    `notes` ("GLR_BSW_L0 in LOT01_W03 has no value at 5 of 30,000 positions of its group ...")."""
    import re
    out = {}    # type: Dict[str, Tuple[int, List[str]]]
    for g in groups or []:
        for note in getattr(g, "notes", None) or []:
            f = next((x for x in sorted(g.features, key=len, reverse=True)
                      if note.startswith(x + " ")), None)
            if f is None:
                continue
            m = re.search(r"has no value at ([\d,]+) of", note)
            k = int(m.group(1).replace(",", "")) if m else 0
            n, lines = out.get(f, (0, []))
            out[f] = (n + k, lines + [note])
    return out


def _in_wafer(df: Any, wafer: Optional[Tuple[str, str]]) -> Any:
    if wafer is None:
        return df
    return df.loc[(df["LOTID"] == wafer[0]) & (df["WAFERID"] == wafer[1])]


def _tem_dies(app_ws: Any, tem_cache: Any, tem_id: Optional[int], sem_key: Any = None) -> set:
    if tem_id is None:
        return set()
    t = tem_cache.get(app_ws, tem_id, sem_key)
    return set((str(a), str(b), int(c), int(d)) for a, b, c, d in
               t[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates().itertuples(index=False))


def series_choices(grid: Any) -> List[Tuple[str, int, int]]:
    """(axis, index, length) of every row and column with at least 2 occupied cells, longest first."""
    cells = grid.cells
    out = []
    for axis, col in (("row", "ROW"), ("col", "COL")):
        counts = cells.groupby(col, observed=True).size()
        for idx, n in counts.items():
            if n >= 2:
                out.append((axis, int(idx), int(n)))
    out.sort(key=lambda t: (-t[2], t[0] != "row", t[1]))
    return out


def _die_means(df: Any, features: List[str], how: str) -> Any:
    """`die_aggregate` of the rows. It once returned every lot x wafer x die product of a collection's
    categorical LOTID / WAFERID (a "LOT03 / W02" map of empty dies on sample_data), filtered out here;
    since W3-data-observed (E-126) it returns only the dies present, with plain-text LOTID / WAFERID,
    and the filter is gone (tests/ui/test_tabs.py FeaturesTest holds the map to the dies present)."""
    from semlab.data import die_aggregate
    return die_aggregate(df, features, how=how)


def _map_job(ctx: Any, prep: Any, feature: str, stat: str, wafer: Any, ws: Any, tem_cache: Any,
             tem_id: Optional[int]) -> Dict[str, Any]:
    import numpy as np
    book = label_book()                 # the display names the labels below are made with (D-49)
    df = _in_wafer(prep.df, wafer)
    agg = _die_means(df, [feature], stat.lower())
    tem = _tem_dies(ws, tem_cache, tem_id, prep.dataset_id)
    keys = [(str(a), str(b), int(c), int(d)) for a, b, c, d in
            agg[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].itertuples(index=False)]
    wafers = sorted(set((k[0], k[1]) for k in keys))
    xi = agg["XINDEX"].to_numpy(dtype=float)
    yi = agg["YINDEX"].to_numpy(dtype=float)
    w_of = {w: i for i, w in enumerate(wafers)}
    vals = agg[feature].to_numpy(dtype=float)
    fin = vals[np.isfinite(vals)]
    return {"keys": keys, "xi": xi, "yi": yi, "values": vals, "marked": [k in tem for k in keys],
            "labels": [die_label(k) for k in keys], "named": book, "wafers": wafers, "stat": stat,
            "wafer_of": np.array([w_of[(k[0], k[1])] for k in keys], dtype=int),
            "vmin": float(fin.min()) if len(fin) else None, "vmax": float(fin.max()) if len(fin) else None}


def _main_and_labels_job(ctx: Any, ws: Any, prep: Any, tem_id: Optional[int]) -> Dict[str, Any]:
    """The main feature (D-32) and the group words (label_groups, D-31) for the table and TEM dataset."""
    from semlab.ui.project import group_labels, main_feature_of
    return {"main": main_feature_of(ws, tem_id, prep.area), "labels": group_labels(ws, prep, tem_id)}


def _aligned_spec(ws: Any, prep: Any, tem_id: int, feature: str, grid: Any = None) -> Tuple[Any, str]:
    """The alignment the feature's location group resolves to for this csv and TEM dataset (the
    project's by default, D-9), or None and why. With `grid` the stored spec is given in that grid's
    numbers (`resolve_spec`, E-140/E-149): a project alignment found on a collection names the same
    structures on one csv, whose rows may be numbered differently."""
    from semlab.ui.project import resolved_alignments
    g = prep.group_of.get(feature)
    if g is None:
        return None, "Show TEM: %s belongs to no location group" % feature
    ra = resolved_alignments(ws, prep, tem_id)[0].get(g.key)
    if ra is None:
        return None, "Show TEM: group %s has no alignment yet (Alignment tab)" % g.name
    if ra.spec.kind != "series":
        return None, "Show TEM: group %s is aligned per die, not along a series" % g.name
    if grid is None:
        return ra.spec, ""
    from semlab.data import AlignmentError, resolve_spec
    try:
        return resolve_spec(ra.spec, grid), ""
    except AlignmentError as exc:
        return None, "Show TEM: the alignment of group %s is not in this data: %s" % (g.name, exc)


def _across_job(ctx: Any, prep: Any, feature: str, series: Optional[Tuple[str, int]], scope: str,
                wafer: Any, die: Any, per_wafer: bool, tem: Optional[Tuple[Any, Any, int]] = None) -> Dict[str, Any]:
    """One feature along a series of positions. `tem` = (workspace, TEM cache, TEM dataset id) asks
    for "Show TEM": the TEM values of the aligned series on a right-hand axis (the series shown is
    then the aligned one)."""
    import numpy as np
    from semlab.data import series_table
    pts, grid = prep.grid(feature)
    choices = series_choices(grid)
    if not choices:
        return {"message": "This feature has one position per die: nothing to draw across structures.",
                "choices": []}
    if series is None or (series[0], series[1]) not in [(a, i) for a, i, _ in choices]:
        series = (choices[0][0], choices[0][1])
    spec, tem_note = None, ""
    if tem is not None:
        spec, tem_note = _aligned_spec(tem[0], prep, tem[2], feature, grid)
        if spec is not None and (spec.axis, spec.index) != (series[0], series[1]):
            if (spec.axis, spec.index) in [(a, i) for a, i, _ in choices]:
                series = (spec.axis, spec.index)
                tem_note = "Series set to %s, where TEM is aligned" % spec.label().split(",")[0]
            else:
                spec, tem_note = None, "Show TEM: the aligned %s is not in this csv" % spec.label().split(",")[0]
    if scope == "Current die" and die is not None:
        pts = pts.loc[(pts["LOTID"] == die[0]) & (pts["WAFERID"] == die[1]) & (pts["XINDEX"] == die[2])
                      & (pts["YINDEX"] == die[3])]
    elif scope == "Current wafer" and (wafer is not None or die is not None):
        w = wafer if wafer is not None else (die[0], die[1])
        pts = _in_wafer(pts, w)
    tab = series_table(pts, grid, series[0], series[1])
    pcols = [c for c in tab.columns if str(c).startswith("P")]
    cells = grid.series_cells(series[0], series[1])
    cats = [("C%d" % c) if series[0] == "row" else ("R%d" % r) for r, c in cells]
    M = tab[pcols].to_numpy(dtype=float) if pcols else np.zeros((0, 0))
    keys = [(str(a), str(b), int(c), int(d)) for a, b, c, d in
            tab[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].itertuples(index=False)]
    lines = []
    if per_wafer:
        for w in sorted(set((k[0], k[1]) for k in keys)):
            rows = [i for i, k in enumerate(keys) if (k[0], k[1]) == w]
            lines.append({"name": wafer_label(*w), "y": np.nanmean(M[rows], axis=0), "emphasis": False, "grey": False,
                          "key": w})
    else:
        for i, k in enumerate(keys):
            lines.append({"name": die_label(k), "y": M[i], "emphasis": die is not None and k == tuple(die),
                          "grey": True, "key": k})
    band = None
    if len(M):
        with np.errstate(all="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                mean = np.nanmean(M, axis=0)
                sd = np.nanstd(M, axis=0)
        lines.append({"name": "mean", "y": mean, "emphasis": False, "grey": False, "mean": True})
        band = (mean - sd, mean + sd)
    n_tem = 0
    if spec is not None:
        from semlab.data import alignment_pairs
        pairs = alignment_pairs(pts, tem[1].get(tem[0], tem[2], prep.dataset_id), grid, spec)
        k_of = {cell: k for k, cell in enumerate(cells)}
        pk = np.array([k_of.get((int(r), int(c)), -1) for r, c in zip(pairs["ROW"], pairs["COL"])], dtype=int)
        tv = pairs["TEM"].to_numpy(dtype=float)
        ok = pk >= 0
        n_tem = int(ok.sum())
        if n_tem:
            tm = np.full(len(cells), np.nan)
            for k in np.unique(pk[ok]):
                tm[k] = float(np.nanmean(tv[ok & (pk == k)]))
            lines.append({"name": "TEM mean", "y": tm, "tem": True, "emphasis": True, "grey": False})
            if die is not None:
                mine = ok & (pairs["LOTID"].to_numpy() == die[0]) & (pairs["WAFERID"].to_numpy() == die[1]) & \
                    (pairs["XINDEX"].to_numpy() == die[2]) & (pairs["YINDEX"].to_numpy() == die[3])
                if mine.any():
                    td = np.full(len(cells), np.nan)
                    td[pk[mine]] = tv[mine]
                    lines.append({"name": "TEM of this die", "y": td, "tem": True, "emphasis": True,
                                  "grey": False, "die": True})
        else:
            tem_note = tem_note or "Show TEM: no TEM value of these dies falls on %s" % spec.label().split(",")[0]
    return {"series": series, "choices": choices, "categories": cats, "lines": lines, "band": band,
            "n_dies": len(keys), "keys": keys, "matrix": M, "tem_note": tem_note, "n_tem": n_tem,
            "feature": feature}


def _across_multi_job(ctx: Any, prep: Any, features: List[str], series: Optional[Tuple[str, int]], scope: str,
                      wafer: Any, die: Any, per_wafer: bool, tem: Optional[Tuple[Any, Any, int]] = None
                      ) -> Dict[str, Any]:
    """Small multiples: the same series for up to 6 features of one location group."""
    out = []
    for f in features:
        ctx.check()
        r = _across_job(ctx, prep, f, series, scope, wafer, die, per_wafer, tem)
        if not out and "series" in r:
            series = r["series"]          # the first feature decides; the group shares one grid
        out.append(r)
    return {"multi": out}


def _distribution_job(ctx: Any, prep: Any, feature: str, by: str, wafer: Any,
                      series: Optional[Tuple[str, int]]) -> Dict[str, Any]:
    import numpy as np
    if by == "Care area":
        raw = prep.table.df
        base = feature.split("@")[0]
        df = _in_wafer(raw, wafer)
        cats, samples = [], []
        for ca, g in df.groupby("CAREAREA", observed=True):
            v = g[base].to_numpy(dtype=float)
            cats.append(str(ca) or "-")
            samples.append(v[np.isfinite(v)])
        return {"categories": cats, "samples": samples}
    pts, grid = prep.grid(feature)
    pts = _in_wafer(pts, wafer)
    if by == "Wafer":
        groups = pts.groupby(["LOTID", "WAFERID"], observed=True)
        label = lambda k: wafer_label(*k)  # noqa: E731
    elif by == "Die":
        groups = pts.groupby(["LOTID", "WAFERID", "XINDEX", "YINDEX"], observed=True)
        label = lambda k: die_label(k)  # noqa: E731
    else:
        choices = series_choices(grid)
        if series is None and choices:
            series = (choices[0][0], choices[0][1])
        if series is None:
            return {"categories": [], "samples": []}
        cells = grid.series_cells(series[0], series[1])
        cats, samples = [], []
        for r, c in cells:
            v = pts.loc[(pts["ROW"] == r) & (pts["COL"] == c), "value"].to_numpy(dtype=float)
            cats.append(("C%d" % c) if series[0] == "row" else ("R%d" % r))
            samples.append(v[np.isfinite(v)])
        return {"categories": cats, "samples": samples}
    cats, samples, keys = [], [], []
    for k, g in groups:
        v = g["value"].to_numpy(dtype=float)
        cats.append(label(k))
        keys.append(tuple(k))
        samples.append(v[np.isfinite(v)])
    return {"categories": cats, "samples": samples, "keys": keys}     # keys: named again on a rename (D-49)


def _scatter_job(ctx: Any, prep: Any, fx: str, fy: str, color_by: str, wafer: Any, fit: bool) -> Dict[str, Any]:
    import numpy as np
    from semlab.data import die_aggregate
    book = label_book()                 # the display names the groups below are made with (D-49)
    df = _in_wafer(prep.df, wafer)
    same = prep.group_of.get(fx) is prep.group_of.get(fy)
    if same:
        sub = df.loc[np.isfinite(df[fx].to_numpy(dtype=float)) & np.isfinite(df[fy].to_numpy(dtype=float))]
        level = "points"
    else:
        sub = _die_means(df, [fx, fy], "mean")
        level = "die means (the features are measured at different locations)"
    x = sub[fx].to_numpy(dtype=float)
    y = sub[fy].to_numpy(dtype=float)
    wkeys, wcode = [], None             # D-49: the wafers of the points, named again on a rename
    if color_by == "Wafer":
        pairs = list(zip(sub["LOTID"].astype(str), sub["WAFERID"].astype(str)))
        code_of = {}                     # type: Dict[Tuple[str, str], int]
        wcode = [code_of.setdefault(p, len(code_of)) for p in pairs]
        wkeys = list(code_of)
        names = [wafer_label(*k) for k in wkeys]
        groups = [names[c] for c in wcode]
    elif color_by == "Die":
        groups = [xy_label(a, b) for a, b in zip(sub["XINDEX"], sub["YINDEX"])]
    else:
        groups = [str(r) for r in sub.get("RELATIVEID", sub["XINDEX"])] if same else None
    ok = np.isfinite(x) & np.isfinite(y)
    note = ""
    if fit and ok.sum() >= 3:
        r = np.corrcoef(x[ok], y[ok])[0, 1]
        slope = np.polyfit(x[ok], y[ok], 1)[0]
        note = "R2 = %.3f   n = %d   slope %+.3g" % (r * r, int(ok.sum()), slope)
    return {"x": x, "y": y, "groups": groups, "level": level, "n": int(ok.sum()), "annotation": note,
            "wkeys": wkeys, "wcode": wcode, "named": book}


def _diagram_job(ctx: Any, prep: Any, feature: str, die: Any) -> Dict[str, Any]:
    pts, grid = prep.grid(feature)
    if die is None:
        if not len(pts):
            return {"n": 0}
        r = pts.iloc[0]
        die = (str(r["LOTID"]), str(r["WAFERID"]), int(r["XINDEX"]), int(r["YINDEX"]))
    p = pts.loc[(pts["LOTID"] == die[0]) & (pts["WAFERID"] == die[1]) & (pts["XINDEX"] == die[2])
                & (pts["YINDEX"] == die[3])]
    return {"die": die, "x": p["XLOCAL"].to_numpy(), "y": p["YLOCAL"].to_numpy(), "row": p["ROW"].to_numpy(),
            "col": p["COL"].to_numpy(), "values": p["value"].to_numpy(), "n": int(len(p)),
            "grid": "%d rows x %d columns" % (grid.n_rows, grid.n_cols)}


# ------------------------------------------------------------------------------------ the tab

class Tab(TabBase):
    name = "features"
    title = "Features"

    def __init__(self, app: Any, frame: Any) -> None:
        super(Tab, self).__init__(app, frame)
        self.prep = None            # type: Any
        self.view = "map"
        self.opts = {"statistic": "Mean", "series": None, "scope": "Current wafer", "per_wafer": False,
                     "by": "Wafer", "color_by": "Wafer", "fit": True, "show_tem": False}
        self.chart_info = {"kind": None, "n": 0, "title": "", "message": ""}
        self.diagram_info = {"n_points": 0, "die": None}
        self.last = {}              # type: Dict[str, Any]
        self.choices = []           # type: List[Tuple[str, int, int]]
        self.message = ""
        self.charts = {}            # type: Dict[str, Any]
        self.map_keys = {}          # type: Dict[Tuple[int, int, int], Any]   (map index, x, y) -> die
        self.feature_items = []     # type: List[Tuple[str, str]]
        # small multiples: a grid of charts per view ("map": one per wafer, "across": one per feature)
        self.multi_hosts = {}       # type: Dict[str, Any]
        self.multi_pool = {}        # type: Dict[str, List[Any]]
        self.multi_n = {"map": 0, "across": 0}
        self.multi_titles = []      # type: List[str]
        self._multi_layout = None   # (cols, rows, inner height, w, h) of the wafer maps' last layout
        self.tem_note = ""
        self.main_feature = None    # type: Optional[str]   D-32: tagged "TEM", Show TEM on it by default
        self.labels = {}            # type: Dict[str, str]  group key -> label_groups' words
        self.holes = {}             # type: Dict[str, Tuple[int, List[str]]]  D-35: feature -> (empty cells, notes)
        self._show_tem_set = False  # the user set Show TEM: the default no longer applies

    # ------------------------------------------------------------------ building

    def build_content(self) -> None:
        f = self.frame
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        # every section is a Card (D-24): Features and Positions in die on the left, the chart on the right
        # D-55 (W7-ui-layout-stable): the column has a width of its own; it followed the diagram card's title ("Die
        # LOT01 / W01_LE (0, 1)   600 points   grid 30 rows x 20 columns"): 382 px before data, 559 with, 566 under
        # Rows, and the chart pane beside it was laid out again each time (walk3 1280 05-features-a / 08-no-row)
        left = self.left = ttk.Frame(f, padding=(0, 0, card_gap(), 0), width=theme.px(LEFT_W))
        left.grid(row=0, column=0, sticky="nsw")
        left.grid_propagate(False)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        # the position diagram grows with the pane, and keeps room to draw: at 1280x775 it read "Too small"
        # at 104 px under a 14-row list (W3-ui-tabs-f walk1); the list asks for 8 rows and grows
        left.rowconfigure(1, weight=1, minsize=theme.px(DIAGRAM_MIN))
        self.cards = {}     # type: Dict[str, Card]
        fc = self.cards["features"] = grid_card(Card(left, "Features"), 0, first_row=True)
        fc.body.columnconfigure(0, weight=1)
        fc.body.rowconfigure(0, weight=1)
        self.flist = SearchList(fc.body, checkable=True, extra_title="Location group", height=8,
                                extra_width=118, extra_tip=self._group_tip, hscroll=True,
                                on_current=self._feature_clicked, on_checked=self._checked_changed)
        self.flist.grid(row=0, column=0, sticky="nsew")
        self.by_group = tk.BooleanVar(value=True)
        ttk.Checkbutton(fc.body, text="Group by location", variable=self.by_group,
                        command=self._fill_features).grid(row=1, column=0, sticky="w", pady=(4, 0))
        dc = self.cards["diagram"] = grid_card(Card(left, "Positions in die"), 1)
        dc.body.columnconfigure(0, weight=1)
        dc.body.rowconfigure(0, weight=1)
        # "Die LOT01 / W01_LE (0, 1)" once a die is drawn, cut to the card (D-55); the points and the grid in its tooltip
        dc.title_label.pack_forget()
        self.diagram_title = CutLabel(dc.head, text="Positions in die", style="CardTitle.TLabel", font="TkHeadingFont",
                                      cut="middle")
        self.diagram_title.pack(side="left", fill="x", expand=True)
        dc.title_label = self.diagram_title
        self.diagram_facts = ""
        self.diagram_title.tip.text_of = lambda e=None: "\n".join(s for s in (
            self.diagram_title.whole_text if self.diagram_title.is_cut() else "",
            self.diagram_facts) if s) or None
        self.diagram_host = ttk.Frame(dc.body, width=theme.px(260), height=theme.px(190))
        self.diagram_host.grid(row=0, column=0, sticky="nsew")
        self.diagram_host.grid_propagate(False)
        cc = self.cards["chart"] = Card(f, "")
        cc.grid(row=0, column=1, sticky="nsew")
        right = cc.body
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        self.views = Segmented(cc.head, VIEWS, value=self.view, on_change=self.act_set_view)
        self.views.pack(side="left")                  # the view switch is the card's title line
        cc.head.grid(row=0, column=0, sticky="ew", pady=(0, theme.px(theme.CARD_PAD) // 2))
        mb = ttk.Menubutton(cc.actions, text="Chart")
        menu = tk.Menu(mb, tearoff=0)
        menu.add_command(label="Export PNG...", command=lambda: self.act_export_png())
        menu.add_command(label="Copy data", command=lambda: self.act_copy_data())
        menu.add_cascade(label="Plot size for this chart",
                         menu=self.app.chart_size_menu(menu, lambda: self.charts.get(self.view)))
        mb.configure(menu=menu)
        mb.pack(side="left")
        self.chart_menu = mb
        # W6-ui-small item 4: the view buttons give way to the drop-down: on a card narrower than both they go on
        # a second line (walk45d: at 1280x775 at 125 % "Scatter" ran under "Chart")
        cc.head.bind("<Configure>", lambda e=None: self._fit_views(), add="+")
        self.chart_host = ttk.Frame(right)
        self.chart_host.grid(row=0, column=0, sticky="nsew")
        self.chart_host.columnconfigure(0, weight=1)
        self.chart_host.rowconfigure(0, weight=1)
        self.options_bar = ttk.Frame(right, padding=(0, theme.px(6), 0, 0))
        self.options_bar.grid(row=1, column=0, sticky="ew")
        # D-55: the Rows condition and the selection in two cells of their own, each cut with its whole in a tooltip
        # (one label moved "Selection" by the width of "Rows: RECIPE = A" and asked the card for its width)
        sl = self.selection_line = ttk.Frame(right)
        sl.grid(row=2, column=0, sticky="ew", pady=(theme.px(4), 0))
        sl.columnconfigure(0, weight=1, uniform="sel")
        sl.columnconfigure(1, weight=2, uniform="sel")
        self.rows_said = CutLabel(sl, text="", style="Muted.TLabel")
        self.rows_said.grid(row=0, column=0, sticky="ew")
        self.selection = CutLabel(sl, text="", style="Muted.TLabel")
        self.selection.grid(row=0, column=1, sticky="ew", padx=(theme.px(8), 0))
        self._build_options()
        self.subscribe("datasets", lambda **kw: self.tracker.changed(frozenset(["*"])))
        self.subscribe("project", lambda **kw: self.tracker.changed(frozenset(["*"])))
        self.subscribe("main_feature", lambda **kw: self.tracker.changed(frozenset(["alignment"])))
        for i, (v, _) in enumerate(VIEWS):
            self.frame.bind_all("<Key-%d>" % (i + 1), lambda e, v=v: self._key_view(e, v), add="+")
        self.frame.bind_all("<Control-f>", lambda e: self.flist.focus_filter() if self.visible else None, add="+")
        self.app.when_ready(self._build_charts)

    def _fit_views(self) -> None:
        """The view buttons on as many lines as the title line leaves them beside the Chart drop-down."""
        card = self.cards["chart"]
        w = card.head.winfo_width()
        if w <= 1:
            return
        # the busy words ("Updating...", E-375) come in before the buttons while a chart updates: their room is kept
        # always, so the buttons do not jump between one line and two at each update
        import tkinter.font as tkfont
        busy = tkfont.nametofont("TkDefaultFont").measure(BUSY_TEXT) + theme.px(14)     # the interface size counts
        room = w - card.actions.winfo_reqwidth() - card.title_label.winfo_reqwidth() - theme.px(8) - busy
        self.views.reflow(max(1, room))

    def _key_view(self, e: Any, view: str) -> None:
        if self.visible and not isinstance(e.widget, (ttk.Entry, tk.Entry, ttk.Combobox)):
            self.act_set_view(view)

    def _build_options(self) -> None:
        b = self.options_bar
        self.opt_vars = {}          # type: Dict[str, Any]
        self.opt_frames = {}        # type: Dict[str, ttk.Frame]

        def combo(parent: Any, label: str, key: str, values: List[str], width: int = 12) -> ttk.Combobox:
            ttk.Label(parent, text=label).pack(side="left", padx=(0, 4))
            var = tk.StringVar(value=self.opts[key] or "")
            cb = ttk.Combobox(parent, textvariable=var, values=values, state="readonly", width=width)
            cb.pack(side="left", padx=(0, theme.px(12)))
            cb.bind("<<ComboboxSelected>>", lambda e: self.act_set_option(**{key: var.get()}))
            self.opt_vars[key] = var
            return cb

        fm = ttk.Frame(b)
        combo(fm, "Statistic", "statistic", STATS)
        fa = ttk.Frame(b)
        far = ttk.Frame(fa)
        far.pack(side="top", anchor="w")
        self.series_combo = combo(far, "Series", "series", [], 14)
        combo(far, "Scope", "scope", SCOPES, 13)
        pv = tk.BooleanVar(value=False)
        ttk.Checkbutton(far, text="One line per wafer", variable=pv,
                        command=lambda: self.act_set_option(per_wafer=pv.get())).pack(side="left")
        self.opt_vars["per_wafer"] = pv
        tv = tk.BooleanVar(value=False)
        self.show_tem_check = ttk.Checkbutton(far, text="Show TEM", variable=tv,
                                              command=lambda: self.act_set_option(show_tem=tv.get()))
        self.show_tem_check.pack(side="left", padx=(theme.px(12), 0))
        self.opt_vars["show_tem"] = tv
        # the note goes on its own line, shown only when there is one: at the end of the row it ran off
        # the window at 1280x775 (walk, W3-ui-cloak)
        # D-55: its line is kept (empty or not), so the chart above does not move when a note comes
        self.tem_note_label = CutLabel(fa, text="", style="Muted.TLabel")
        self.tem_note_label.pack(side="top", fill="x", pady=(theme.px(2), 0))
        fd = ttk.Frame(b)
        combo(fd, "By", "by", BY)
        fs = ttk.Frame(b)
        combo(fs, "Colour by", "color_by", COLOR_BY)
        fv = tk.BooleanVar(value=True)
        ttk.Checkbutton(fs, text="Fit line and R2", variable=fv,
                        command=lambda: self.act_set_option(fit=fv.get())).pack(side="left")
        self.opt_vars["fit"] = fv
        ttk.Label(fs, text="x and y: the first two checked features", style="Muted.TLabel").pack(side="left",
                                                                                               padx=theme.px(12))
        self.opt_frames = {"map": fm, "across": fa, "distribution": fd, "scatter": fs}

    def _build_charts(self) -> None:
        from semlab.plot import BoxChart, DieMap, LineChart, ScatterChart, WaferMap
        host = self.chart_host
        self.charts = {"map": WaferMap(host), "across": LineChart(host), "distribution": BoxChart(host),
                       "scatter": ScatterChart(host)}
        for c in self.charts.values():
            c.set_empty_message("Pick a SEM dataset above")
        for kind in ("map", "across"):
            self.multi_hosts[kind] = ttk.Frame(host)
            self.multi_pool[kind] = []
        # the wafer maps sit in a canvas that scrolls when they do not fit at MAP_CELL_W x MAP_CELL_H
        mh = self.multi_hosts["map"]
        mh.columnconfigure(0, weight=1)
        mh.rowconfigure(0, weight=1)
        self.multi_canvas = tk.Canvas(mh, highlightthickness=0, borderwidth=0,
                                      background=theme.COLORS.get("panel", "white"))
        self.multi_canvas.grid(row=0, column=0, sticky="nsew")
        self.multi_scroll = ttk.Scrollbar(mh, orient="vertical", command=self.multi_canvas.yview)
        self.multi_canvas.configure(yscrollcommand=self.multi_scroll.set)
        # D-55 (R-207): the bar's column keeps its width, so the maps' width does not change when it comes and goes
        mh.columnconfigure(1, minsize=self.multi_scroll.winfo_reqwidth())
        self.multi_inner = ttk.Frame(self.multi_canvas)
        self._multi_item = self.multi_canvas.create_window(0, 0, window=self.multi_inner, anchor="nw")
        self._multi_layout = None       # (cols, rows, inner height, canvas size) of the last layout
        self.multi_canvas.bind("<Configure>", lambda e: self._layout_maps(), add="+")
        self.charts["map"].on_select(lambda xy: self._map_picked(xy, 0))
        self.diagram = DieMap(self.diagram_host, width=theme.px(260), height=theme.px(210))
        self.diagram.place(relwidth=1.0, relheight=1.0)
        self.diagram.set_empty_message("No die picked")
        self._show_view()
        if self.visible:
            self.refresh(frozenset(["*"]))
        else:
            self.tracker.changed(frozenset(["*"]))

    # ------------------------------------------------------------------ refreshing

    def refresh(self, changed: Any) -> None:
        if not self.charts:
            return
        st = self.app.state
        if st.sem_dataset is None:
            self.prep = None
            self.rows_some()
            self._message("Pick a SEM dataset above")
            return
        # D-48: the scope's Rows condition is part of what the table is read for
        want = (st.sem_dataset, st.carearea, scope_key(self.app))
        if self.prep is None and self.no_rows_text() and self.__dict__.get("_failed_for") == want \
                and "*" not in changed:
            return                      # the condition keeps no row: said until it changes
        have = None if self.prep is None else (self.prep.dataset_id, self.prep.carearea,
                                               where_key(prep_where(self.prep)))
        if have != want or "*" in changed:
            self._busy(True)
            self.rows_some()
            self.app.prepared(self._prepared, key=self.key("table"),
                              on_error=lambda exc, t, w=want: self._prepare_failed(exc, w))
            return
        if "tem_dataset" in changed or "alignment" in changed:
            self._read_main()
        self._update_all()

    def no_rows_host(self) -> Any:
        """D-48: the "no row" note sits in the chart card (W6-ui-after-scope: one card, never across two)."""
        return self.cards["chart"].body

    def _prepare_failed(self, exc: BaseException, want: Any) -> None:
        """D-48: a condition that keeps no row is the tab's empty state with "Change rows..."; any other failure
        as before."""
        self._failed_for = want
        if self.rows_none(exc):
            self.prep = None             # never the rows of another condition (D11): the list, the die and the
            self.feature_items = []      # line under the charts go too
            self.holes = {}
            self.flist.set_items([], keep_state=True)
            self.diagram.clear()
            self.diagram.show_message("No row kept")
            self.diagram_title.configure(text="Positions in die")
            self.diagram_info = {}
            self.last = {}
            self.selection.configure(text="")
            self.rows_said.configure(text="")
            self.diagram_facts = ""
            self._busy(False)
            # the note in the chart card says it once (D-55 item 14: the chart under it said it a second time)
            self._message("")
            self.message = str(exc)
            return
        self._message("Cannot load the dataset: %s" % exc, "error")

    def _prepared(self, prep: Any) -> None:
        self.rows_some()
        self.prep = prep
        self._fill_features()
        self._read_main()
        saved = self.app.settings.get("features.%s.checked" % prep.dataset_id) or []
        self.flist.set_checked([f for f in saved if f in prep.features])
        view = self.app.settings.get("features.%s.view" % prep.dataset_id)
        if view in dict(VIEWS):
            self.view = view
            self.views.set(view)
            self._show_view()
        st = self.app.state
        if st.feature not in prep.features:
            first = prep.groups[0].features[0] if prep.groups else (prep.features[0] if prep.features else None)
            st.set(feature=first)
        if st.die is None or tuple(st.die) not in set(prep.dies):
            w = st.wafer
            dies = [d for d in prep.dies if w is None or (d[0], d[1]) == tuple(w)]
            if dies:
                first = (dies[0][0], dies[0][1])
                dies = [d for d in dies if (d[0], d[1]) == first]
                st.set(die=min(dies, key=lambda d: (abs(d[2]) + abs(d[3]), d[2], d[3])))
        self.flist.set_current(st.feature)
        self._update_all()

    def _fill_features(self) -> None:
        p = self.prep
        if p is None:
            return
        items = [(f, p.group_of[f].name if f in p.group_of else "-") for f in p.features]
        if self.by_group.get():
            order = {g.name: i for i, g in enumerate(p.groups)}
            items.sort(key=lambda t: (order.get(t[1], 999), t[0]))
        self.feature_items = items
        # D-31 words under the header "Location group" (the owner asked what G1 and G2 mean)
        words = {g.name: group_words(g, p, self.labels) for g in p.groups}
        # D-35: a feature with a few empty cells stays in its group; its row says how many, the hover why
        self.holes = feature_holes(p.groups)
        # D-32: a small "TEM" tag beside the main feature
        self.flist.set_items([(f, f + ("   TEM" if f == self.main_feature else "")
                               + ("   (%s empty)" % "{:,}".format(self.holes[f][0]) if f in self.holes else ""),
                               words.get(g, "one value per die"))
                              for f, g in items], keep_state=True)

    # ------------------------------------------------------------------ main feature (D-32)

    def _read_main(self) -> None:
        """The main feature of the TEM dataset in the care area, and the group words (label_groups)."""
        st = self.app.state
        if self.prep is None or self.app.ws is None:
            return
        self.submit(_main_and_labels_job, self.app.ws, self.prep, st.tem_dataset, name="Reading the main feature",
                    view="main", on_done=self._main_in)

    def _main_in(self, r: Dict[str, Any]) -> None:
        self.main_feature = r.get("main")
        self.labels = r.get("labels") or {}
        self._fill_features()
        self._default_show_tem()

    def _default_show_tem(self, update: bool = True) -> bool:
        """"Show TEM" is on by default for the main feature and off for the others, until the user sets it.
        Returns whether it changed."""
        if self._show_tem_set:
            return False
        on = bool(self.main_feature) and self.app.state.feature == self.main_feature
        if on == bool(self.opts["show_tem"]):
            return False
        self.opts["show_tem"] = on
        self.opt_vars["show_tem"].set(on)
        if update and self.view == "across" and self.prep is not None and self.charts:
            self._update_view()
        return True

    def _group_tip(self, feature: str) -> Optional[str]:
        if self.prep is None:
            return None
        tip = group_tip(self.prep.group_of.get(feature), self.prep)
        h = getattr(self, "holes", {}).get(feature)
        if h:
            tip = "\n".join([t for t in (tip,) if t] + list(h[1]))
        return tip

    def _update_all(self) -> None:
        if self.prep is None or not self.charts:
            return
        st = self.app.state
        if st.feature is None:
            self._message("Pick a feature on the left")
            return
        self._update_view()
        self._update_diagram()

    def _busy(self, on: bool) -> None:
        for c in self.charts.values():
            chart_busy(c, on)

    def _message(self, text: str, kind: str = "info") -> None:
        self.message = text
        self.chart_info = {"kind": self.view, "n": 0, "title": "", "message": text}
        if any(self.multi_n.values()):
            self.multi_n = {"map": 0, "across": 0}
            self.multi_titles = []
            self._show_view()
        for c in self.charts.values():
            chart_busy(c, False)
            c.show_message(text, kind)

    def _multiples(self, kind: str, n: int) -> List[Any]:
        """`n` charts of the view in a grid in the chart pane (small multiples), created once and
        reused; n = 0 goes back to the view's single chart."""
        from semlab.plot import LineChart, WaferMap
        host = self.multi_inner if kind == "map" else self.multi_hosts[kind]
        pool = self.multi_pool[kind]
        while len(pool) < n:
            c = (WaferMap if kind == "map" else LineChart)(host, width=theme.px(240), height=theme.px(160))
            if kind == "map":
                c.on_select(lambda xy, i=len(pool): self._map_picked(xy, i))
            pool.append(c)
        same = self.multi_n.get(kind) == n and self._multi_layout is not None
        self.multi_n[kind] = n
        if kind == "map":
            if same:
                # the same wafers laid out already (a Rows or care-area change redraws them): no new layout,
                # whose update_idletasks held Tk 30-45 ms (W6-ui-scope-rows probe_slow)
                return pool[:n]
            self._multi_layout = None
            self._show_view()
            self.multi_hosts[kind].update_idletasks()      # the canvas' size for the columns
            self._layout_maps()
            return pool[:n]
        cols = 1
        rows = n
        for i in range(max(len(pool), 8)):
            host.columnconfigure(i, weight=1 if i < cols else 0, uniform="m" if i < cols else "")
            host.rowconfigure(i, weight=1 if i < rows else 0, uniform="m" if i < rows else "")
        for i, c in enumerate(pool):
            if i < n:
                c.grid(row=i // cols, column=i % cols, sticky="nsew", padx=theme.px(2), pady=theme.px(2))
            else:
                c.grid_remove()
        self._show_view()
        return pool[:n]

    @staticmethod
    def map_grid(n: int, w: int, h: int, cw: int, ch: int) -> Tuple[int, int, bool]:
        """(columns, rows, scrolls) for `n` wafer maps in a w x h pane, each cell at least cw x ch: of the
        column counts whose cells are cw wide and whose rows all fit at ch high, the one with the largest
        smaller side; when none fits, as many columns as are cw wide and the rows scroll."""
        if n <= 0:
            return 0, 0, False
        most = max(1, min(n, w // max(1, cw)))
        best = None
        for cols in range(1, most + 1):
            rows = int(math.ceil(n / float(cols)))
            if h // rows < ch:
                continue
            side = min(w // cols, h // rows)
            if best is None or side > best[0]:
                best = (side, cols, rows)
        if best is not None:
            return best[1], best[2], False
        return most, int(math.ceil(n / float(most))), True

    def _layout_maps(self) -> None:
        """Grid the wafer maps of "All wafers" in the canvas: the columns `map_grid` picks for its size, the
        inner frame as wide as the canvas and as high as the rows need (the scroll bar only then)."""
        n = self.multi_n.get("map", 0)
        cv = self.multi_canvas
        w, h = cv.winfo_width(), cv.winfo_height()
        if n <= 0 or w <= 1 or h <= 1:
            return
        P = theme.px
        cols, rows, scrolls = self.map_grid(n, w, h, P(MAP_CELL_W), P(MAP_CELL_H))
        inner_h = max(h, rows * P(MAP_CELL_H)) if scrolls else h
        key = (cols, rows, inner_h, w, h)
        if key == self._multi_layout:
            return
        self._multi_layout = key
        host, pool = self.multi_inner, self.multi_pool["map"]
        for i in range(max(len(pool), 8)):
            host.columnconfigure(i, weight=1 if i < cols else 0, uniform="m" if i < cols else "")
            host.rowconfigure(i, weight=1 if i < rows else 0, uniform="m" if i < rows else "")
        for i, c in enumerate(pool):
            if i < n:
                c.grid(row=i // cols, column=i % cols, sticky="nsew", padx=P(2), pady=P(2))
            else:
                c.grid_remove()
        cv.itemconfigure(self._multi_item, width=w, height=inner_h)
        cv.configure(scrollregion=(0, 0, w, inner_h))
        if scrolls:
            self.multi_scroll.grid(row=0, column=1, sticky="ns")
        else:
            self.multi_scroll.grid_remove()
            cv.yview_moveto(0.0)

    def _update_view(self) -> None:
        st = self.app.state
        p, feat, view = self.prep, st.feature, self.view
        chart = self.charts[view]
        # only the view drawn now is busy: the others, marked when the table was asked for (`_busy(True)`), are
        # drawn when shown, and kept "Updating..." in the card's title line with no job running (walk3 of W6-ui-small)
        for v, c in self.charts.items():
            if v != view:
                chart_busy(c, False)
        chart_busy(chart, True)
        o = self.opts
        err = lambda exc, t: self._message("%s: %s" % (dict(VIEWS)[view], exc), "error")  # noqa: E731
        if view == "map":
            self.submit(_map_job, p, feat, o["statistic"], st.wafer, self.app.ws, self.app.tem_cache, st.tem_dataset,
                        name="Wafer map", view="map", on_done=self._map_done, on_error=err)
        elif view == "across":
            tem = (self.app.ws, self.app.tem_cache, st.tem_dataset) if o["show_tem"] and st.tem_dataset is not None \
                else None
            if o["show_tem"] and st.tem_dataset is None:
                self._set_tem_note("Show TEM: pick a TEM dataset above")
            feats = self._multiple_features()
            if len(feats) > 1:
                self.submit(_across_multi_job, p, feats, o["series"], o["scope"], st.wafer, st.die, o["per_wafer"],
                            tem, name="Across structures", view="across", on_done=self._across_multi_done,
                            on_error=err)
            else:
                self.submit(_across_job, p, feat, o["series"], o["scope"], st.wafer, st.die, o["per_wafer"], tem,
                            name="Across structures", view="across", on_done=self._across_done, on_error=err)
        elif view == "distribution":
            self.submit(_distribution_job, p, feat, o["by"], st.wafer, o["series"], name="Distribution",
                        view="distribution", on_done=self._dist_done, on_error=err)
        else:
            checked = self.flist.checked()
            pair = (checked + [feat])[:2] if len(checked) < 2 else checked[:2]
            if len(pair) < 2 or pair[0] == pair[1]:
                chart_busy(chart, False)
                self._set_info("scatter", 0, "", "Check two features on the left for the scatter")
                chart.show_message("Check two features on the left for the scatter")
                return
            self.submit(_scatter_job, p, pair[0], pair[1], o["color_by"], st.wafer, o["fit"], name="Scatter",
                        view="scatter", on_done=lambda r: self._scatter_done(r, pair), on_error=err)

    def _multiple_features(self) -> List[str]:
        """Small multiples of Across structures: the current feature and the checked ones of its
        location group, at most 6 (ui.md 4); a single feature otherwise."""
        p, feat = self.prep, self.app.state.feature
        g = p.group_of.get(feat) if p is not None else None
        if g is None:
            return [feat]
        same = [f for f in self.flist.checked() if p.group_of.get(f) is g]
        if not same or same == [feat]:
            return [feat]
        out = [feat] + [f for f in same if f != feat] if feat in same else same
        return out[:MAX_MULTIPLES]

    def _set_tem_note(self, text: str) -> None:
        self.tem_note = text
        self.tem_note_label.configure(text=text)

    def _set_info(self, kind: str, n: int, title: str, message: str = "") -> None:
        self.chart_info = {"kind": kind, "n": n, "title": title, "message": message}
        self.message = message

    def on_show(self) -> None:
        r, self._map_waiting = getattr(self, "_map_waiting", None), None
        if r is not None:           # the switch paints first, the map in the next event
            self.debounce("map_late", 1, lambda: self._map_done(r))

    def _map_done(self, r: Dict[str, Any]) -> None:
        if not self.visible:
            # a map that arrives after the tab was left draws when it is shown again: drawn hidden, the
            # maps of two wafers held Tk 65 ms beside the next tab's paint (test_tabs real jobs, W3-ui-tabs-e)
            self._map_waiting = r
            return
        # never in the Tk pass of another chart's draw (base.DRAW_GAP_S): it waits for the next pass
        self.draw_turn("map_late", lambda: self._map_draw(r))

    def _map_draw(self, r: Dict[str, Any]) -> None:
        if not self.visible:
            self._map_waiting = r
            return
        self._map_r = r                 # the result the slices of _map_part draw (a newer one stops them)
        self._drawn_r = ("map", r)
        c = self.charts["map"]
        chart_busy(c, False)
        feat = self.app.state.feature
        title = "%s, %s per die" % (feat, r["stat"].lower())
        mark = "   (marked: dies with TEM)" if any(r["marked"]) else ""
        wafers = r["wafers"]
        keys = r["keys"]
        if r.get("named") is not label_book():
            # D-49: the dies' hover words name the wafer by its display name of now (a rename draws this again)
            r["labels"] = [die_label(k) for k in keys]
            r["named"] = label_book()
        if len(wafers) > 1:
            # "All wafers": a small map per wafer, each named by its own title, one shared colour scale
            maps = self._multiples("map", len(wafers))
            self.multi_titles = [wafer_label(*w) for w in wafers]
            self.map_keys = {}
            for wi in range(len(wafers)):
                for j in range(len(keys)):
                    if r["wafer_of"][j] == wi:
                        self.map_keys[(wi, int(r["xi"][j]), int(r["yi"][j]))] = keys[j]
            # one wafer's map per Tk slice: two maps drawn in one callback held Tk 35-54 ms with jobs
            # running (W3-ui-tabs-f probe_gaps); a newer result restarts the chain (same debounce name)
            self.debounce("map_part", 1, lambda: self._map_part(r, maps, 0))   # after the grid's layout
            title += ", %d wafers, one colour scale%s" % (len(wafers), mark)
        else:
            self.multi_titles = []
            if self.multi_n["map"]:
                self._multiples("map", 0)
            one = OneRender(c)
            one.set_title(title + mark)
            one.set_dies(r["xi"], r["yi"], r["values"], labels=r["labels"], marked=r["marked"])
            one.done()
            self.map_keys = {(0, int(x), int(y)): k for x, y, k in zip(r["xi"], r["yi"], keys)}
        self._select_on_maps()
        self.last = {"header": ["die", feat], "rows": list(zip(r["labels"], r["values"].tolist()))}
        self._set_info("map", len(keys), title)
        self._selection_text()

    def _map_part(self, r: Dict[str, Any], maps: List[Any], wi: int, tries: int = 0) -> None:
        """Draw the map of wafer `wi` of an "All wafers" result, then ask for the next in a slice of its own."""
        if getattr(self, "_map_r", None) is not r:
            return
        if wi >= len(maps) or not self.visible:
            if wi < len(maps):
                self._map_waiting = r       # left before the last map: drawn whole when shown again
            return
        m = maps[wi]
        if m.winfo_width() <= 1 and tries < 20:
            # not laid out yet: a render now draws at the requested size and again at the real one
            # (31-33 ms each with jobs running, W3-ui-tabs-f probe_gaps)
            self.debounce("map_part", 5, lambda: self._map_part(r, maps, wi, tries + 1))
            return
        w = r["wafers"][wi]
        idx = [j for j in range(len(r["keys"])) if r["wafer_of"][j] == wi]
        chart_busy(m, False)
        one = OneRender(m)          # title and dies in one render (W3-ui-tabs-e, chart.batch since E-217)
        title_tip(m)                # D-49: a long display name is cut by the chart, whole in this tooltip
        one.set_title(wafer_label(*w))
        one.set_dies(r["xi"][idx], r["yi"][idx], r["values"][idx], labels=[r["labels"][j] for j in idx],
                     marked=[r["marked"][j] for j in idx], vmin=r["vmin"], vmax=r["vmax"])
        one.done()
        self._select_on_maps()
        if wi + 1 < len(maps):
            self.debounce("map_part", 1, lambda: self._map_part(r, maps, wi + 1))

    def _select_on_maps(self) -> None:
        die = self.app.state.die
        at = next((k for k, v in self.map_keys.items() if die is not None and v == tuple(die)), None)
        maps = self.multi_pool.get("map", [])[:self.multi_n["map"]] if self.multi_n["map"] else [self.charts["map"]]
        for wi, m in enumerate(maps):
            m.set_selected((at[1], at[2]) if at is not None and at[0] == wi else None)

    def _line_series(self, r: Dict[str, Any]) -> List[Any]:
        from semlab.plot import LineSeries
        lines = []
        for ln in r["lines"]:
            if ln.get("mean"):
                lines.append(LineSeries(name="mean of the dies shown", y=ln["y"], color=MEAN_COLOR, width=2.5,
                                        emphasis=True))
            elif ln.get("tem"):
                lines.append(LineSeries(name=ln["name"] + ("" if ln.get("die") else " (right axis)"), y=ln["y"],
                                        color=TEM_DIE_COLOR if ln.get("die") else TEM_COLOR,
                                        width=1.6 if ln.get("die") else 2.2, emphasis=True, dashed=bool(ln.get("die")),
                                        axis="right", keep_in_legend=True))
            else:
                emph = ln["emphasis"]
                key = ln.get("key")         # D-49: named by the display names of now (a rename draws this again)
                name = ln["name"] if key is None else (wafer_label(*key) if len(key) == 2 else die_label(key))
                lines.append(LineSeries(name=name, y=ln["y"],
                                        color=theme.COLORS["accent"] if emph else (DIE_GREY if ln["grey"] else None),
                                        width=2.0 if emph else (0.8 if ln["grey"] else 1.6), emphasis=emph))
        return lines

    def _series_shown(self, r: Dict[str, Any]) -> None:
        self.choices = r["choices"]
        labels = ["%s %d (%d)" % ("Row" if a == "row" else "Col", i, n) for a, i, n in self.choices]
        self.series_combo.configure(values=labels)
        a, i = r["series"]
        self.opt_vars["series"].set(next((l for l, (aa, ii, _) in zip(labels, self.choices) if (aa, ii) == (a, i)), ""))
        self._set_tem_note(r.get("tem_note", "") if self.opts["show_tem"] else "")

    def _across_title(self, r: Dict[str, Any], feature: str) -> str:
        a, i = r["series"]
        return "%s along %s %d (%d positions, %d dies)%s" % (
            feature, "row" if a == "row" else "column", i, len(r["categories"]), r["n_dies"],
            ", TEM on the right axis" if r.get("n_tem") else "")

    def _across_done(self, r: Dict[str, Any]) -> None:
        c = self.charts["across"]
        chart_busy(c, False)
        if self.multi_n["across"]:
            self._multiples("across", 0)
        self.multi_titles = []
        self._drawn_r = ("across", r)
        if "message" in r:
            c.show_message(r["message"])
            self._set_info("across", 0, "", r["message"])
            return
        self._series_shown(r)
        title = self._across_title(r, self.app.state.feature)
        with c.batch():                 # one render (E-217)
            c.set_series(self._line_series(r), categories=r["categories"], band=r["band"])
            c.set_title(title)
            c.set_axis_labels("position", self.app.state.feature)
        M = r["matrix"]
        self.last = {"header": ["die"] + r["categories"],
                     "rows": [[die_label(k)] + M[j].tolist() for j, k in enumerate(r["keys"])]}
        self._set_info("across", len(r["lines"]), title)

    def _across_multi_done(self, res: Dict[str, Any]) -> None:
        """Small multiples sharing the x axis: one chart per checked feature of the group, stacked."""
        chart_busy(self.charts["across"], False)
        rs = [r for r in res["multi"] if "message" not in r]
        if not rs:
            self._across_done(res["multi"][0])
            return
        charts = self._multiples("across", len(rs))
        self._drawn_r = ("across_multi", res)
        self._series_shown(rs[0])
        self.multi_titles = []
        rows, header = [], None
        for k, (c, r) in enumerate(zip(charts, rs)):
            chart_busy(c, False)
            t = self._across_title(r, r["feature"])
            with c.batch():             # one render per chart (E-217)
                c.set_series(self._line_series(r), categories=r["categories"], band=r["band"])
                c.set_title(t)
                c.set_axis_labels("position" if k == len(rs) - 1 else "", r["feature"])
            self.multi_titles.append(t)
            header = ["feature", "die"] + r["categories"]
            rows += [[r["feature"], die_label(key)] + r["matrix"][j].tolist() for j, key in enumerate(r["keys"])]
        self.last = {"header": header or [], "rows": rows}
        a, i = rs[0]["series"]
        title = "%d features of group %s along %s %d" % (len(rs), self.prep.group_of[rs[0]["feature"]].name,
                                                         "row" if a == "row" else "column", i)
        self._set_info("across", sum(len(r["lines"]) for r in rs), title)

    def _dist_done(self, r: Dict[str, Any]) -> None:
        c = self.charts["distribution"]
        chart_busy(c, False)
        title = "%s by %s" % (self.app.state.feature, self.opts["by"].lower())
        self._drawn_r = ("distribution", r)
        keys = r.get("keys") or []
        if len(keys) == len(r["categories"]) and keys:      # D-49: wafers and dies by their display names of now
            r["categories"] = [wafer_label(*k) if len(k) == 2 else die_label(k) for k in keys]
        with c.batch():                 # one render (E-217)
            c.set_data(r["categories"], r["samples"])
            c.set_title(title)
        self.last = {"header": ["group", "n", "median"],
                     "rows": [(cat, len(s), float(sorted(s)[len(s) // 2]) if len(s) else None)
                              for cat, s in zip(r["categories"], r["samples"])]}
        self._set_info("distribution", len(r["categories"]), title)

    def _scatter_done(self, r: Dict[str, Any], pair: List[str]) -> None:
        c = self.charts["scatter"]
        chart_busy(c, False)
        title = "%s against %s (%s)" % (pair[1], pair[0], r["level"])
        self._drawn_r = ("scatter", (r, pair))
        if r.get("wcode") is not None and r.get("named") is not label_book():
            names = [wafer_label(*k) for k in r["wkeys"]]   # D-49: the legend's wafers by their display names
            r["groups"] = [names[k] for k in r["wcode"]]
            r["named"] = label_book()
        with c.batch():                 # data, title and labels in one render (E-217)
            c.set_data(r["x"], r["y"], groups=r["groups"] if self.opts["color_by"] != "Position" else None,
                       fit=self.opts["fit"], annotation=r["annotation"] or None)
            c.set_title(title)
            c.set_axis_labels(pair[0], pair[1])
        self.last = {"header": [pair[0], pair[1]], "rows": list(zip(r["x"].tolist(), r["y"].tolist()))}
        self._set_info("scatter", r["n"], title)

    def _update_diagram(self) -> None:
        st = self.app.state
        chart_busy(self.diagram, True)
        self.submit(_diagram_job, self.prep, st.feature, st.die, name="Position diagram", view="diagram",
                    on_done=self._diagram_done, on_error=lambda exc, t: self.diagram.show_message(str(exc), "error"))

    def _diagram_done(self, r: Dict[str, Any]) -> None:
        # never in the Tk pass of another chart's draw (base.DRAW_GAP_S): the late map, then this, held Tk 117 ms
        self.draw_turn("diagram_draw", lambda: self._diagram_draw(r))

    def _diagram_draw(self, r: Dict[str, Any]) -> None:
        d = self.diagram
        chart_busy(d, False)
        if not r["n"]:
            d.show_message("The feature has no point in this die")
            self.diagram_info = {"n_points": 0, "die": r.get("die")}
            return
        d.set_points(r["x"], r["y"], r["row"], r["col"], r["values"])
        # D-55: the die alone in the title (cut to the card), the points and the grid in its tooltip
        self.diagram_title.configure(text="Die %s" % die_label(r["die"]))
        self.diagram_facts = "%d points   grid %s" % (r["n"], r["grid"])
        self.diagram_info = {"n_points": r["n"], "die": r["die"]}

    def _selection_text(self) -> None:
        st = self.app.state
        # D-48: what is drawn is the rows the scope's Rows condition keeps; said first on the line under the charts
        w = prep_where(self.prep) if self.prep is not None else {}
        kept = ("Rows: %s" % where_text(w)) if w else ""
        self.rows_said.configure(text=kept)
        if st.die is None:
            self.selection.configure(text="")
            return
        val = next((v for lab, v in self.last.get("rows", []) if lab == die_label(st.die)), None) \
            if self.view == "map" else None
        txt = "Selection: die %s" % die_label(st.die)
        if val is not None and val == val:
            txt += "   %s %s = %.4g" % (st.feature, self.opts["statistic"].lower(), val)
        self.selection.configure(text=txt)

    def relabel(self) -> None:
        """D-49: the chart shown drawn again from the result it holds, its wafers and dies named by the display
        names of now (no job: the view's numbers are those of before), the die title and the selection line."""
        drawn = self.__dict__.get("_drawn_r")
        if drawn is not None and self.prep is not None:
            kind, r = drawn
            if kind == "map":
                self.draw_turn("map_late", lambda: self._map_draw(r))
            elif kind == "across":
                self._across_done(r)
            elif kind == "across_multi":
                self._across_multi_done(r)
            elif kind == "distribution":
                self._dist_done(r)
            elif kind == "scatter":
                self._scatter_done(*r)
        die = (getattr(self, "diagram_info", None) or {}).get("die")
        if die is not None and (getattr(self, "diagram_info", None) or {}).get("n_points"):
            self.diagram_title.configure(text="Die %s" % die_label(die))
        self._selection_text()

    def selection_text(self) -> str:
        """The line under the charts as one text (the Rows condition, then the selection)."""
        return "   ".join(s for s in (self.rows_said.whole_text, self.selection.whole_text) if s)

    # ------------------------------------------------------------------ user actions

    def _show_view(self) -> None:
        for k, c in self.charts.items():
            multi = self.multi_n.get(k, 0) > 0
            host = self.multi_hosts.get(k)
            if k == self.view and not multi:
                c.grid(row=0, column=0, sticky="nsew")
            else:
                c.grid_remove()
            if host is not None:
                if k == self.view and multi:
                    host.grid(row=0, column=0, sticky="nsew")
                else:
                    host.grid_remove()
        for k, fr in self.opt_frames.items():
            if k == self.view:
                fr.pack(side="left")
            else:
                fr.pack_forget()

    def _feature_clicked(self, key: Optional[str]) -> None:
        if key is not None and key != self.app.state.feature:
            self.app.state.set(feature=key)

    def _checked_changed(self, keys: List[str]) -> None:
        if self.prep is not None:
            self.app.settings.set("features.%s.checked" % self.prep.dataset_id, list(keys))
        if self.view in ("scatter", "across") and self.prep is not None:
            self.debounce("checked", 120, self._update_view)

    def _map_picked(self, xy: Any, index: int = 0) -> None:
        k = self.map_keys.get((index, int(xy[0]), int(xy[1]))) if xy is not None else None
        if k is not None:
            self.app.state.set(die=k)

    def test_state(self) -> Dict[str, Any]:
        labels = ["%s %d (%d)" % ("Row" if a == "row" else "Col", i, n) for a, i, n in self.choices]
        return {"dataset": self.app.state.sem_dataset, "features": list(self.feature_items),
                "current": self.app.state.feature, "checked": self.flist.checked(), "view": self.view,
                "options": dict(self.opts), "series_choices": labels, "die": self.app.state.die,
                "chart": dict(self.chart_info), "diagram": dict(self.diagram_info, px=(self.diagram.winfo_width(), self.diagram.winfo_height())),
                "selection": self.selection_text(), "message": self.message,
                "multiples": list(self.multi_titles), "tem_note": self.tem_note,
                "multiples_grid": (self._multi_layout[:2] if self._multi_layout else None),
                "multiples_scroll": bool(self.multi_n.get("map") and getattr(self, "multi_scroll", None) is not None
                                         and self.multi_scroll.winfo_manager()),
                "holes": {f: v[0] for f, v in self.holes.items()},
                "hole_tips": {f: self._group_tip(f) for f in self.holes},
                # D-48: the scope's Rows condition the table was read under; the "no row" empty state
                "table_where": prep_where(self.prep) if self.prep is not None else None,
                "table_rows": int(len(self.prep.df)) if self.prep is not None else 0,
                "no_rows": self.no_rows_text()}

    def act_set_feature(self, name: str) -> None:
        self.flist.set_current(name)
        self.app.state.set(feature=name)

    def act_check(self, names: List[str]) -> None:
        self.flist.set_checked(names, notify=True)

    def act_set_view(self, view: str) -> None:
        if view not in dict(VIEWS):
            raise KeyError(view)
        self.view = view
        if self.views.value != view:
            self.views.set(view)
        self._show_view()
        if self.prep is not None:
            self.app.settings.set("features.%s.view" % self.prep.dataset_id, view)
            self._update_view()

    def act_set_option(self, **options: Any) -> None:
        for k, v in options.items():
            if k not in self.opts:
                raise KeyError(k)
            if k == "series" and isinstance(v, str):
                parts = v.split()
                v = ("row" if parts[0].lower() == "row" else "col", int(parts[1])) if len(parts) >= 2 else None
            self.opts[k] = v
            if k == "show_tem":
                self._show_tem_set = True
            var = self.opt_vars.get(k)
            if var is not None and k != "series":
                var.set(v)
        if self.prep is not None:
            self._update_view()

    def act_pick_die(self, die: Any) -> None:
        die = tuple(die)
        if len(die) == 2 and self.prep is not None:
            w = self.app.state.wafer
            die = next(d for d in self.prep.dies if (d[2], d[3]) == die and (w is None or (d[0], d[1]) == tuple(w)))
        self.app.state.set(die=die)

    def act_move_die(self, dx: int, dy: int) -> None:
        d = self.app.state.die
        if d is None or self.prep is None:
            return
        target = (d[0], d[1], d[2] + dx, d[3] + dy)
        if target in set(self.prep.dies):
            self.app.state.set(die=target)

    def act_export_png(self, path: Optional[str] = None) -> Optional[str]:
        if path is None and not self.app.test_mode:
            path = filedialog.asksaveasfilename(parent=self.frame, defaultextension=".png",
                                                filetypes=[("PNG", "*.png")]) or None
        if path and self.charts:
            n = self.multi_n.get(self.view, 0)
            (self.multi_pool[self.view][0] if n else self.charts[self.view]).export_png(path)
            self.status("Exported %s" % path, "ok")
        return path

    def act_copy_data(self) -> str:
        rows = self.last.get("rows", [])
        fmt = lambda v: "" if v is None or (isinstance(v, float) and v != v) else str(v)  # noqa: E731
        text = "\t".join(self.last.get("header", [])) + "\n" + "\n".join("\t".join(fmt(v) for v in r) for r in rows)
        self._to_clipboard(text)
        self.status("Copied %d rows" % len(rows), "ok")
        return text

    def _to_clipboard(self, text: str) -> None:
        """The one place this tab writes the system clipboard (R-16): tests replace it, and in test
        mode it writes nothing (other programs, the owner's included, use that clipboard)."""
        if self.app.test_mode:
            return
        self.frame.clipboard_clear()
        self.frame.clipboard_append(text)

    # context: a die or feature change only redraws what depends on it
    def _refresh(self, changed: Any) -> None:
        if not self.built:
            return
        if changed <= frozenset(["die"]) and self.prep is not None:
            if self.view == "map":
                self._select_on_maps()
                self._selection_text()
            elif self.view == "across":
                self._update_view()
            self._update_diagram()
            return
        if changed <= frozenset(["feature", "die"]) and self.prep is not None:
            if self.flist.current != self.app.state.feature:
                self.flist.set_current(self.app.state.feature)
            self._default_show_tem(update=False)
            self._update_all()
            return
        self.refresh(changed)
