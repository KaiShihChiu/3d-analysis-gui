"""Model (ui.md section 6): fit TEM from SEM features under LOFO, LODO and LOWO, and keep the result.

Setup on the left: the level (STR | DIE | Compare), the readiness checklist (each missing line opens
the tab that fixes it; Run waits for all; its first line names the care area: D-27, a model is trained
on one care area, D-27), the feature pool as a checklist by location group, the
schemes, the selection and its number of features, the alphas, the name and notes. Results on the
right: one button per saved experiment of the last run, the summary line with the interval and the
baselines, and six pages: Result (parity, selected features), Residuals, Folds, Stability (heat map of
the folds' coefficients and the table; Export fold csv), Combinations (every subset of the pool, D-14,
D-21) and Permutation (200 shuffles). With Compare, the four-way table sits above the pages. Every
section is a Card (D-24): Level, Features, Validation and Run on the left, Results on the right.

Latency: building the tables, preparing the folds, combining and saving are thread jobs
(semlab.ui.tabs.model_jobs); the folds, the final model, the combinations and the permutations run in
the process pool (`submit_map` of semlab.ml's batch functions). The Tk thread only draws. Leaving the
tab does not stop a run; a run whose context is no longer the one shown is saved but not drawn
(acceptance D11: the panes never show another context's numbers, they are cleared on a change of SEM
dataset, care area, TEM dataset or level).

test_state() keys:
    ready            whether Run is enabled
    readiness        [{"text", "ok", "fix"}] the checklist (fix: the tab that fixes the line, or None)
    level            "STR" | "DIE" | "Compare";  level_refusals {level: reason, ""} for each level
    die_features     "all" | "aligned"
    pool             the ticked features;  pool_text "9 of 12 candidates";  candidates [(feature, group)]
    schemes          the ticked schemes;  site_scope "wafer" | "number"
    coincide         what the schemes that coincide say ("LOFO and LODO are the same on this data: ..."), or ""
    method           "none" | "auto" | "forward" | "best";  n_features None or k;  best_note
    alphas           "Default" | "Wide" | "Typed";  alpha_text;  name;  notes
    running          whether a run is in flight;  progress the text beside its bar
    runs             [{"exp_id", "label", "level", "r2", "rmse", "n"}] the experiments of the last run
    shown            the label shown in the Results header ("LODO", "LOFO = LODO", "STR LODO"), or None
    summary, baselines, cross_note   the three lines above the pages;  warnings [str]
    page             "result" | "residuals" | "folds" | "stability" | "combinations" | "permutation"
    parity           {"n", "groups", "overlay"} of the parity plot;  bars {"labels", "values", "secondary"}
    feature_scatter  the feature drawn against TEM after a bar was clicked, or None
    residuals        "By wafer" | "By die" | "Wafer map: <wafer>";  folds the number of fold rows
    stability        {"features", "folds", "weak", "n_rows", "selected"} (selected: non-white cells)
    compare          {"label", "cells" {"STR/STR": (r2, rmse, n), ...}, "words", "cell"} or None
    combinations     {"count_text", "running", "time_left", "n", "best", "note", "run_id", "error"}
    permutation      {"running", "p", "observed", "n", "text"}
    message          the error or empty text of the Results pane, or ""

test_action(...) names:
    set_level(level) / set_die_features(value)
    set_pool(names) / check_pool(names, on=True) / pool_all() / pool_none() / pool_invert()
    take_features_checked()               the pool becomes the features checked in the Features tab
    set_schemes(names) / set_site_scope(scope)
    set_selection(method, n_features=None) / set_alphas(kind, text="")
    set_name(text) / set_notes(text)
    run() -> bool (False when not ready) / cancel()
    show_run(label) / set_page(page) / set_residuals(view) / pick_bar(index)
    pick_cell(trained, evaluated) / set_overlay(on)
    set_combinations(sizes=(lo, hi), must=[...], scheme=None)
    run_combinations() / cancel_combinations() / save_combinations(path) / use_combination(index)
    run_permutation() / cancel_permutation()
    run_wafer_curve() / cancel_wafer_curve()   the Wafers needed page (D-25, in the pool)
    set_wafer_use(wafer, use)             the "use" tick of a wafer in Training dies (D-25)
    show_training_wafers(show)            show or fold the Training dies table (folded on a short window)
    export_fold_csv(folder)               (the folder dialog answers `folder`)
    fix(index)                            the link of a readiness line

More test_state() keys (D-25): training_dies [{"wafer" (whole name), "key" (lot, wafer), "shown" (cut name), "values": [csv, TEM dies, aligned,
rows, use]}],
training_text (the footer), scheme_texts {scheme: its checkbox text}, curve {"running", "text", "k"}.
D-31 / D-32 / D-30: main_feature (the TEM dataset's main feature when it is a candidate), keep_main,
alpha_by ("scheme" | "rows"), enters {feature: "Enters as" text}, pool_groups {feature: group words},
fold_columns, metrics (the shown run's, "main_feature_rmse" among them).
More actions: set_keep_main(on) / set_alpha_by(by) / align_feature(feature) (the "align it" link).
notes_shown (how many of the run's notes show: the first only below NOTES_OPEN_HEIGHT); show_notes(show).
D-34: prune ("drop features that do not lower the error", on), prune_beside (the tick beside the keep tick),
prune_note / prune_note_shown (FinalModel.prune_note, one line under the selected features); the fold
table gains k_ranked ("ranked in"), pruned, inner_before / inner_after (inner MSE). Action set_prune(on).
D-44 (W5-ui-meta-filter), the Rows line in the Level card: rows_line ("Rows: all" / "Rows: RECIPE = A (19,860 of
63,552 rows)"), where {column: [values]} in use for the SEM data at hand, rows_open, rows_columns, rows_column,
rows_values [(value, n_rows)] (Workspace.meta_values, no table read), rows_checked, rows_note, rows_draft,
rows_error (the readiness line's words when the conditions keep nothing), rows_counts, table_rows (rows of the
training table). Actions open_rows(show) / rows_column(column) / rows_check(values) / rows_apply(where=None)
({} keeps every row). The record keeps data["where"] and data["where_rows"] {"kept", "total", "exact"}.
D-48 (W6-ui-scope-rows): the condition is the data scope's (`semlab.ui.scope`, Rows in the top bar); the line here
says it with the rows trained on, and its list and those keys (rows_columns ... rows_counts) are the scope's, under
the top bar. Load settings of a run gives the scope its condition back (`Scope.store`). The layouts note's line
says its short form, the whole behind "more..." (tooltip; a click opens Alignment).
"""
import math
import time
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import rows as rows_words
from semlab.ui import theme
from semlab.ui.coefwords import COEF_BARS_TITLE, coef_bars_tip
from semlab.ui.fitwords import FIT_LABEL, IDENTITY_LABEL, fit_words, join_words
from semlab.ui.project import carearea_text, csv_label, group_tip, group_words, is_collection, member_ids, wafer_label
from semlab.ui.scope import rows as scope_rows
from semlab.ui.tabs import model_jobs as mj
from semlab.ui.tabs.base import TabBase
from semlab.ui.tabs.posfeat_page import short_name, short_text
from semlab.ui.widgets.card import Card, card_gap, card_pad, grid_card
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.hscroll import fit_tree, host, seal
from semlab.ui.widgets.onerender import title_of
from semlab.ui.widgets.radius import draw_run_radius
from semlab.ui.widgets.searchlist import SearchList
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.tooltip import Tooltip, ellipsize_words
from semlab.ui.widgets.virtualtable import Column, VirtualTable

PAGES = [("result", "Result"), ("radius", "Radius"), ("residuals", "Residuals"), ("folds", "Folds"),
         ("stability", "Stability"), ("combinations", "Combinations"), ("permutation", "Permutation"),
         ("wafers", "Wafers needed"), ("images", "Image comparison")]
RUN_PAGES = ("result", "radius", "residuals", "folds", "stability")     # pages that show one run's numbers
N_PERMUTATIONS = 200
# the setup column's height (px at 100 %) from which Training dies shows its table: measured 646 px at 1280x775 at
# 100 % (where the open table left the feature table 1 row, W4-ui-budgets) and 990 px at 2048x1152 at 125 % (875
# px there is px(700)), so it starts folded at 1280 and open at 2048
TRAIN_OPEN_HEIGHT = 700
STABILITY_HEAT_MIN = 170    # px at 100 %: the Stability heat map's row (it draws from about 200 px at 125 %)
# Training dies: the Wafer and csv columns (px at 100 %); D-55: the Wafer column holds "LOT01 / LOT01_grid:W01" (it
# was 96 px and cut it to "LOT01 / LOT01_grid:WC"), both always shown
TRAIN_WAFER_W, TRAIN_CSV_W = 150, 90
# the run's notes fold to the first one below this tab height (px at 100 %): at 1280x775 five notes took
# the Result page's height and left the parity and the coefficients "Too small" (walk, W3-ui-flow)
NOTES_OPEN_HEIGHT = 640
READY_SLOTS = 3             # D-55: the readiness list's lines, one line each, whatever the data says
NOTES_TALL_LINES = 4        # D-55: the notes' room on a tall tab, held before the first run
RESULT_BODY_MIN = 200       # the pages' least height (px at 100 %) under the summary lines
# the Result page's width (px at 100 %) from which the parity plot and the coefficient bars stand side by
# side; below it a Parity | Features switch shows one at a time (rule R-49, walk10 of W3-ui-flow)
RESULT_TWO_MIN = 700
PARITY_LEGEND_PX = 212       # the widest legend ScatterChart draws beside its plot (200 + gap), 100 % px
PARITY_PLOT_MIN = 200        # below this plot width the legend folds to one line (walk5)
IMG_NONE = "none"
# W8-ui-position-features (contracts 1.7): what an IMG_ name is, as its location group's tip says it
IMG_KIND_WORDS = {"move": "an image feature: the structure's move from the csv's position (refined points, D-53)",
                  "position": "an image feature at the positions (Images, Position features; D-50 part C)",
                  "image_set": "an image feature of a saved image set (one value per site)"}


def _img_kinds(features: Sequence[str]) -> Dict[str, str]:
    """{IMG_ feature: 'move' | 'position' | 'image_set'} by `semlab.data.image_feature_kind` (the one call that
    says what an IMG_ name is)."""
    from semlab.data import image_feature_kind
    return {str(f): image_feature_kind(f) for f in features if str(f).startswith("IMG_")}


N_CURVE_DRAWS = 20       # draws of the training wafers per number of them (contracts 2.2 wafer_curve)
CAREAREA_MISSING = "Choose one care area (a model is trained on one landing energy)"
COMBO_NOTE = ("The best of %s combinations is chosen by the folds that score it, so its score is optimistic; "
              "Auto, Forward or Best subset select inside each fold.")
K_CHOICES = ["auto"] + [str(k) for k in range(1, 21)]
SCOPE_LABELS = [("wafer", "per wafer"), ("number", "by number")]
OK_MARK, NO_MARK = "✓", "✗"
DRAW_WAIT_S = 1.5           # during a run a page's charts wait at most this long for the thread jobs to end
STR_COLOR, DIE_COLOR = "#2563eb", "#c2410c"


def _note(label: Any, text: str) -> None:
    """A note line that takes no room while it is empty (the 1280x775 window has none to spare); a CutLabel keeps
    its room (D-55)."""
    label.configure(text=text)
    if getattr(label, "keep_room", False):
        return
    if text:
        label.grid()
    else:
        label.grid_remove()


def _text_cell(x: Any) -> str:
    """A fold-table text cell: empty for a missing value ("nan" under alpha at grid end in walk4)."""
    if x is None or (isinstance(x, float) and x != x) or str(x) == "nan":
        return ""
    return str(x)


def _ready_parts(line: Dict[str, Any]) -> Tuple[Any, ...]:
    """What a readiness row is built of besides its words: its mark, its buttons and its "more..." note."""
    return (bool(line.get("ok")), line.get("fix"), line.get("tip"))


def _wrap(label: Any, pad: int = 8) -> None:
    """A label that wraps at its own width. The wrap length changes only when the width does by more
    than a few pixels: setting it asks Tk for a new layout, which sends another <Configure>."""
    last = [0]

    def on(e: Any) -> None:
        w = max(80, e.width - pad)
        if abs(w - last[0]) > 4:
            last[0] = w
            label.configure(wraplength=w)
    label.bind("<Configure>", on, add="+")


class Tab(TabBase):
    name = "model"
    title = "Model"

    def __init__(self, app: Any, frame: Any) -> None:
        super(Tab, self).__init__(app, frame)
        self.prep = None             # type: Any
        # (SEM data, care area, TEM dataset for a collection) the table was asked for / is for (W3-ui-few-dies)
        self._asked_for = None       # type: Any
        self._prep_for = None        # type: Any
        self.facts = None            # type: Optional[Dict[str, Any]]
        self.tables = None           # type: Optional[Dict[str, Any]]
        self.runs = []               # type: List[Dict[str, Any]]
        self.compares = {}           # type: Dict[str, Dict[str, Any]]
        self.shown = None            # type: Optional[int]
        self.running = None          # type: Optional[Dict[str, Any]]
        self.combo = None            # type: Optional[Dict[str, Any]]
        self.combo_running = None    # type: Optional[Dict[str, Any]]
        self.combo_error = ""
        self.perm = {}               # type: Dict[int, Dict[str, Any]]
        self.perm_running = None     # type: Optional[Dict[str, Any]]
        self.page = "result"
        self.result_chart = "parity"   # the chart the Result page shows when the two take turns
        self.result_narrow = False     # the page is under RESULT_TWO_MIN: one chart at a time
        self.message = ""
        self.charts = {}             # type: Dict[str, Any]
        self.cell = None             # type: Optional[Tuple[str, str]]
        self.overlay = False
        self.fscatter = None         # type: Optional[str]
        self.coincide = ""
        self.progress_text = ""
        self._ctx = None             # type: Any
        s = dict(app.settings.get("model.setup") or {})
        self.setup = {"level": s.get("level", "STR"), "die_features": s.get("die_features", "all"),
                      "schemes": list(s.get("schemes", ["LOFO", "LODO", "LOWO"])),
                      "site_scope": s.get("site_scope", "wafer"), "method": s.get("method", "auto"),
                      "n_features": s.get("n_features"), "alphas": s.get("alphas", "Default"),
                      "alpha_text": s.get("alpha_text", ""), "residuals": "By wafer",
                      "combo_sizes": tuple(s.get("combo_sizes", (1, 3))), "combo_must": list(s.get("combo_must", [])),
                      "combo_scheme": s.get("combo_scheme"),
                      # D-30: alpha chosen by the validation's groups (default) or by single rows (RidgeCV)
                      "alpha_by": s.get("alpha_by", "scheme"),
                      # D-32: every fold keeps the main feature (the owner: "keeping the main feature by
                      # default is fine")
                      "keep_main": bool(s.get("keep_main", True)),
                      # D-34: auto drops features that do not lower the inner error (SelectionConfig.prune)
                      "prune": bool(s.get("prune", True)),
                      # D-36 (E-195): auto's ranking redone inside each inner fold, sent with every run
                      # (ValidationConfig.from_dict reads a missing key as off, the old auto). Not kept across
                      # a restart: only Load settings of a run stored before D-36 turns it off, for that setup
                      "nested_rank": True}    # type: Dict[str, Any]
        self._main_seen = {}         # type: Dict[str, Optional[str]]   sem key -> the main feature last ticked
        self.pools = dict(app.settings.get("model.pools") or {})     # dataset id -> ticked features
        # D-48: the Rows condition is the data scope's (semlab.ui.scope, the top bar); this tab's Rows line shows
        # it with the rows kept and opens the same list
        self.rows_error = ""         # why the table under the condition could not be read (readiness line)
        self._loading = None         # type: Optional[Dict[str, Any]]   Load settings into Model, until the pool is in
        self.load_missing = []       # type: List[str]   what the last Load settings could not restore
        self.load_text = ""
        self.name_var = tk.StringVar(value="")
        self.notes_var = tk.StringVar(value="")

    # ================================================================== building
    def build_content(self) -> None:
        f = self.frame
        P = theme.px
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        self._build_setup(f)
        self._build_results(f)
        self.subscribe("project", lambda **kw: self.tracker.changed(frozenset(["*"])))
        # D-44: roles applied in the Registry change the feature list: the training table is read again; so does a
        # collection's change (its members, "A wafer is": W5-ui-wafer-by, the wafers are named anew)
        self.subscribe("datasets", lambda **kw: self.tracker.changed(
            frozenset(["*"] if kw.get("kind") in ("roles", "sem") else ["alignment"])))
        # the project's names changed: the training table is read again under them (contracts 1.2, D-39)
        self.subscribe("names", lambda **kw: self.tracker.changed(frozenset(["*"])))
        self.subscribe("alignments", lambda **kw: self.tracker.changed(frozenset(["alignment"])))
        self.subscribe("main_feature", lambda **kw: self.tracker.changed(frozenset(["alignment"])))
        f.bind_all("<Control-r>", lambda e: self.act_run() if self.visible else None, add="+")
        f.bind_all("<Escape>", lambda e: self._escape(), add="+")
        self.app.when_ready(self._build_charts)
        del P

    def _build_setup(self, f: Any) -> None:
        P = theme.px
        # the setup column scrolls when the window is short (1280x775: the pool was down to its header);
        # when it is tall enough the column fills the height and the pool takes the rest
        outer = self.setup_outer = ttk.Frame(f)
        outer.grid(row=0, column=0, sticky="nsew")
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        bg = ttk.Style().lookup("TFrame", "background") or theme.COLORS.get("bg", "#f3f4f6")
        cv = self.setup_canvas = tk.Canvas(outer, highlightthickness=0, bd=0, background=bg)
        cv.grid(row=0, column=0, sticky="nsew")
        self.setup_sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=self.setup_sb.set)
        s = ttk.Frame(cv, padding=(0, 0, card_gap(), 0))
        self._setup_item = cv.create_window(0, 0, window=s, anchor="nw")
        s.columnconfigure(0, weight=1)
        self.setup_frame = s
        s.bind("<Configure>", lambda e: self._fit_setup(), add="+")
        cv.bind("<Configure>", lambda e: self._fit_setup(), add="+")
        for w in (cv, s):
            w.bind("<MouseWheel>", self._setup_wheel, add="+")
        self.cards = {}             # type: Dict[str, Card]
        c = self.cards["level"] = grid_card(Card(s, "Level"), 0, first_row=True)
        b = c.body
        b.columnconfigure(0, weight=1)
        self.level_seg = Segmented(c.actions, [("STR", "STR"), ("DIE", "DIE"), ("Compare", "Compare")],
                                   value=self.setup["level"], on_change=lambda v: self.act_set_level(v))
        self.level_seg.pack(side="left")
        # D-55 (W7-ui-layout-stable, item 11): the level's notes follow the data (the facts); in the card's title line,
        # cut after a whole word (the whole in the tooltip), they take no row: as a line of the body they moved every
        # card under them by one to three lines
        self.level_note = CutLabel(c.head, text="", style="CardMuted.TLabel")
        self.level_note.pack(side="left", fill="x", expand=True, padx=(P(8), P(6)))
        self.die_frame = ttk.Frame(b)
        self.die_frame.grid(row=2, column=0, sticky="ew")
        ttk.Label(self.die_frame, text="Average features over").pack(side="left", padx=(0, P(6)))
        self.die_var = tk.StringVar(value=self.setup["die_features"])
        for val, text in (("all", "the whole die"), ("aligned", "the positions TEM cuts")):
            ttk.Radiobutton(self.die_frame, text=text, value=val, variable=self.die_var,
                            command=lambda: self.act_set_die_features(self.die_var.get())).pack(side="left")
        self._build_rows(b)          # D-44: Rows, the conditions on metadata (row 3)
        # Training dies (D-25): one row per wafer of the SEM data at hand; "use" keeps a wafer in training
        td = ttk.Frame(b)
        td.grid(row=4, column=0, sticky="ew", pady=(P(4), 0))
        td.columnconfigure(0, weight=1)
        # W15 H: built in a host (a long wafer or csv name widens its column, never the setup column) with the bar under it
        th = self.train_host = host(td)
        self.train_tree = ttk.Treeview(th, columns=("csv", "tem", "aligned", "rows", "use"), show="tree headings",
                                       selectmode="none", height=3)
        for col, text, w, anchor in (("#0", "Wafer", TRAIN_WAFER_W, "w"), ("csv", "csv", TRAIN_CSV_W, "w"),
                                     ("tem", "TEM dies", 70, "e"), ("aligned", "Aligned", 66, "e"), ("rows", "Rows", 48, "e"),
                                     ("use", "Use", 36, "center")):
            self.train_tree.heading(col, text=text, anchor=anchor)
            # the Wafer column takes free room too: its cell is the one read first
            self.train_tree.column(col, width=P(w), anchor=anchor, stretch=col in ("#0", "csv"))
        seal(th, self.train_tree)
        th.grid(row=0, column=0, sticky="ew")
        tsb = self.train_sb = ttk.Scrollbar(td, orient="vertical", command=self.train_tree.yview)
        tsb.grid(row=0, column=1, sticky="ns")
        self.train_tree.configure(yscrollcommand=tsb.set)
        self.train_tree.bind("<Button-1>", self._train_clicked, add="+")
        self._train_whole = {}           # type: Dict[str, Any]
        self.train_tip = Tooltip(self.train_tree, self._train_tip)
        # its count line and Show wafers stand on the Rows line (W4-ui-budgets: one line less in the Level card,
        # so the feature table shows 4 rows or more at 1280x775): Rows ... | dies ... | Change... | Show wafers
        ttk.Frame(td, height=1).grid(row=1, column=0, columnspan=2, sticky="ew")    # one slave stays (folded table)
        tl = self.rows_frame
        self.train_label = ttk.Label(tl, text="", style="CardMuted.TLabel", justify="left", wraplength=P(200))
        self.train_label.grid(row=0, column=1, sticky="ew", padx=(P(8), 0))
        tl.bind("<Configure>", lambda e: self._wrap_rows_line(e.width), add="+")
        # on a short window the table folds away by itself (at 1280x775 it pushed the feature pool down
        # to its title line); the button opens or folds it for good
        self.train_open = None      # type: Optional[bool]
        self.train_btn = ttk.Button(tl, text="Show wafers", width=-4,
                                    command=lambda: self.act_show_training_wafers(not self._train_shown()))
        self.train_btn.grid(row=0, column=3, sticky="e", padx=(P(4), 0))
        self.setup_canvas.bind("<Configure>", lambda e: self._fit_train(), add="+")
        self.excluded = dict(self.app.settings.get("model.excluded") or {})    # sem key -> [[lot, wafer]]
        c = self.cards["pool"] = grid_card(Card(s, "Features", actions=[
            ("All", self.act_pool_all), ("None", self.act_pool_none), ("Invert", self.act_pool_invert),
            ("From Features", self.act_take_features_checked)]), 2)
        s.rowconfigure(2, weight=1)
        fe = c.body
        fe.columnconfigure(0, weight=1)
        fe.rowconfigure(1, weight=1)
        self.pool_label = ttk.Label(c.head, text="", style="CardMuted.TLabel")    # on the title line
        self.pool_label.pack(side="left", padx=(P(6), 0))
        # D-31: every feature of the care area, with how it enters a row ("Enters as"); a group measured at
        # other positions enters as the site's mean, and its "align it" link opens the Alignment tab on it
        self.pool_list = SearchList(fe, checkable=True, height=4, on_checked=lambda keys: self._pool_changed(),
                                    extra_title="Location group", extra_width=118, extra_tip=self._group_tip,
                                    extra2_title="Enters as", extra2_width=170, on_extra2=self._enters_clicked,
                                    hscroll=True)
        self.pool_list.grid(row=1, column=0, sticky="nsew", pady=(P(2), 0))
        # ui.md 7: a saved image feature set enters beside the SEM features, one value per site
        # beside the filter box (W4-ui-budgets: its own line left the feature table 3 rows at 1280x775)
        ir = ttk.Frame(self.pool_list.top)
        ir.grid(row=0, column=1, sticky="e", padx=(P(8), 0))
        ttk.Label(ir, text="Image features").pack(side="left")
        self.img_var = tk.StringVar(value=IMG_NONE)
        self.img_cb = ttk.Combobox(ir, textvariable=self.img_var, state="readonly", width=18, values=[IMG_NONE])
        self.img_cb.pack(side="left", padx=(P(4), 0))
        self.img_cb.bind("<<ComboboxSelected>>", lambda e: self.act_set_image_set(self.img_var.get()))
        self.img_set = None             # type: Optional[Dict[str, Any]]
        self.img_sets = []              # type: List[Dict[str, Any]]
        self._img_wanted = None         # type: Optional[str]
        self.subscribe("images", lambda **kw: self._reload_image_sets())
        c = self.cards["validation"] = grid_card(Card(s, "Validation"), 3, sticky="ew")
        va = c.body
        va.columnconfigure(0, weight=1)
        self.scheme_vars = {}
        sr = ttk.Frame(va)
        sr.grid(row=0, column=0, sticky="ew")
        self.scheme_checks = {}     # type: Dict[str, Any]
        for i, sc in enumerate(mj.SCHEME_ORDER):   # the scheme and the question it answers (D-25)
            v = tk.BooleanVar(value=sc in self.setup["schemes"])
            self.scheme_vars[sc] = v
            cb = ttk.Checkbutton(sr, text="%s  %s" % (sc, mj.SCHEME_QUESTION[sc]), variable=v,
                                 command=self._schemes_changed)
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=(0, P(10)))
            self.scheme_checks[sc] = cb
        # in the scheme grid's free cell beside LOFO (W4-ui-budgets: one line less at 1280x775), else a row of its own
        n_sc = len(mj.SCHEME_ORDER)
        sf = self.scope_row = ttk.Frame(sr)
        sf.grid(row=n_sc // 2, column=1 if n_sc % 2 else 0, sticky="w")
        if "LOFO" not in self.setup["schemes"]:
            sf.grid_remove()
        ttk.Label(sf, text="LOFO: a site is unique", style="Muted.TLabel").pack(side="left", padx=(0, P(4)))
        self.scope_var = tk.StringVar(value=dict(SCOPE_LABELS)[self.setup["site_scope"]])
        cb = self.scope_combo = ttk.Combobox(sf, textvariable=self.scope_var, values=[t for _, t in SCOPE_LABELS],
                                             state="readonly", width=10)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.act_set_site_scope(
            {t: k for k, t in self._scope_labels()}[self.scope_var.get()]))
        # D-55 (item 11): the run's scheme note in the card's title line, as the level's notes
        self.coincide_label = CutLabel(self.cards["validation"].head, text="", style="CardMuted.TLabel")
        self.coincide_label.pack(side="left", fill="x", expand=True, padx=(P(8), P(6)))
        se = ttk.Frame(va)
        se.grid(row=4, column=0, sticky="ew", pady=(P(4), 0))
        ttk.Label(se, text="Selection").grid(row=0, column=0, sticky="w")
        self.method_var = tk.StringVar(value=dict(mj.METHODS)[self.setup["method"]])
        mc = ttk.Combobox(se, textvariable=self.method_var, values=[t for _, t in mj.METHODS], state="readonly",
                          width=11)
        mc.grid(row=0, column=1, sticky="w", padx=(P(4), P(10)))
        mc.bind("<<ComboboxSelected>>", lambda e: self._selection_changed())
        ttk.Label(se, text="Number of features").grid(row=0, column=2, sticky="w")
        nf = self.setup["n_features"]
        self.k_var = tk.StringVar(value="auto" if not nf else str(nf))
        kc = ttk.Combobox(se, textvariable=self.k_var, values=K_CHOICES, state="readonly", width=5)
        kc.grid(row=0, column=3, sticky="w", padx=(P(4), 0))
        kc.bind("<<ComboboxSelected>>", lambda e: self._selection_changed())
        # D-32: beside the selection method, ticked by default (SelectionConfig.keep)
        self.keep_var = tk.BooleanVar(value=self.setup["keep_main"])
        kp = self.ticks_frame = ttk.Frame(se)
        kp.grid(row=1, column=0, columnspan=4, sticky="ew")
        self.keep_check = ttk.Checkbutton(kp, text="always keep the main feature", variable=self.keep_var,
                                          command=lambda: self.act_set_keep_main(self.keep_var.get()))
        self.keep_check.grid(row=0, column=0, sticky="w")
        # D-34: beside it, on by default (SelectionConfig.prune); goes under it on a narrow panel
        self.prune_var = tk.BooleanVar(value=self.setup["prune"])
        self.prune_check = ttk.Checkbutton(kp, text="drop features that do not lower the error",
                                           variable=self.prune_var,
                                           command=lambda: self.act_set_prune(self.prune_var.get()))
        self.prune_check.grid(row=0, column=1, sticky="w", padx=(P(10), 0))
        self._prune_beside = True
        kp.bind("<Configure>", lambda e: self._place_prune(e.width), add="+")
        self.best_label = ttk.Label(se, text="", style="Muted.TLabel", justify="left")
        self.best_label.grid(row=2, column=0, columnspan=4, sticky="ew")
        _wrap(self.best_label)
        self.best_label.grid_remove()
        ttk.Label(se, text="Alphas").grid(row=3, column=0, sticky="w", pady=(P(4), 0))
        self.alpha_var = tk.StringVar(value=self.setup["alphas"])
        ac = ttk.Combobox(se, textvariable=self.alpha_var, values=list(mj.ALPHA_SETS), state="readonly", width=11)
        ac.grid(row=3, column=1, sticky="w", padx=(P(4), P(10)), pady=(P(4), 0))
        ac.bind("<<ComboboxSelected>>", lambda e: self._alphas_changed())
        self.alpha_text_var = tk.StringVar(value=self.setup["alpha_text"])
        # the typed alphas on a line of their own, shown only for Typed (W4-ui-budgets: one line less at 1280x775)
        self.alpha_entry = ttk.Entry(se, textvariable=self.alpha_text_var, width=16)
        self.alpha_entry.grid(row=4, column=1, columnspan=3, sticky="ew", padx=(P(4), 0), pady=(P(2), 0))
        self.alpha_entry.bind("<FocusOut>", lambda e: self._alphas_changed())
        # D-30: what each fit chooses its alpha by, beside the alphas
        ttk.Label(se, text="chosen by").grid(row=3, column=2, sticky="w", pady=(P(4), 0))
        self.alpha_by_var = tk.StringVar(value=dict(mj.ALPHA_BY)[self.setup["alpha_by"]])
        ab = ttk.Combobox(se, textvariable=self.alpha_by_var, values=[t for _, t in mj.ALPHA_BY], state="readonly",
                          width=21)
        ab.grid(row=3, column=3, sticky="ew", padx=(P(4), 0), pady=(P(4), 0))
        ab.bind("<<ComboboxSelected>>", lambda e: self.act_set_alpha_by(
            {t: k for k, t in mj.ALPHA_BY}[self.alpha_by_var.get()]))
        se.columnconfigure(3, weight=1)
        c = self.cards["run"] = grid_card(Card(s, "Run"), 4, sticky="ew")
        c.body.columnconfigure(0, weight=1)
        self.ready_frame = ttk.Frame(c.body)       # the readiness checklist, above what Run needs
        self.ready_frame.grid(row=0, column=0, sticky="ew", pady=(0, P(4)))
        self.ready_frame.columnconfigure(0, weight=1)
        self.ready_rows = []        # type: List[Any]
        nm = ttk.Frame(c.body)
        nm.grid(row=1, column=0, sticky="ew")
        nm.columnconfigure(1, weight=1)
        nm.columnconfigure(3, weight=2)
        ttk.Label(nm, text="Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(nm, textvariable=self.name_var, width=14).grid(row=0, column=1, sticky="ew", padx=(P(4), P(8)))
        ttk.Label(nm, text="Notes").grid(row=0, column=2, sticky="w")
        ttk.Entry(nm, textvariable=self.notes_var, width=14).grid(row=0, column=3, sticky="ew", padx=(P(4), 0))
        # W6-ui-small item 3: the row with Run, Cancel, Combinations... and the bar is pinned at the pane's bottom,
        # outside the scrolled column (walk4 of W4-ui-budgets: at 1280x775 with the wafers shown the Run button was
        # under the fold); the readiness lines and the name may scroll, the button may not
        rc = self.cards["run_row"] = Card(outer, "")
        # under the canvas only, not under the scroll bar's column: the row must not hold the pane's width (with the
        # bar's column kept in _fit_setup, the canvas's width never depends on whether the bar shows)
        rc.grid(row=1, column=0, sticky="ew", pady=(card_gap(), 0), padx=(0, card_gap()))
        rc.body.columnconfigure(0, weight=1)
        bt = ttk.Frame(rc.body)
        bt.grid(row=0, column=0, sticky="ew")
        bt.columnconfigure(4, weight=1)
        self.run_btn = ttk.Button(bt, text="Run  Ctrl+R", style="Accent.TButton", command=self.act_run)
        self.run_btn.grid(row=0, column=0, sticky="w")
        self.cancel_btn = ttk.Button(bt, text="Cancel", width=-4, command=self.act_cancel)
        self.cancel_btn.grid(row=0, column=1, sticky="w", padx=(P(4), 0))
        ttk.Button(bt, text="Combinations...", width=-4, command=lambda: self.act_set_page("combinations")).grid(
            row=0, column=2, sticky="w", padx=(P(4), 0))
        self.run_bar = ttk.Progressbar(bt, mode="determinate", maximum=1.0, length=P(90))
        self.run_bar.grid(row=0, column=3, sticky="ew", padx=(P(8), 0))
        # the progress words beside the bar, one line cut to the room the row leaves (the whole in the tooltip). They
        # ask for no width: the pinned row is outside the canvas, and a long unwrapped line widened the setup pane to
        # 5,369 px (test_long_progress_words_keep_the_setup_column). D-55: under the row, shown only while they said
        # something, they made the row 29 px higher during a run and the setup column above it shorter.
        self.run_label = CutLabel(bt, text="", style="CardMuted.TLabel", anchor="w")
        self.run_label.grid(row=0, column=4, sticky="ew", padx=(P(8), 0))
        # a card that opens or folds a part (Show wafers, the Rows list, a job's lines) changes the column's request
        # while the canvas holds its size: no <Configure> comes from the column, but the squeezed cards send one
        # (walk6 of W4-ui-budgets: the feature table squeezed to its header with no scrollbar)
        for key, card in self.cards.items():
            if key != "run_row":                       # outside the canvas: its size is not the column's
                card.bind("<Configure>", lambda e: self._fit_setup(), add="+")
        self._alphas_changed(save=False)
        self._update_level_widgets()

    def _fit_setup(self) -> None:
        """The setup column inside its canvas: as wide as it asks, as tall as the canvas or as it asks
        (then it scrolls). Every setting is made only when it changes (each sends another <Configure>)."""
        cv, s = self.setup_canvas, self.setup_frame
        rw, rh = s.winfo_reqwidth(), s.winfo_reqheight()
        # the pinned Run row sets the column's least width, as it did when it stood in the column
        rc = self.cards.get("run_row")
        if rc is not None:
            rw = max(rw, rc.winfo_reqwidth() + card_gap())
        # the scroll bar's column keeps its width when the bar is hidden: the column's width must never depend on
        # whether the bar shows. It did: the bar came, the column narrowed, its lines wrapped taller... then wider
        # and shorter, the bar went, and so on for ever (check9's log: the column 553 <-> 543 px, 584 <-> 601 px high
        # in a canvas of 597, with the Run row out of the column at 1280x775)
        outer = cv.master
        sbw = self.setup_sb.winfo_reqwidth()
        if int(float(str(outer.grid_columnconfigure(1, "minsize")) or 0)) != sbw:
            outer.columnconfigure(1, minsize=sbw)
        if int(float(cv.cget("width"))) != rw:
            cv.configure(width=rw)
        w, h = max(1, cv.winfo_width()), max(1, cv.winfo_height())
        want = (w, max(h, rh))
        if getattr(self, "_setup_size", None) != want:
            self._setup_size = want
            cv.itemconfigure(self._setup_item, width=want[0], height=want[1])
            cv.configure(scrollregion=(0, 0, want[0], want[1]))
        need = rh > h + 1 and h > 1
        if need != bool(self.setup_sb.winfo_manager()):
            if need:
                self.setup_sb.grid(row=0, column=1, sticky="ns")
            else:
                self.setup_sb.grid_remove()
                cv.yview_moveto(0.0)

    # ------------------------------------------------------------------ Rows (D-44)
    def _build_rows(self, b: Any) -> None:
        """The Rows line ("Rows: all", or "Rows: RECIPE = A (19,860 of 63,552 rows)") with Change...: D-48, the
        data scope's condition (`semlab.ui.scope`, Rows in the top bar), said where the user trains with the count
        trained on; Change... opens the same list, under the top bar."""
        P = theme.px
        rf = self.rows_frame = ttk.Frame(b)
        rf.grid(row=3, column=0, sticky="ew", pady=(P(4), 0))
        # columns: the Rows words, the Training dies count (column 1, set in _build_setup), Change..., Show wafers
        rf.columnconfigure(0, weight=1)
        rf.columnconfigure(1, weight=1)
        self.rows_label = ttk.Label(rf, text=rows_words.ALL_WORDS, justify="left", cursor="hand2", wraplength=P(200))
        self.rows_label.grid(row=0, column=0, sticky="ew")      # wrapped with the count by _wrap_rows_line
        self.rows_label.bind("<Button-1>", lambda e=None: self.act_open_rows(not self._rows_open()), add="+")
        self.rows_btn = ttk.Button(rf, text="Change...", width=-4,
                                   command=lambda: self.act_open_rows(not self._rows_open()))
        self.rows_btn.grid(row=0, column=2, sticky="e", padx=(P(4), 0))
        self.app.scope.listeners.append(self._show_rows_line)

    def _wrap_rows_line(self, width: int) -> None:
        """The Rows words and the Training dies count share the line: each wraps at half of what the buttons
        leave, so their request never exceeds the line (a wrap at their own width widened the setup column to
        718 px at 1280x775 under a long condition, walk8 of W4-ui-budgets)."""
        P = theme.px
        room = width - self.rows_btn.winfo_reqwidth() - self.train_btn.winfo_reqwidth() - P(20)
        each = max(P(80), room // 2)
        for lab in (self.rows_label, self.train_label):
            if abs(int(float(str(lab.cget("wraplength")) or 0)) - each) > 4:
                lab.configure(wraplength=each)

    def _rows_open(self) -> bool:
        return self.app.scope.is_open()

    def _where(self) -> Dict[str, List[str]]:
        """The data scope's Rows condition (D-48; {} keeps every row): the one call (semlab.ui.scope.rows)."""
        return scope_rows(self.app)

    def _show_rows_line(self) -> None:
        """The line's words, from the scope (its counts come from `kept_counts`: meta_values, no table read)."""
        text = self.app.scope.line_words()
        if self.rows_label.cget("text") != text:
            self.rows_label.configure(text=text)
            self._hold_rows_line()

    def _hold_rows_line(self) -> None:
        """The Rows line (the Rows words and the Training dies count) keeps the tallest height it had: "Rows: all"
        after a two-line condition re-laid the whole setup column out, 29 ms of Tk in the first paint of a Rows
        change (W6-ui-after-scope)."""
        h = max(int(self.rows_label.winfo_reqheight()), int(self.train_label.winfo_reqheight()))
        if h > int(self.__dict__.get("_rows_line_h", 0)):
            self._rows_line_h = h
            self.rows_frame.rowconfigure(0, minsize=h)
        btn = "Close" if self._rows_open() else "Change..."
        if self.rows_btn.cget("text") != btn:
            self.rows_btn.configure(text=btn)

    # the list is the scope's (under the top bar); these actions are kept for the tests and qa's E28
    def act_open_rows(self, show: bool = True) -> None:
        """Open (or close) the scope's Rows list; it starts from the condition in use."""
        self.app.scope.act_open(show)
        self._show_rows_line()

    def act_rows_column(self, column: str) -> None:
        self.app.scope.act_column(column)

    def act_rows_check(self, values: Sequence[str]) -> None:
        self.app.scope.act_check(values)

    def act_rows_apply(self, where: Optional[Dict[str, Sequence[str]]] = None) -> None:
        """The scope's condition (None: the list's; {} keeps every row) for the SEM data at hand, in every tab: the
        training table is read again under it and the results are cleared (D11)."""
        self.rows_error = ""
        self.app.scope.act_apply(where)

    def _setup_wheel(self, e: Any) -> None:
        if self.setup_sb.winfo_manager():
            self.setup_canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

    def _build_results(self, f: Any) -> None:
        P = theme.px
        # D-55: the page bar is the card's title line (as the Features views): beside the word "Results" the seven pages
        # took three rows at 1280x775 and 120 dpi, 100 px of the chart's height
        c = self.cards["results"] = Card(f, "")
        c.grid(row=0, column=1, sticky="nsew")
        self.page_seg = Segmented(c.head, PAGES, value=self.page, on_change=lambda v: self.act_set_page(v))
        self.page_seg.pack(side="left")
        c.head.grid(row=0, column=0, sticky="ew", pady=(0, P(theme.CARD_PAD) // 2))
        # seven pages do not fit one row of a 1280 window: the bar takes a second row when it must
        # D-55 item 6: the card's padding on both sides is not the bar's ("Folds" and "Stability" ran into the edge). The
        # bar's rows follow the card's width only; the busy words are placed (card._place_busy), over the line's end
        # while a chart updates: a room kept for them made the bar three rows at 1280x775 and 120 dpi
        c.bind("<Configure>", lambda e, c=c: self.page_seg.reflow(
            e.width - 2 * card_pad() - c.actions.winfo_reqwidth() - P(8)), add="+")
        rs = c.body
        rs.columnconfigure(0, weight=1)
        rs.rowconfigure(6, weight=1, minsize=P(RESULT_BODY_MIN))
        self.results_frame = rs
        self._body_min()
        # D-55 (W7-ui-layout-stable, item 12): the run buttons, the summary (two lines), the baselines, the cross line
        # and the reference row have their rooms before the first run; they came with it and the chart under them
        # moved down (at 2048 the notes under the chart took 180 px from it)
        probe = ttk.Button(rs, text="#1", style="Seg.TButton")
        rs.rowconfigure(0, minsize=probe.winfo_reqheight())
        self.runs_host = ttk.Frame(rs)
        self.runs_host.grid(row=0, column=0, sticky="nsew")
        self.runs_seg = None        # type: Any
        self.summary_label = CutLabel(rs, text="", lines=2)
        self.summary_label.grid(row=1, column=0, sticky="ew", pady=(P(2), 0))
        self.base_label = CutLabel(rs, text="", style="Muted.TLabel")
        self.base_label.grid(row=2, column=0, sticky="ew")
        # D-36 (E-194): the selected model does not beat one feature alone: the two numbers and the action. D-55: in
        # the cross line's room (one line as tall as the action), over it while it says something (the cross note is
        # then in its tooltip): two rooms kept empty took the parity plot's height at 1280x775
        self.ref_row = ttk.Frame(rs)
        self.ref_row.grid(row=3, column=0, sticky="ew")
        self.ref_row.columnconfigure(0, weight=1)
        self.cross_label = CutLabel(self.ref_row, text="", style="Muted.TLabel")
        self.cross_label.grid(row=0, column=0, sticky="ew")
        self.ref_label = CutLabel(self.ref_row, text="", style="CardError.TLabel")
        self.ref_label.grid(row=0, column=0, sticky="ew")
        self.ref_label.lower(self.cross_label)
        self.ref_btn = ttk.Button(self.ref_row, text="Use the main feature alone", style="Small.TButton",
                                  command=lambda: self.act_use_reference())
        self.ref_btn.grid(row=0, column=1, sticky="e", padx=(P(6), 0))
        self.ref_row.rowconfigure(0, minsize=self.ref_btn.winfo_reqheight())
        self.ref_btn.grid_remove()
        probe.destroy()
        self.compare_frame = ttk.Frame(rs)
        self.compare_frame.grid(row=5, column=0, sticky="ew", pady=(P(4), 0))
        self.compare_frame.grid_remove()
        self.body = ttk.Frame(rs)
        self.body.grid(row=6, column=0, sticky="nsew", pady=(P(4), 0))
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(0, weight=1)
        self.msg_label = ttk.Label(self.body, text="", style="Muted.TLabel", anchor="center", justify="center")
        _wrap(self.msg_label, 40)
        self.pages = {}             # type: Dict[str, Any]
        for key, _ in PAGES:
            pg = ttk.Frame(self.body)
            self.pages[key] = pg
        self._build_combo_controls(self.pages["combinations"])
        self._build_perm_controls(self.pages["permutation"])
        self._build_curve_controls(self.pages["wafers"])
        from semlab.ui.tabs.model_compare import ComparePage
        self.compare_page = ComparePage(self, self.pages["images"])      # W11-ui-recipe D (D-58, R4)
        # the notes and their button in a row of their own: on a short tab the button sits beside the one
        # note line (W3-ui-align-large fault 2: its own line took the parity plot's room at plot 150 %)
        nr = self.notes_row = ttk.Frame(rs)
        nr.grid(row=7, column=0, sticky="ew")
        nr.columnconfigure(0, weight=1)
        # D-55: one line on the short window, NOTES_TALL_LINES on a tall one, from the start (the whole notes in the
        # tooltip, all of them on "All N notes")
        self.warn_label = CutLabel(nr, text="", style="Muted.TLabel")
        self.warn_label.grid(row=0, column=0, sticky="ew", pady=(P(4), 0))
        self.notes = []             # type: List[str]
        self.notes_open = None      # type: Optional[bool]   None: by the tab's height
        self._notes_full = None     # type: Optional[bool]
        self.notes_btn = ttk.Button(nr, text="", style="Small.TButton", width=-4,
                                    command=lambda: self.act_show_notes(not self._notes_shown()))
        # D-55: the button sits beside the notes, in a row as tall as it from the start
        self.notes_btn.grid(row=0, column=1, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        nr.rowconfigure(0, minsize=self.notes_btn.winfo_reqheight() + P(4))
        btn_w = 0                   # its column as wide as its widest words: the notes' line keeps its width
        for words in ("All 99 notes", "Fewer notes"):
            self.notes_btn.configure(text=words)
            btn_w = max(btn_w, self.notes_btn.winfo_reqwidth())
        nr.columnconfigure(1, minsize=btn_w + P(6) + 2)
        self.notes_btn.configure(text="")
        self.notes_btn.grid_remove()
        # On a short tab the baselines and the first note are one line each, cut in the middle (the
        # tooltip has the whole text): at 1280x775 they took five lines and left the parity plot 100 px
        self._line_full = {}        # type: Dict[str, str]
        f.bind("<Configure>", lambda e: self._fit_notes(), add="+")

    def _build_combo_controls(self, pg: Any) -> None:
        P = theme.px
        pg.columnconfigure(0, weight=3)
        pg.columnconfigure(1, weight=2)
        pg.rowconfigure(4, weight=1)
        c = ttk.Frame(pg)
        c.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(c, text="Scheme").pack(side="left")
        self.combo_scheme_var = tk.StringVar(value=self.setup["combo_scheme"] or "LODO")
        self.combo_scheme_cb = ttk.Combobox(c, textvariable=self.combo_scheme_var, values=list(mj.SCHEMES),
                                            state="readonly", width=6)
        self.combo_scheme_cb.pack(side="left", padx=(P(4), P(10)))
        ttk.Label(c, text="Sizes").pack(side="left")
        lo, hi = self.setup["combo_sizes"]
        self.size_lo = tk.StringVar(value=str(lo))
        self.size_hi = tk.StringVar(value=str(hi))
        for var, lab in ((self.size_lo, None), (self.size_hi, "to")):
            if lab:
                ttk.Label(c, text=lab).pack(side="left", padx=P(4))
            sp = ttk.Spinbox(c, from_=1, to=12, width=3, textvariable=var, command=self._combo_count)
            sp.pack(side="left", padx=(P(4), 0))
            sp.bind("<KeyRelease>", lambda e: self._combo_count())
        ttk.Label(c, text="Always include").pack(side="left", padx=(P(10), P(4)))
        self.must_var = tk.StringVar(value=", ".join(self.setup["combo_must"]))
        me = ttk.Entry(c, textvariable=self.must_var, width=22)
        me.pack(side="left")
        me.bind("<KeyRelease>", lambda e: self._combo_count())
        c2 = ttk.Frame(pg)
        c2.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(P(4), 0))
        self.combo_run_btn = ttk.Button(c2, text="Score every combination", style="Accent.TButton",
                                        command=self.act_run_combinations)
        self.combo_run_btn.pack(side="left")
        ttk.Button(c2, text="Cancel", command=self.act_cancel_combinations).pack(side="left", padx=(P(4), 0))
        self.combo_bar = ttk.Progressbar(c2, mode="determinate", maximum=1.0, length=P(120))
        self.combo_bar.pack(side="left", padx=(P(8), 0))
        self.combo_count_label = ttk.Label(pg, text="", justify="left")      # its own line: it grows long
        self.combo_count_label.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(P(4), 0))
        _wrap(self.combo_count_label)
        self.combo_note = ttk.Label(pg, text=COMBO_NOTE % "N", style="Muted.TLabel", justify="left")
        self.combo_note.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(P(2), P(4)))
        _wrap(self.combo_note)
        cols = [Column("features", "Features", width=P(260), fmt=short_text), Column("k", "k", width=P(30), anchor="e"),
                Column("r2", "R2", width=P(60), anchor="e", fmt=lambda v: "%.3f" % v),
                Column("rmse", "RMSE", width=P(64), anchor="e", fmt=lambda v: "%.4g" % v),
                Column("mae", "MAE", width=P(64), anchor="e", fmt=lambda v: "%.4g" % v),
                Column("alpha", "alpha", width=P(60), anchor="e", fmt=lambda v: "%.3g" % v),
                Column("rank", "Rank", width=P(44), anchor="e")]
        self.combo_table = VirtualTable(pg, cols, jobs=self.app.jobs, selectmode="browse",
                                        empty_text="No combinations scored yet", job_name="Combinations")
        self.combo_table.grid(row=4, column=0, sticky="nsew")
        self.combo_chart_host = ttk.Frame(pg)
        self.combo_chart_host.grid(row=4, column=1, sticky="nsew", padx=(P(6), 0))
        b = ttk.Frame(pg)
        b.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(P(4), 0))
        ttk.Button(b, text="Save csv", command=lambda: self.act_save_combinations()).pack(side="left")
        ttk.Button(b, text="Use this combination", command=lambda: self.act_use_combination()).pack(
            side="left", padx=(P(4), 0))

    def _build_perm_controls(self, pg: Any) -> None:
        P = theme.px
        pg.columnconfigure(0, weight=1)
        pg.rowconfigure(2, weight=1)
        c = ttk.Frame(pg)
        c.grid(row=0, column=0, sticky="ew")
        self.perm_run_btn = ttk.Button(c, text="Run %d shuffles" % N_PERMUTATIONS, style="Accent.TButton",
                                       command=self.act_run_permutation)
        self.perm_run_btn.pack(side="left")
        ttk.Button(c, text="Cancel", command=self.act_cancel_permutation).pack(side="left", padx=(P(4), 0))
        self.perm_bar = ttk.Progressbar(c, mode="determinate", maximum=1.0, length=P(120))
        self.perm_bar.pack(side="left", padx=(P(8), 0))
        self.perm_label = ttk.Label(pg, text="", justify="left")
        self.perm_label.grid(row=1, column=0, sticky="ew", pady=(P(4), P(4)))
        _wrap(self.perm_label)
        self.perm_host = ttk.Frame(pg)
        self.perm_host.grid(row=2, column=0, sticky="nsew")

    def _build_charts(self) -> None:
        from semlab.plot import BarChart, BoxChart, HeatMap, Histogram, ScatterChart, WaferMap
        P = theme.px
        pg = self.pages["result"]
        pg.columnconfigure(0, weight=1, uniform="r")
        pg.columnconfigure(1, weight=1, uniform="r")
        pg.rowconfigure(1, weight=1)
        # below RESULT_TWO_MIN the two charts take turns (walk10 at 1280: side by side each was 130 px
        # and the bar labels lost their sign and first digit, "-1.24" read ".24")
        self.result_switch = Segmented(pg, [("parity", "Parity"), ("features", "Features")],
                                       value=self.result_chart, on_change=lambda v: self.act_set_result_chart(v))
        self.result_switch.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, P(4)))
        self.result_switch.grid_remove()
        self.charts["parity"] = ScatterChart(pg, width=P(320), height=P(240))
        self.charts["parity"].grid(row=1, column=0, sticky="nsew", padx=(0, P(4)))
        self.charts["parity"].bind("<Configure>", self._parity_resized, add="+")
        right = ttk.Frame(pg)
        right.grid(row=1, column=1, sticky="nsew")
        self.result_right = right
        pg.bind("<Configure>", lambda e: self._fit_result(e.width), add="+")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=3)
        right.rowconfigure(1, weight=0)            # 2 while the feature scatter shows
        self.charts["bars"] = BarChart(right, width=P(300), height=P(150))
        self.charts["bars"].grid(row=0, column=0, sticky="nsew")
        self.charts["bars"].on_select(lambda i: self.act_pick_bar(i))
        self.charts["fscatter"] = ScatterChart(right, width=P(300), height=P(100))
        self.charts["fscatter"].grid(row=1, column=0, sticky="nsew", pady=(P(4), 0))
        self.charts["fscatter"].grid_remove()          # shown once a bar is clicked
        self.charts["fscatter"].set_empty_message("Click a bar to see that feature against TEM")
        # D-34: one line under the selected features, what auto chose and what pruning dropped; cut in
        # the middle to the width (the bars keep their height at 1280x775), the whole sentence on hover
        self.prune_note = ""
        self.prune_label = ttk.Label(right, text="", style="Muted.TLabel", anchor="w")
        self.prune_label.grid(row=2, column=0, sticky="ew", pady=(P(2), 0))
        self.prune_label.bind("<Configure>", lambda e: self._fit_prune_note(e.width), add="+")
        self._tips_prune = Tooltip(self.prune_label, lambda e: self.prune_note
                                   if str(self.prune_label.cget("text")) != self.prune_note else None)
        self.prune_label.grid_remove()
        # W7-ui-fit-and-radius: the run's own dies against the wafer radius, a page beside Result (one chart a page)
        rp = self.pages["radius"]
        rp.columnconfigure(0, weight=1)
        rp.rowconfigure(0, weight=1)
        from semlab.ui.widgets.radius import RUN_Y_TITLE, X_TITLE, make_chart
        self.charts["radius"] = make_chart(rp, width=P(320), height=P(240))
        self.charts["radius"].grid(row=0, column=0, sticky="nsew")
        self.charts["radius"].set_axis_labels(X_TITLE, RUN_Y_TITLE)
        self.charts["radius"].set_empty_message("Run to see each die's prediction against the wafer radius")
        lo = self.pages["residuals"]          # its own page: at 1280x775 four charts on one are too small
        lo.columnconfigure(0, weight=1)
        lo.rowconfigure(1, weight=1)
        rb = ttk.Frame(lo)
        rb.grid(row=0, column=0, sticky="ew")
        ttk.Label(rb, text="Residuals").pack(side="left")
        self.res_var = tk.StringVar(value="By wafer")
        self.res_cb = ttk.Combobox(rb, textvariable=self.res_var, values=["By wafer", "By die"], state="readonly",
                                   width=26)
        self.res_cb.pack(side="left", padx=(P(4), 0))
        self.res_cb.bind("<<ComboboxSelected>>", lambda e: self.act_set_residuals(self.res_var.get()))
        self.res_host = ttk.Frame(lo)
        self.res_host.grid(row=1, column=0, sticky="nsew")
        self.res_host.columnconfigure(0, weight=1)
        self.res_host.rowconfigure(0, weight=1)
        self.charts["box"] = BoxChart(self.res_host, width=P(300), height=P(140))
        self.charts["box"].grid(row=0, column=0, sticky="nsew")
        self.charts["resmap"] = WaferMap(self.res_host, width=P(300), height=P(140))
        self.charts["resmap"].grid(row=0, column=0, sticky="nsew")
        self.charts["resmap"].grid_remove()
        fp = self.pages["folds"]
        fp.columnconfigure(0, weight=1)
        fp.rowconfigure(0, weight=1)
        self.fold_table = VirtualTable(fp, [Column("group", "Fold")], jobs=self.app.jobs, show_filter=False,
                                       empty_text="No folds", job_name="Folds")
        self.fold_table.grid(row=0, column=0, sticky="nsew")
        st = self.pages["stability"]
        st.columnconfigure(0, weight=1)
        # the heat map keeps the room it draws in, the table under it gives way and scrolls: at 1280x775 at
        # 125 % the heat map had 528 x 150 px and read "Too small" (W5-qa-d45 D15 log, W4-ui-budgets item 5);
        # ten features in six folds draw from about 200 px high at 125 %
        st.rowconfigure(0, weight=3, minsize=P(STABILITY_HEAT_MIN))
        st.rowconfigure(1, weight=2)
        self.charts["heat"] = HeatMap(st, width=P(480), height=P(240))
        self.charts["heat"].grid(row=0, column=0, sticky="nsew")
        cols = [Column("feature", "Feature", width=P(150), fmt=short_name),
                Column("freq", "Selected %", width=P(76), anchor="e", fmt=lambda v: "%.0f" % v),
                Column("rank", "Mean rank", width=P(70), anchor="e", fmt=lambda v: "" if v != v else "%.2g" % v),
                Column("coef", "Coef mean", width=P(76), anchor="e", fmt=lambda v: "" if v != v else "%.3g" % v),
                Column("sd", "Coef sd", width=P(64), anchor="e", fmt=lambda v: "" if v != v else "%.3g" % v),
                Column("sign", "Sign agreement %", width=P(110), anchor="e",
                       fmt=lambda v: "" if v != v else "%.0f" % v),
                Column("final", "In model", width=P(64)), Column("note", "Note", width=P(260))]
        self.stab_table = VirtualTable(st, cols, jobs=self.app.jobs, show_filter=False, empty_text="No run yet",
                                       job_name="Stability")
        self.stab_table.grid(row=1, column=0, sticky="nsew", pady=(P(4), 0))
        sb = ttk.Frame(st)
        sb.grid(row=2, column=0, sticky="ew", pady=(P(4), 0))
        ttk.Button(sb, text="Export fold csv", command=lambda: self.act_export_fold_csv()).pack(side="left")
        self.charts["combos"] = ScatterChart(self.combo_chart_host, width=P(260), height=P(200))
        self.combo_chart_host.columnconfigure(0, weight=1)
        self.combo_chart_host.rowconfigure(0, weight=1)
        self.charts["combos"].grid(row=0, column=0, sticky="nsew")
        self.charts["combos"].set_empty_message("RMSE against k appears here")
        self.charts["hist"] = Histogram(self.perm_host, width=P(480), height=P(260))
        self.perm_host.columnconfigure(0, weight=1)
        self.perm_host.rowconfigure(0, weight=1)
        self.charts["hist"].grid(row=0, column=0, sticky="nsew")
        self.charts["hist"].set_empty_message("Run the shuffles to see the R2 chance gives")
        self.charts["parity"].set_empty_message("Run to see predicted against TEM")
        self.charts["bars"].set_empty_message("Selected features")
        self.charts["box"].set_empty_message("Residuals")
        self.charts["heat"].set_empty_message("Run to see which features each fold selected")
        self._show_page()
        self._show_results()
        if self.visible:
            self.refresh(frozenset(["*"]))
        else:
            self.tracker.changed(frozenset(["*"]))

    # ================================================================== context
    def refresh(self, changed: Any) -> None:
        st = self.app.state
        wk = rows_words.where_key(self._where())     # D-44: other rows are another context (D11)
        ctx = (st.sem_dataset, st.carearea, st.tem_dataset, wk)
        if ctx != self._ctx:
            if self._ctx is not None:
                self._clear_results("")       # D11: never another context's numbers
                if self.running is None:
                    self._progress(0.0, "")
            self._ctx = ctx
            self.tables = None
            self.facts = None
            self.combo = None
            self.combo_error = ""
            self._fill_train()                # never another context's wafers (D11)
        if st.sem_dataset is None or st.carearea is None:
            # D-27: one care area is always chosen; nothing is loaded before it is known
            self.prep = None
            self.facts = None
            self._fill_pool()
            self._update_ready()
            self._show_results()
            return
        # W3-ui-few-dies: a collection trains on the rows of the dies with TEM (project.prepare_training),
        # so its table follows the TEM dataset too
        self._show_rows_line()
        w = self._where()
        want = (st.sem_dataset, st.carearea, st.tem_dataset if is_collection(st.sem_dataset) or w else None, wk)
        if self.prep is None or self._prep_for != want or "*" in changed:
            self._asked_for = want
            self.app.prepared(self._prepared, key=self.key("table"), training=True,
                              on_error=self._prepare_failed)
            return
        self._check_ready()

    def _prepared(self, prep: Any) -> None:
        self.prep = prep
        self._prep_for = self._asked_for
        self.rows_error = ""
        self._fill_pool()
        self._check_ready()

    def _prepare_failed(self, exc: BaseException, text: str) -> None:
        """A table under the Rows line's conditions that keeps no row, or names a column a csv lacks, is said in
        the readiness list with what to do (D-44), never as an empty table; any other failure as before."""
        if self._where():
            from semlab.ui.project import NoRowKept
            words = str(exc).strip()
            if not isinstance(exc, NoRowKept):
                words = "The rows cannot be kept by %s: %s" % (rows_words.where_text(self._where()), words)
            self.rows_error = words.rstrip(".") + ". Change the rows (Rows in the top bar), or keep every row."
            self.prep = None
            self.facts = None
            self._prep_for = self._asked_for
            self._fill_pool()
            self._fill_train()
            self._update_ready()
            return
        self._set_message("Cannot load the dataset: %s" % exc)

    def _check_ready(self) -> None:
        st = self.app.state
        if self.prep is None or self.app.ws is None:
            return
        self.submit(mj.readiness, self.app.ws, self.app.tem_cache, self.app.store, self.prep, st.sem_dataset,
                    st.tem_dataset, name="Checking what the model needs", view="ready", on_done=self._facts_in)

    def _facts_in(self, facts: Dict[str, Any]) -> None:
        st = self.app.state
        if (facts["sem_id"], facts["tem_id"], facts["carearea"]) != (st.sem_dataset, st.tem_dataset, st.carearea):
            return
        self.facts = facts
        if not self.name_var.get() or self.name_var.get().startswith("ridge-"):
            self.name_var.set(facts["next_name"])
        self._scope_words()
        self._fill_pool()
        self._update_level_widgets()
        self._update_ready()
        self._show_results()
        self._reload_image_sets()

    # ------------------------------------------------------------------ image features (ui.md 7)
    def _reload_image_sets(self) -> None:
        if self.app.store is None:
            return
        self.submit(_list_image_sets, self.app.store, name="Reading the image feature sets", view="img_sets",
                    on_done=self._image_sets_in)

    def _image_sets_in(self, sets: List[Dict[str, Any]]) -> None:
        self.img_sets = sets
        labels = [IMG_NONE] + [s["label"] for s in sets]
        self.img_cb.configure(values=labels)
        want = self._img_wanted
        if want is None:
            want = self.img_set["name"] if self.img_set else self.app.settings.get("model.image_set", None)
        names = [s["name"] for s in sets]
        if want and want in names and self.prep is not None:
            self.act_set_image_set(want)
        elif want and want not in names:
            if self.img_set is not None or self._img_wanted:
                self.status("The image feature set %s is gone: image features are off." % want, "warn")
            self.img_set = None
            self.img_var.set(IMG_NONE)
            self._img_wanted = None
            self._fill_pool()
            self._update_ready()

    def act_set_image_set(self, name: Optional[str]) -> bool:
        """Tick a saved image feature set (by name or its list label): its IMG_<channel>_<feature>
        columns join the pool ("Enters as: one value per site"); `none` takes them out."""
        s = next((x for x in self.img_sets if name in (x["name"], x["label"])), None)
        if s is None:
            self.img_set = None
            self._img_wanted = None
            self.img_var.set(IMG_NONE)
            self.app.settings.set("model.image_set", None)
            self._fill_pool()
            self._update_ready()
            return name in (None, IMG_NONE)
        self.img_var.set(s["label"])
        self.app.settings.set("model.image_set", s["name"])
        if self.prep is None:
            self._img_wanted = s["name"]
            return True
        st = self.app.state
        meta = (self.app.settings.get("images.set_meta", {}) or {}).get(str(s["id"]))
        self.submit(mj.image_set_job, self.app.store, self.app.ws, self.prep, self.app.tem_cache, st.tem_dataset,
                    s["id"], s["name"], meta, name="Reading the image features of %s" % s["name"], view="img_set",
                    on_done=self._image_set_in,
                    on_error=lambda exc, t: self.status("The image feature set cannot be read: %s" % exc, "error"))
        return True

    def _image_set_in(self, img: Dict[str, Any]) -> None:
        new = self.img_set is None or self.img_set["id"] != img["id"]
        self.img_set = img
        self._img_wanted = None
        self._fill_pool()
        if new and self.prep is not None and not getattr(self, "_loading", None):
            self.act_set_pool(list(self._pool()) + [c for c in img["columns"] if c not in self._pool()])
        self._update_ready()

    # ================================================================== setup
    def _save_setup(self) -> None:
        keep = {k: v for k, v in self.setup.items() if k not in ("residuals", "nested_rank")}
        keep["combo_sizes"] = list(keep["combo_sizes"])
        self.app.settings.set("model.setup", keep)

    def _candidates(self) -> List[Tuple[str, str]]:
        """Every feature of the care area (D-31), with its location group, aligned groups first. Only a
        DIE model averaged over "the positions TEM cuts" takes the aligned groups alone."""
        if self.prep is None:
            return []
        level = self.setup["level"]
        groups = (self.facts or {}).get("groups") or [{"name": g.name, "features": list(g.features),
                                                         "aligned": False} for g in self.prep.groups]
        only_aligned = level == "DIE" and self.setup["die_features"] == "aligned"
        out = []
        for g in sorted(groups, key=lambda g: not g["aligned"]):
            if g["aligned"] or not only_aligned:
                out.extend((f, g["name"]) for f in g["features"])
        img = getattr(self, "img_set", None)
        if img:
            out.extend((c, "Image set %s" % img["name"]) for c in img["columns"])
        return out

    def _main(self) -> Optional[str]:
        """The main feature of the TEM dataset in this care area (D-32), when it is a candidate."""
        m = (self.facts or {}).get("main")
        return m if m and m in set(f for f, _ in self._candidates()) else None

    def _enters(self) -> Dict[str, str]:
        """{feature: how it enters a row, in words} (D-31): from the built table's report["enters"]
        after a run, else from the group labels."""
        from semlab.ui.project import ENTERS_WORDS, enters_of
        if self.prep is None:
            return {}
        level = "DIE" if self.setup["level"] == "DIE" else "STR"
        how = enters_of(self.prep, (self.facts or {}).get("labels") or {}, level)
        t = self.tables or {}
        rep = (t.get("report") or {}).get("enters") or {}
        if rep and t.get("level", level) == level:
            how.update({str(k): str(v) for k, v in rep.items()})
        img = getattr(self, "img_set", None)
        if img:
            how.update({c: "image" for c in img["columns"]})
        words = dict(ENTERS_WORDS, image=mj.IMAGE_ENTERS)
        from semlab.ui.project import ENTERS_TIPS
        self._enters_tips = {f: ENTERS_TIPS.get(h, "") for f, h in how.items()}
        return {f: words.get(h, h) + (", align it" if h == "site_mean" else "") for f, h in how.items()}

    def _enters_clicked(self, feature: str) -> None:
        """The "align it" link of a feature that enters as its site's mean: the Alignment tab on it."""
        if "align it" in self.pool_list.extra2(feature):
            self.act_align_feature(feature)

    def act_align_feature(self, feature: str) -> None:
        a = self.app.tab("alignment")
        self.app.select_tab("alignment")
        a.act_set_feature(feature)

    def _group_tip(self, feature: str) -> Optional[str]:
        if self.prep is None:
            return None
        g = self.prep.group_of.get(feature)
        if g is None:
            return "%s: one value per die" % feature
        fg = next((x for x in (self.facts or {}).get("groups") or [] if x.get("key") == g.key), None)
        tip = group_tip(g, self.prep, None if fg is None else (fg["label"] if fg["aligned"] else ""))
        how = getattr(self, "_enters_tips", {}).get(feature)
        tip = "%s\n%s %s" % (tip, feature, how) if how and tip else tip
        kind = IMG_KIND_WORDS.get(_img_kinds([feature]).get(feature, ""))
        return "%s\n%s" % (tip, kind) if kind and tip else tip

    def _fill_pool(self) -> None:
        cands = self._candidates()
        words = {}
        if self.prep is not None:      # D-31 words: "G1 TEM positions", "G2 other positions", "site average"
            labels = (self.facts or {}).get("labels")
            for g in self.prep.groups:
                words[g.name] = group_words(g, self.prep, labels)
        main = self._main()
        enters = self._enters()
        self.pool_list.set_items([(f, short_name(f) + ("   TEM" if f == main else ""), words.get(g, g), enters.get(f, ""))
                                  for f, g in cands], keep_state=True)
        names = [f for f, _ in cands]
        if self.prep is not None:
            key = str(self.prep.dataset_id)
            saved = self.pools.get(key)
            ticked = [f for f in saved if f in names] if saved is not None else names
            # D-32: the main feature is ticked when it is first known here (the user may untick it later)
            if main is not None and self._main_seen.get(key) != main:
                self._main_seen[key] = main
                if main not in ticked:
                    ticked = ticked + [main]
            self.pool_list.set_checked(ticked)
        self._pool_changed(save=False)
        if getattr(self, "_loading", None) and self.prep is not None and self.facts is not None:
            self._finish_load()

    # ------------------------------------------------------------------ Load settings into Model (ui.md 8)
    def act_load_settings(self, s: Dict[str, Any]) -> None:
        """The setup of a stored run (Experiments' Load settings into Model, `experiments_jobs.settings_job`):
        level, schemes, selection, alphas, alpha by, keep main; the pool is ticked when the context's table
        is in, and what cannot be restored is named on the status line, never skipped silently."""
        st = s["setup"]
        if st.get("level") in mj.LEVELS:
            self.act_set_level(st["level"])
        if st.get("die_features") in ("all", "aligned"):
            self.act_set_die_features(st["die_features"])
        self.act_set_schemes([x for x in st.get("schemes") or [] if x in mj.SCHEMES])
        if st.get("site_scope") in dict(SCOPE_LABELS):
            self.act_set_site_scope(st["site_scope"])
        if st.get("method") in dict(mj.METHODS):
            self.act_set_selection(st["method"], st.get("n_features"))
        alphas = tuple(float(a) for a in st.get("alphas") or ())

        def same(a: Sequence[float], b: Sequence[float]) -> bool:
            return len(a) == len(b) and all(abs(x - y) <= 1e-12 * max(1.0, abs(y)) for x, y in zip(a, b))
        if not alphas or same(alphas, mj.default_alphas()):
            self.act_set_alphas("Default")
        elif same(alphas, mj.wide_alphas()):
            self.act_set_alphas("Wide")
        else:
            self.act_set_alphas("Typed", ", ".join(repr(a) for a in alphas))
        if st.get("alpha_by") in dict(mj.ALPHA_BY):
            self.act_set_alpha_by(st["alpha_by"])
        self.act_set_keep_main(bool(st.get("keep_main")))
        self.act_set_prune(bool(st.get("prune")))       # D-34: a run stored before it reads back off
        # D-36 (E-195): a run stored before it ranked once on all training rows; its setup does the same
        self.setup["nested_rank"] = bool(st.get("nested_rank", True))
        self.act_set_notes("Settings of #%d %s" % (int(s["exp_id"]), s["name"]))
        key = (s.get("context") or {}).get("sem_dataset")
        if key is not None:
            self.pools[str(key)] = list(s.get("pool") or [])
            # D-44: the run's Rows conditions come back with it (a run without them kept every row)
            # D-48: they are the scope's (top bar), so every tab keeps the same rows
            self.app.scope.store(key, rows_words.clean_where(s.get("where")))
        self._loading = dict(s, key=key)
        im = s.get("image_set")         # ui.md 7: the run's image set ticked again (a gone one is named)
        if im:
            self._img_wanted = str(im["name"])
            self.img_set = None
            self._reload_image_sets()
        elif self.img_set is not None:
            self.act_set_image_set(None)
        if self.prep is not None and self.facts is not None and key is not None and \
                str(self.prep.dataset_id) == str(key):
            self._fill_pool()

    def _finish_load(self) -> None:
        s, self._loading = self._loading, None
        if s.get("key") is not None and str(self.prep.dataset_id) != str(s["key"]):
            self._loading = s           # the context's table is still on its way
            return
        if self._img_wanted is not None:
            self._loading = s           # the run's image set is still being read
            return
        names = [f for f, _ in self._candidates()]
        pool = [f for f in s.get("pool") or [] if f in names]
        gone = [f for f in s.get("pool") or [] if f not in names]
        self.act_set_pool(pool)
        missing = list(s.get("missing") or [])
        if gone:
            missing.append("feature%s not in this SEM data: %s" % ("" if len(gone) == 1 else "s", ", ".join(gone)))
        if s.get("excluded_wafers"):
            missing.append("wafers the run left out of training (%s): untick them under Training dies" % ", ".join(
                str(w) for w in s["excluded_wafers"]))
        self.load_missing = missing
        text = "Settings of #%d %s loaded: %d of %d features ticked" % (int(s["exp_id"]), s["name"], len(pool),
                                                                         len(s.get("pool") or []))
        alone = s.get("run_alone")      # D-36 (E-194): Experiments' "Use the main feature alone"
        if alone:
            self.act_set_notes("%s alone, the settings of #%d %s" % (alone, int(s["exp_id"]), s["name"]))
            ok = bool(pool) and self.act_run()
            text = ("Running #%d %s again with %s alone (selection None)" if ok else
                    "#%d %s with %s alone (selection None) is set up: Run when ready") % (
                int(s["exp_id"]), s["name"], alone)
        if missing:
            self.status(text + "; not restored: " + "; ".join(missing), "warn")
        else:
            self.status(text + "; everything restored", "ok")
        self.load_text = text

    def _pool(self) -> List[str]:
        names = [f for f, _ in self._candidates()]
        on = set(self.pool_list.checked())
        return [f for f in names if f in on]

    def _pool_changed(self, save: bool = True) -> None:
        n = len(self._candidates())
        pool = self._pool()
        self.pool_label.configure(text="%d of %d candidates" % (len(pool), n))
        if save and self.prep is not None:
            self.pools[str(self.prep.dataset_id)] = pool
            self.app.settings.set("model.pools", self.pools)
        self._selection_note()
        self._update_ready()
        self._combo_count()

    def _schemes_changed(self) -> None:
        self.setup["schemes"] = [s for s in mj.SCHEMES if self.scheme_vars[s].get()]
        self._save_setup()
        if "LOFO" in self.setup["schemes"]:          # the site scope matters to LOFO only
            self.scope_row.grid()
        else:
            self.scope_row.grid_remove()
        self.coincide = ""
        _note(self.coincide_label, "")
        self._update_ready()

    def _selection_changed(self) -> None:
        self.setup["method"] = {t: k for k, t in mj.METHODS}[self.method_var.get()]
        k = self.k_var.get()
        self.setup["n_features"] = None if k == "auto" else int(k)
        self._save_setup()
        self._selection_note()

    def _selection_note(self) -> None:
        text = ""
        m, k = self.setup["method"], self.setup["n_features"]
        n = len(self._pool())
        if m == "best":
            c = mj.best_subsets(n, k)
            text = "Best subset scores %d subsets of the pool in each fold" % c
            if c > mj.BEST_MAX_SUBSETS:
                text += "; above %d it falls back to Forward" % mj.BEST_MAX_SUBSETS
        elif m == "none" and k:
            text = "Selection None keeps every feature of the pool: the number is ignored"
        elif k and n and k > n:
            text = "The pool has %d features: %d will be kept" % (n, n)
        self.best_note = text
        _note(self.best_label, text)

    def _alphas_changed(self, save: bool = True) -> None:
        self.setup["alphas"] = self.alpha_var.get()
        self.setup["alpha_text"] = self.alpha_text_var.get()
        typed = self.setup["alphas"] == "Typed"
        self.alpha_entry.state(["!disabled"] if typed else ["disabled"])
        if typed:
            self.alpha_entry.grid()
        else:
            self.alpha_entry.grid_remove()
        if save:
            self._save_setup()
        self._update_ready()

    def _alphas(self) -> Tuple[float, ...]:
        kind = self.setup["alphas"]
        if kind == "Wide":
            return mj.wide_alphas()
        if kind == "Typed":
            return mj.parse_alphas(self.setup["alpha_text"])
        return mj.default_alphas()

    def _update_level_widgets(self) -> None:
        level = self.setup["level"]
        self.level_seg.set(level)
        if level in ("DIE", "Compare"):
            self.die_frame.grid()
        else:
            self.die_frame.grid_remove()
        notes = []
        for lv in mj.LEVELS:
            why = mj.level_refusal(self.facts, lv)
            self.level_seg.set_enabled(lv, not why or lv == level)
            if why and lv != level:          # the level chosen says why in the checklist, once
                notes.append("%s: %s" % (lv, why))
        if level == "DIE" and self.facts and 3 <= self.facts["dies_with_tem"] < 8:
            n = self.facts["dies_with_tem"]
            notes.append("%d dies: %d points; this score means little." % (n, n))
        if level in ("STR", "Compare") and self.facts and self.facts["dies_with_tem"] == 2:
            notes.append("2 dies with TEM: each fold trains on one die; treat the score as a first look.")
        _note(self.level_note, "\n".join(notes))
        if hasattr(self, "train_tree"):
            self._fill_train()            # the rows that enter depend on the level

    # ------------------------------------------------------------------ Training dies (D-25)
    def _excluded(self) -> List[Tuple[str, str]]:
        return [tuple(w) for w in self.excluded.get(str(self.app.state.sem_dataset), [])]

    def _eff_facts(self) -> Optional[Dict[str, Any]]:
        """The facts with the unticked wafers left out (their dies do not train)."""
        f = self.facts
        if not f or not f.get("per_wafer"):
            return f
        ex = set(self._excluded())
        keep = [r for r in f["per_wafer"] if tuple(r["wafer"]) not in ex and r["dies_tem"]]
        g = dict(f)
        g["dies_with_tem"] = int(sum(r["dies_tem"] for r in keep))
        g["wafers_with_tem"] = len(keep)
        return g

    def _train_tip(self, e: Any = None) -> Optional[str]:
        """A Training dies row: its wafer and csv whole when cut, and what a display name stands for (D-49)."""
        if e is None:
            return None
        iid = self.train_tree.identify_row(e.y)
        hit = self._train_whole.get(iid) if iid else None
        if hit is None:
            return None
        from semlab.ui.project import wafer_tip
        w, name, src = hit
        more = wafer_tip(*w)
        if more:
            return more
        cut = self.train_tree.item(iid, "text") != name or str(self.train_tree.set(iid, "csv")) != str(src or "")
        return ("%s (csv %s)" % (name, src) if src else name) if cut else None

    def _fill_train(self) -> None:
        t = self.train_tree
        t.delete(*t.get_children())
        rows = (self.facts or {}).get("per_wafer") or []
        ex = set(self._excluded())
        level = self.setup["level"]
        n_d = n_w = n_r = n_pred = 0
        self._train_whole = {}           # type: Dict[str, Any]   iid -> (wafer, its name, its csv's name), whole
        shown_names, shown_csv = [], []     # W15 H: whole names; the columns are as wide as the longest, the bar scrolls
        for i, r in enumerate(rows):
            w = tuple(r["wafer"])
            ready = r["dies_tem"] > 0 and (r["aligned"] or level == "DIE")
            use = ready and w not in ex
            aligned = r["dies_tem"] if ready else 0
            nrows = (r["rows_die"] if level == "DIE" else r["rows_str"]) if use else 0
            # D-49: the wafer and its csv by their display names (project.wafer_label / csv_label), cut with " …" to
            # their columns, the whole in the table's tooltip (_train_tip)
            name = wafer_label(*w)
            src = csv_label(name=r["source"]) if r["source"] else r["source"]
            self._train_whole[str(i)] = (w, name, src)
            shown_names.append(name)
            shown_csv.append(str(src or ""))
            t.insert("", "end", iid=str(i), text=name,
                     values=(str(src or ""), r["dies_tem"], aligned, nrows, (OK_MARK if use else "") if ready else "-"))
            if use:
                n_d += r["dies_tem"]
                n_w += 1
                n_r += nrows
            if not r["dies_tem"]:
                n_pred += 1
        fit_tree(t, {"#0": shown_names, "csv": shown_csv})
        if not rows:
            # a context change empties the table until the new facts come: its height and columns stay, or the
            # whole setup column was laid out twice, 28-37 ms of Tk in the first paint of each care-area or Rows
            # change (W6-ui-after-scope)
            self._hold_rows_line()
            self.train_label.configure(text="")
            return
        # D-55 item 10: three rows high and the same columns whatever the data (they scroll); the height followed the
        # rows (1 to 3) and the csv column came and went with the names
        if int(t.cget("height")) != 3:
            t.configure(height=3)
        txt = "%d dies on %d wafer%s, %d rows" % (n_d, n_w, "" if n_w == 1 else "s", n_r)
        if n_pred:
            txt += "; %d wafer%s no TEM (prediction only)" % (n_pred, " has" if n_pred == 1 else "s have")
        if ex:
            txt += "; %d left out by you (to predict as unseen)" % len([w for w in ex if any(
                tuple(r["wafer"]) == w for r in rows)])
        self.train_label.configure(text=txt)
        self._hold_rows_line()

    def _train_shown(self) -> bool:
        if self.train_open is not None:
            return self.train_open
        return self.setup_canvas.winfo_height() >= theme.px(TRAIN_OPEN_HEIGHT)

    def _fit_train(self) -> None:
        shown = self._train_shown()
        self.train_btn.configure(text="Hide wafers" if shown else "Show wafers")
        if shown == bool(self.train_host.winfo_manager()):
            return
        for w in (self.train_host, self.train_sb):
            if shown:
                w.grid()
            else:
                w.grid_remove()
        self.train_btn.configure(text="Hide wafers" if shown else "Show wafers")

    def act_show_training_wafers(self, show: bool) -> None:
        """The Training dies table: shown or folded away (on a short window it starts folded)."""
        self.train_open = bool(show)
        self._fit_train()

    def _train_clicked(self, e: Any) -> Optional[str]:
        iid = self.train_tree.identify_row(e.y)
        rows = (self.facts or {}).get("per_wafer") or []
        if iid and int(iid) < len(rows):
            w = tuple(rows[int(iid)]["wafer"])
            self.act_set_wafer_use(w, w in set(self._excluded()))
        return "break"

    def act_set_wafer_use(self, wafer: Sequence[str], use: bool) -> None:
        """The "use" tick of a wafer in Training dies: unticked, its TEM stays out of training."""
        key = str(self.app.state.sem_dataset)
        ex = [tuple(w) for w in self.excluded.get(key, []) if tuple(w) != tuple(wafer)]
        if not use:
            ex.append(tuple(wafer))
        self.excluded[key] = [list(w) for w in ex]
        self.app.settings.set("model.excluded", dict(self.excluded))
        self._fill_train()
        self._update_ready()

    def _readiness(self) -> List[Dict[str, Any]]:
        st = self.app.state
        lines = mj.readiness_lines(self._eff_facts(), self.setup["level"], self.setup["schemes"],
                                   self.setup["die_features"], st.sem_dataset is not None, st.tem_dataset is not None)
        # D-27: one care area, one landing energy; the first line names the one in use
        if st.carearea is None:
            lines.insert(0, {"text": CAREAREA_MISSING, "ok": False, "fix": None})
        else:
            lines.insert(0, {"text": carearea_text(st.carearea), "ok": True, "fix": None})
        # D-44: the Rows line's conditions that leave nothing to train on are said here, with the list to change
        w = self._where()
        if w and self.rows_error:
            lines.append({"text": "Rows: " + self.rows_error, "ok": False, "fix": "rows"})
        elif w and self.facts is not None and st.tem_dataset is not None and not self.facts.get("dies_with_tem"):
            lines.append({"text": "Rows: the rows kept by %s hold no die with TEM. Change the condition, or keep "
                                  "every row." % rows_words.where_text(w), "ok": False, "fix": "rows"})
        why = mj.level_refusal(self._eff_facts(), self.setup["level"])
        if why and all(l["ok"] for l in lines):       # said once: a failing line may already say it
            lines.append({"text": why, "ok": False, "fix": None})
        if self.prep is not None and not self._pool():
            lines.append({"text": "Tick at least one feature of the pool", "ok": False, "fix": None})
        img = mj.image_readiness(getattr(self, "img_set", None), self._excluded())
        if img is not None and st.tem_dataset is not None:
            lines.append(img)
        try:
            self._alphas()
        except ValueError as exc:
            lines.append({"text": "Alphas: %s" % exc, "ok": False, "fix": None})
        return lines

    def _is_ready(self) -> bool:
        return self.facts is not None and all(l["ok"] for l in self._readiness())

    def _update_ready(self) -> None:
        P = theme.px
        lines = self._readiness()
        busy = self.running is not None
        self.run_btn.state(["!disabled"] if self.facts is not None and all(l["ok"] for l in lines) and not busy
                           else ["disabled"])
        self.cancel_btn.state(["!disabled"] if busy else ["disabled"])
        st = self.app.state
        self._hold_ready(self.facts is None and not self.rows_error and st.sem_dataset is not None
                         and st.carearea is not None)
        if lines == getattr(self, "_ready_lines", None):
            return                       # the same checklist: no widget is rebuilt
        self._ready_lines = lines
        good = [l["text"] for l in lines if l["ok"] and not l["text"].endswith(" picked")]
        shown = [l for l in lines if not l["ok"]]
        if good:                         # what is in place: one line; what is missing: a line each
            shown.insert(0, {"text": "; ".join(good), "ok": True, "fix": None})
        # D-55 (W7-ui-layout-rest): READY_SLOTS lines of one line each, whatever the data says; what does not fit
        # stands in the last line's "more..." (the whole of each line in its tooltip when it is cut)
        if len(shown) > READY_SLOTS:
            rest = shown[READY_SLOTS - 1:]
            shown = shown[:READY_SLOTS - 1] + [{
                "text": "%d more to do: %s" % (len(rest), "; ".join(l["text"] for l in rest)), "ok": False, "fix": None,
                "tip": "\n".join(l["text"] for l in rest)}]
        self._size_ready()
        # W6-ui-after-scope: the rows are kept and only their words change where their buttons stay the same. Every
        # row destroyed and made again (each new label first laid out unwrapped, as wide as its words) re-laid the
        # whole setup column out twice per context change: 55-65 ms of Tk each time, 120 ms with a collection
        old = list(self.__dict__.get("_ready_shown") or [])
        labels = self.__dict__.setdefault("_ready_labels", [])
        for i, line in enumerate(shown):
            words = "%s %s" % (OK_MARK if line["ok"] else NO_MARK, line["text"])
            style = "Card.TLabel" if line["ok"] else "CardError.TLabel"
            if i < len(self.ready_rows) and i < len(old) and _ready_parts(old[i]) == _ready_parts(line):
                lab = labels[i]
                if lab.whole_text != words:
                    lab.configure(text=words)
                if str(lab.cget("style")) != style:
                    lab.configure(style=style)
                continue
            wrap = int(float(str(labels[i].cget("wraplength")) or 0)) if i < len(labels) else \
                (int(float(str(labels[-1].cget("wraplength")) or 0)) if labels else 0)
            if i < len(self.ready_rows):
                self.ready_rows[i].destroy()
            row, lab = self._ready_row(i, line, words, style, wrap)
            if i < len(self.ready_rows):
                self.ready_rows[i], labels[i] = row, lab
            else:
                self.ready_rows.append(row)
                labels.append(lab)
        for w in self.ready_rows[len(shown):]:
            w.destroy()
        del self.ready_rows[len(shown):]
        del labels[len(shown):]
        self._ready_shown = [dict(l) for l in shown]

    def _hold_ready(self, hold: bool) -> None:
        """While the facts of a new context are read, the readiness lines keep the height they had (W6-ui-after-scope:
        "Care area 500; TEM positions aligned; 25 dies with TEM ..." went to "Care area 500" and back, three lines to
        one and back, and each time the setup column below was laid out again, 40-50 ms of Tk twice per change of
        care area or Rows). Released when the facts are in (or the rows keep none); then the lines take their own
        height once."""
        f = self.ready_frame
        held = self.__dict__.get("_ready_held")
        if hold:
            if held is None:
                n = int(f.grid_size()[1])
                held = self._ready_held = [int(f.grid_bbox(0, i)[3]) for i in range(n)]
                for i, h in enumerate(held):
                    f.rowconfigure(i, minsize=h)
        elif held is not None:
            self._ready_held = None
            for i in range(len(held)):
                f.rowconfigure(i, minsize=0)

    def _size_ready(self) -> None:
        """D-55: the readiness list is READY_SLOTS lines high from the start, each as high as a small button (the
        tallest a line holds), so the Run card never moves with what the list says (it took one to five lines)."""
        import tkinter.font as tkfont
        P = theme.px
        key = (tkfont.nametofont("TkDefaultFont").metrics("linespace"), P(100))
        if self.__dict__.get("_ready_size_key") == key:
            return
        self._ready_size_key = key
        probe = ttk.Button(self.ready_frame, text="Open Alignment", style="Small.TButton")
        line_h = max(probe.winfo_reqheight(), key[0] + P(4))
        probe.destroy()
        self.ready_frame.configure(height=READY_SLOTS * line_h)
        self.ready_frame.grid_propagate(False)

    def _ready_row(self, i: int, line: Dict[str, Any], words: str, style: str, wrap: int) -> Tuple[Any, Any]:
        """One line of the readiness list: its words on one line, cut after a whole word (the whole in its tooltip),
        "more..." beside them with the whole note, and the line's buttons. `wrap` is not used since D-55."""
        P = theme.px
        row = ttk.Frame(self.ready_frame)
        row.grid(row=i, column=0, sticky="ew")
        row.columnconfigure(0, weight=1)
        lab = CutLabel(row, text=words, style=style)
        lab.grid(row=0, column=0, sticky="ew")
        col = 1
        if line.get("tip"):          # the whole note behind "more..." (the layouts note, W6-ui-scope-rows)
            more = ttk.Label(row, text="more...", style="CardMuted.TLabel", cursor="hand2")
            more.grid(row=0, column=col, sticky="w", padx=(P(4), 0))
            col += 1
            Tooltip(more, lambda e=None, t=line["tip"]: t)
            if line.get("fix"):
                more.bind("<Button-1>", lambda e=None, t=line["fix"]: self.app.select_tab(t), add="+")
        if not line["ok"] and line["fix"] == "rows":        # D-44: the list under the Rows line
            ttk.Button(row, text="Change rows...", style="Small.TButton",
                       command=lambda: self.act_open_rows(True)).grid(row=0, column=col, padx=(P(4), 0))
            # E31 (W6-ui-after-scope): "Every row" too, as in the Features and Alignment notes
            ttk.Button(row, text="Every row", style="Small.TButton", width=-4,
                       command=lambda: self.app.scope.act_apply({})).grid(row=0, column=col + 1, padx=(P(4), 0))
        elif not line["ok"] and line["fix"]:
            ttk.Button(row, text="Open %s" % line["fix"].title(), style="Small.TButton",
                       command=lambda t=line["fix"]: self.app.select_tab(t)).grid(row=0, column=col, padx=(P(4), 0))
        return row, lab

    # ================================================================== the run
    def _setup_dict(self, scheme: str, level: str) -> Dict[str, Any]:
        r = self.running or {}
        main = r.get("main") if r else self._main()
        pool = r.get("pool") if r else self._pool()
        main = main if main in (pool or []) else None
        sel = {"method": self.setup["method"], "n_features": self.setup["n_features"],
               # D-32: every fold keeps the main feature (SelectionConfig.keep), ticked by default
               "keep": [main] if main and self.setup["keep_main"] else [],
               # D-34: ValidationConfig.from_dict reads a missing "prune" as off (an old record)
               "prune": bool(self.setup["prune"]),
               # D-36 (E-195): sent explicitly; a missing key reads back as the old auto
               "nested_rank": bool(self.setup.get("nested_rank", True))}
        return {"scheme": scheme, "level": level, "alphas": list(self._alphas()), "site_scope": self.setup["site_scope"],
                "selection": sel, "alpha_by": self.setup["alpha_by"], "main_feature": main}

    def act_run(self) -> bool:
        if not self.built or self.running is not None or not self._is_ready():
            return False
        st = self.app.state
        self._clear_results("")
        self.running = {"ctx": self._ctx, "level": self.setup["level"],
                        "pool": self._pool(), "name": self.name_var.get().strip() or self.facts["next_name"],
                        "notes": self.notes_var.get(), "queue": [], "t0": time.perf_counter(), "saved": 0,
                        "die_features": self.setup["die_features"], "main": self._main()}
        self._progress(None, "Building the modelling table")
        self._update_ready()
        self.submit(mj.build_tables, self.app.ws, self.app.tem_cache, self.prep, st.sem_dataset, st.tem_dataset,
                    self.setup["level"], self.setup["die_features"], self.setup["schemes"], self.setup["site_scope"],
                    self._excluded(), self.img_set, self._pool(),
                    name="Building the modelling table", view="run", on_done=self._tables_built,
                    on_error=self._run_failed)
        return True

    def _tables_built(self, t: Dict[str, Any]) -> None:
        r = self.running
        if r is None:
            return
        self.tables = t
        r["tables"] = t
        self.coincide = t["scheme_note"]
        _note(self.coincide_label, self.coincide)
        level = r["level"]
        for p in t["plan"]:
            if level == "Compare":
                r["queue"].extend([(p, "STR"), (p, "DIE")])
            else:
                r["queue"].append((p, level))
        if not r["queue"]:
            self._run_failed(Exception("No scheme is left to run"), "")
            return
        r["n_steps"] = len(r["queue"])
        r["pending_compare"] = {}
        st = self.app.state
        tem_name = (self.facts or {}).get("tem_name", "")
        r["data"] = mj.data_dict(None, self.prep, st.sem_dataset, st.tem_dataset, st.carearea, t,
                                 r["die_features"], r["pool"])
        r["data"]["tem_dataset"]["name"] = tem_name
        r["data"]["tem_dataset"]["n_values"] = int((self.facts or {}).get("n_tem_values", 0))
        main = r.get("main")
        r["data"]["main_feature"] = main if main in r["pool"] else None        # D-32, contracts 1.8
        # D-41, D-45: what a wafer was for this run (LOWO's folds and the training wafers are named so)
        r["data"]["wafer_by"] = str(getattr(self.prep, "wafer_by", "ids") or "ids")
        # D-44 (contracts 2.5): the Rows line's conditions the table was read under, and the rows they keep
        where = rows_words.clean_where(getattr(self.prep, "where", None))
        if where:
            r["data"]["where"] = where
            same = rows_words.where_key(self._where()) == rows_words.where_key(where)
            c = self.app.scope.counts_now() if same else None
            if c and c.get("total"):
                r["data"]["where_rows"] = {"kept": c.get("kept"), "total": c.get("total"),
                                           "exact": bool(c.get("exact", True))}
        t["level"] = "DIE" if level == "DIE" else "STR"
        self._fill_pool()                      # "Enters as" now from the table's report["enters"]
        # W11-ui-recipe C: a model that trains with image features keeps the settings they were made under (the digest,
        # the recipe's name); csv that do not share one digest refuse the run, in the store's words
        self._progress(None, "Reading the settings of the image features")
        self.submit(mj.image_record_job, self.app.ws, member_ids(self.prep), st.carearea, r["pool"],
                    name="Reading the settings of the image features", view="run", on_done=self._record_ready,
                    on_error=self._run_failed)

    def _record_ready(self, record: Dict[str, Any]) -> None:
        r = self.running
        if r is None:
            return
        r["image_record"] = dict(record or {})
        self._next_step()

    def _next_step(self) -> None:
        r = self.running
        if r is None:
            return
        if not r["queue"]:
            self._run_done()
            return
        plan, level = r["queue"].pop(0)
        r["step"] = {"plan": plan, "level": level, "label": mj.plan_label(plan), "folds": None, "final": None,
                     "t0": time.perf_counter()}
        scheme = next((s for s in ("LODO", "LOWO", "LOFO") if s in plan), plan[0])
        t = r["tables"]
        table, other = (t["die"], t["str"]) if level == "DIE" else (t["str"], t["die"])
        r["step"]["table"], r["step"]["other"] = table, other
        self._progress(0.0, "%s %s: preparing" % (level, r["step"]["label"]))
        self.submit(_prepare_step, table, other, r["pool"], self._setup_dict(scheme, level),
                    self.app.jobs.cpu_processes, name="Preparing %s %s" % (level, r["step"]["label"]), view="run",
                    on_done=self._step_prepared, on_error=self._run_failed)

    def _step_prepared(self, pk: Dict[str, Any]) -> None:
        r = self.running
        if r is None:
            return
        from semlab.ml import fit_final_model, run_fold_batch
        step = r["step"]
        step["data"], step["config"], step["n_folds"] = pk["data"], pk["config"], pk["n_folds"]
        step["other"], step["note"] = pk["other"], pk["note"]
        what = "%s %s" % (step["level"], step["label"])
        self._progress(0.0, "%s: fold 0 of %d" % (what, step["n_folds"]))
        sizes = [len(b.folds) for b in pk["batches"]]
        done = [0]

        def item(i: int, res: Any) -> None:
            done[0] += sizes[i]
            self._progress(done[0] / float(max(1, step["n_folds"])),
                           "%s: fold %d of %d" % (what, done[0], step["n_folds"]))

        def folds_done(results: List[Any]) -> None:
            step["folds"] = results
            self._try_finish()

        def final_done(model: Any) -> None:
            step["final"] = model
            self._try_finish()
        self.submit_map(run_fold_batch, pk["batches"], name="Folds of %s" % what, view="folds", on_item=item,
                        on_done=folds_done, on_error=self._run_failed)
        self.submit_process(fit_final_model, pk["data"], pk["config"], r.get("image_record") or None,
                            name="Final model of %s" % what,
                            view="final", on_done=final_done, on_error=self._run_failed)

    def _try_finish(self) -> None:
        r = self.running
        if r is None:
            return
        step = r["step"]
        if step["folds"] is None or step["final"] is None:
            return
        name = r["name"] if r["n_steps"] == 1 else "%s %s%s" % (
            r["name"], step["label"], (" " + step["level"]) if r["level"] == "Compare" else "")
        self._progress(None, "%s %s: saving" % (step["level"], step["label"]))
        st = self.app.state
        self.submit(mj.finish_run, self.app.store, name, step["label"], step["data"], step["config"], step["folds"],
                    step["final"], time.perf_counter() - step["t0"], step["table"], step["other"], r["data"],
                    r["notes"], st.wafer, (r.get("tables") or {}).get("die_radius"), name="Saving %s" % name,
                    view="run", on_done=self._step_saved, on_error=self._run_failed)

    def _step_saved(self, pkg: Dict[str, Any]) -> None:
        r = self.running
        if r is None:
            return
        step = r["step"]
        pkg["table"], pkg["other"], pkg["ctx"] = step["table"], step["other"], r["ctx"]
        if step.get("note"):
            pkg["view"]["warnings"] = list(pkg["view"]["warnings"]) + [step["note"]]
        # the table's notes (W3-ui-few-dies: what the dies-with-TEM load read whole; a DIE table that could
        # not be built for the cross score) go with the run's
        more = [n for n in (r.get("tables") or {}).get("notes") or [] if n not in pkg["view"]["warnings"]]
        if more:
            pkg["view"]["warnings"] = list(pkg["view"]["warnings"]) + more
        pkg["tag"] = ("%s %s" % (step["level"], step["label"])) if r["level"] == "Compare" else step["label"]
        r["saved"] += 1
        r.setdefault("ids", []).append(pkg["exp_id"])
        self.status("Experiment #%d saved: %s" % (pkg["exp_id"], pkg["name"]), "ok")   # one toast per run, at its end
        self.app.bus.publish("experiments", kind="saved", exp_id=pkg["exp_id"])
        mine = r["ctx"] == self._ctx
        if mine:
            self.runs.append(pkg)
            if self.shown is None:
                self.shown = 0
            # a slice of its own: drawing the result page in this callback with the next step and the toast
            # held Tk 49 ms during a run (W3-ui-tabs-e); a timer may run between the two
            self.debounce("show_results", 1, self._show_results)
        if r["level"] == "Compare":
            pend = r["pending_compare"].setdefault(step["label"], {})
            pend[step["level"]] = pkg
            if len(pend) == 2:
                self.submit(mj.compare, self.app.store, pend["STR"], pend["DIE"], name="Comparing the levels",
                            view="compare", on_done=lambda c: self._compared(c, mine),
                            on_error=lambda exc, t: self._set_message("Compare: %s" % exc))
        self._next_step()

    def _compared(self, c: Dict[str, Any], mine: bool) -> None:
        if not mine:
            return
        self.compares[c["label"]] = c
        if self.cell is None:
            self.cell = ("STR", "STR")
        self.debounce("show_results", 1, self._show_results)      # one slice with a saved step's (73 ms)

    def _run_done(self) -> None:
        r = self.running
        self.running = None
        n = r["saved"] if r else 0
        self._progress(1.0, "Done: %d experiment%s saved in %.1f s" % (n, "" if n == 1 else "s",
                                                                       time.perf_counter() - r["t0"] if r else 0.0))
        self.status("Model run finished: %d experiment%s saved" % (n, "" if n == 1 else "s"), "ok")
        ids = (r or {}).get("ids") or []
        if ids:
            # D-26: the toast offers Register model... for the run (the first of a comparison)
            first = int(ids[0])
            self.app.toast("%s saved" % ("Experiment #%d" % ids[0] if len(ids) == 1 else
                                         "%d experiments #%d to #%d" % (len(ids), ids[0], ids[-1])),
                           "Register model...", lambda: self.act_register_model(first), kind="ok")
        self.name_var.set("")
        self._check_ready()
        self._update_ready()

    def act_register_model(self, exp_id: Optional[int] = None, answer: Optional[Dict[str, Any]] = None) -> bool:
        """Register model... from the toast of a finished run (D-26): the run `exp_id`, by default the first
        of the last run."""
        if exp_id is None:
            ids = [p["exp_id"] for p in self.runs]
            if not ids:
                return False
            exp_id = ids[0]
        run = next((p for p in self.runs if p["exp_id"] == exp_id), None)
        from semlab.ui.widgets.register import open_register
        open_register(self.app, int(exp_id), str((run or {}).get("name") or (run or {}).get("tag") or "model"),
                      answer=answer, on_done=lambda res: self.status("#%d registered as %s v%d" % (
                          res["exp_id"], res["name"], res["version"]), "ok"))
        return True

    def _run_failed(self, exc: BaseException, text: str) -> None:
        r = self.running
        self._cancel_run_jobs()
        self.running = None
        line = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
        if r is None or r["ctx"] == self._ctx:
            self._set_message(line)
        self._progress(0.0, "Stopped: %s" % line)
        self._update_ready()

    def _cancel_run_jobs(self) -> None:
        for v in ("run", "folds", "final", "compare"):
            self.app.jobs.cancel_key(self.key(v))

    def act_cancel(self) -> None:
        if self.running is None:
            return
        n = self.running["saved"]
        self._cancel_run_jobs()
        self.running = None
        self._progress(0.0, "Cancelled: %d experiment%s kept" % (n, "" if n == 1 else "s"))
        self.status("Model run cancelled", "warn")
        self._update_ready()

    def _escape(self) -> None:
        if self.visible and self.running is not None:
            self.act_cancel()

    def _progress(self, fraction: Optional[float], text: str) -> None:
        self.progress_text = text
        self.run_label.configure(text=text)          # its room is kept, empty or not (D-55)
        if fraction is None:
            self.run_bar.configure(mode="indeterminate")
        else:
            self.run_bar.configure(mode="determinate", value=fraction)

    # ================================================================== results
    def _clear_results(self, message: str) -> None:
        self.runs = []
        self.compares = {}
        self.shown = None
        self.cell = None
        self.fscatter = None
        self.perm = {}
        self.message = message
        if self.built:
            self._show_results()
            self.compare_page.context_changed()

    def _set_message(self, text: str) -> None:
        self.message = text
        self._show_results()

    def _current(self) -> Optional[Dict[str, Any]]:
        if self.shown is None or not (0 <= self.shown < len(self.runs)):
            return None
        return self.runs[self.shown]

    def relabel(self) -> None:
        """D-49: the Training dies table and the runs held named by the display names of now. The runs' wafer and
        die names are made again from their results (`model_jobs.relabel_views`, a thread job on what the tab holds;
        no table is read, no run starts), then the summary and the page shown are drawn again."""
        if hasattr(self, "train_tree"):
            self._fill_train()
        runs = list(self.runs)
        if not runs:
            return

        def done(news: List[Any]) -> None:
            if [id(p) for p in self.runs[:len(runs)]] != [id(p) for p in runs]:
                return                       # another context's runs since: nothing of these is shown
            for p, new in zip(runs, news):
                if new:
                    p["view"].update(new)
            self.__dict__["_drawn"] = {}     # every page is drawn again when shown
            self._show_results()
        self.submit(mj.relabel_views, [p.get("result") for p in runs], name="Naming the wafers again",
                    view="relabel", on_done=done)

    def _show_results(self) -> None:
        if not self.built:
            return
        if not self.visible:
            self._results_stale = True       # rebuilt on show: a hidden tab spends no Tk time on them
            return
        self._results_stale = False
        self._draw_run_buttons()
        run = self._current()
        v = run["view"] if run else None
        self._set_line(self.summary_label, v["summary"] if v else "")
        self._set_line(self.base_label, v["baselines"] if v else "")
        self._set_line(self.cross_label, v["cross_note"] if v else "")
        self.reference = mj.reference_words(v.get("reference") if v else None)    # D-36 (E-194)
        if self.reference:
            self.ref_label.configure(text=self.reference[0])
            self.ref_btn.configure(text=self.reference[1])
            self.ref_btn.grid()
            self.ref_label.lift(self.cross_label)
        else:
            self.ref_label.configure(text="")
            self.ref_btn.grid_remove()
            self.ref_label.lower(self.cross_label)
        self.notes = self._warn_list(v)
        self._fill_notes()
        self._draw_compare()
        self._show_page()
        # the charts in a slice of their own: lines, compare table and charts in one callback held Tk
        # 66 ms during a run (W3-ui-tabs-e)
        self._quiet_since = None
        self.debounce("draw_page", 1, self._draw_page_when_quiet)

    def _draw_page_when_quiet(self) -> None:
        """During a run the charts wait (at most DRAW_WAIT_S) until no thread job runs: a chart's render
        is Python, and beside the run's pandas it waited for the GIL so long that the parity plot alone
        held Tk 47 ms (17 ms with the threads quiet; W3-ui-tabs-e, R-53)."""
        if not self.visible:
            return
        now = time.perf_counter()
        if self._quiet_since is None:
            self._quiet_since = now
        busy = self.running is not None and any(
            getattr(h, "kind", "") == "thread" for h in self.app.jobs.active_jobs())
        if busy and now - self._quiet_since < DRAW_WAIT_S:
            self.debounce("draw_page", 40, self._draw_page_when_quiet)
            return
        self._quiet_since = None
        self._draw_page()

    # ------------------------------------------------------------------ the run's notes (fold at 1280)

    def _train_columns_shown(self) -> List[str]:
        """The Training dies table's columns shown (all of them always since D-55: "#all" names them)."""
        tv = self.train_tree
        shown = [str(c) for c in self.app.root.tk.splitlist(tv.cget("displaycolumns"))]
        return [str(c) for c in self.app.root.tk.splitlist(tv.cget("columns"))] if shown == ["#all"] else shown

    def _notes_shown(self) -> bool:
        if self.notes_open is not None:
            return self.notes_open
        return self.frame.winfo_height() >= theme.px(NOTES_OPEN_HEIGHT)

    def _fill_notes(self) -> None:
        full = self._notes_shown()
        self._notes_full = full
        notes = self.notes if full else self.notes[:1]
        # D-55 (item 12): the notes' room follows the window, never the run: one line on a short tab, NOTES_TALL_LINES
        # on a tall one (padded while fewer); all of them only when the user opened them
        if self.notes_open:
            self.warn_label.set_lines(999, pad=False)
        elif full:
            self.warn_label.set_lines(NOTES_TALL_LINES)
        else:
            self.warn_label.set_lines(1)
        self._set_line(self.warn_label, "\n".join("- " + w for w in notes))
        if self.page == "combinations":         # the combinations belong to the pool, not to one run
            self.warn_label.grid_remove()
        self._place_notes_btn()

    def _short_tab(self) -> bool:
        # W3-ui-align-large (fault 2): at plot 150 % the parity plot's letters take the room, so the tab
        # is short sooner (1280x775 with plot 150 % left the plot 60 px tall beside three wrapped notes)
        scale = max(1.0, float(self.app.plot_scale()) if hasattr(self.app, "plot_scale") else 1.0)
        return self.frame.winfo_height() < theme.px(NOTES_OPEN_HEIGHT) * scale

    def _body_min(self) -> None:
        """The pages' least height grows with the plot size (the charts' letters grow with it)."""
        scale = max(1.0, float(self.app.plot_scale()) if hasattr(self.app, "plot_scale") else 1.0)
        # walk4 c2p: the full plot factor (300 px at 150 %) pushed the notes line out of the 1280x775 tab
        self.results_frame.rowconfigure(6, minsize=int(theme.px(RESULT_BODY_MIN) * (1.0 + 0.3 * (scale - 1.0))))

    def on_plot_scale(self) -> None:
        """The plot size changed (View > Plot size): the lines above the charts fold or unfold."""
        if self.built:
            self._body_min()
            for lab in (self.base_label, self.cross_label):
                self._fit_line(lab)
            self._fit_notes()

    def _set_line(self, label: Any, text: str) -> None:
        """D-55: a results line keeps its room whether it has words or not; a CutLabel cuts them after whole
        words with "... more" (W3-ui-tabs-f) and shows them all in its tooltip."""
        self._line_full[str(label)] = text
        self._fit_line(label)

    def _fit_line(self, label: Any) -> None:
        full = self._line_full.get(str(label), "")
        if getattr(label, "n_lines", 1) == 1:         # one line: the breaks become spaces, the cut comes after words
            full = full.replace("\n", " ")
        if label.whole_text != full:
            label.configure(text=full)

    def _place_notes_btn(self) -> None:
        if len(self.notes) > 1 and self.page != "combinations":
            self.notes_btn.configure(text="Fewer notes" if self._notes_full else "All %d notes" % len(self.notes))
            self.notes_btn.grid()
        else:
            self.notes_btn.grid_remove()

    def _fit_notes(self) -> None:
        if self._notes_shown() != self._notes_full:     # D-55: the notes' room by the height, before any run too
            self._fill_notes()
        else:
            self._fit_line(self.warn_label)
        self._fit_line(self.base_label)
        self._fit_line(self.cross_label)

    def act_show_notes(self, show: bool) -> None:
        """The run's notes under the summary: all of them, or the first only (a short window)."""
        self.notes_open = bool(show)
        self._fill_notes()

    def _warn_list(self, v: Optional[Dict[str, Any]]) -> List[str]:
        warn = list(v["warnings"]) if v else []
        if v and v.get("cross_warnings"):
            warn += v["cross_warnings"]
        if v and v["dropped"]:
            warn += mj.dropped_words(v["dropped"], getattr(self, "img_set", None))
        # group keys from semlab.ml ("LOT01|W02") as the owner reads them (W3-ui-tabs-f)
        return [mj.readable_keys(w) for w in warn]

    def _page_unsized(self, page: str) -> bool:
        """True while a shown chart of the page has no size yet (the switch's geometry pass has not
        run): drawn now it renders at its requested size and again at its real one on <Configure>
        (W3-ui-tabs-f, probe_lat: 74 ms of a 85 ms stall after a switch to Model)."""
        pg = getattr(self, "pages", {}).get(page)
        if pg is None:
            return False
        top = str(pg)
        try:
            for ch in self.charts.values():
                if str(ch).startswith(top + ".") and ch.winfo_manager() and ch.winfo_width() <= 1:
                    return True
        except Exception:  # noqa: BLE001 - destroyed
            return False
        return False

    def _draw_page(self, force: bool = False, tries: int = 0) -> None:
        """Draw the charts of the page shown, only: a hidden tab draws on show, and a page whose
        content is unchanged (another scheme saved while this one is shown) is not drawn again."""
        if not self.charts:
            return
        if not self.visible:
            return
        if tries < 20 and self._page_unsized(self.page):
            self.debounce("page_sized", 5, lambda: self._draw_page(force, tries + 1))
            return
        run = self._current()
        drawn = self.__dict__.setdefault("_drawn", {})
        page = self.page
        if page == "images":              # the comparison keeps its own state (a job's result, the screen r)
            self.compare_page.on_show()
            return
        what = (id(run), self.cell, self.overlay) if page == "result" else (
            (id(run), self.setup["residuals"]) if page == "residuals" else (
                id(run) if page in ("radius", "folds", "stability", "permutation", "wafers") else id(self.combo)))
        if not force and drawn.get(page, ()) == what and page not in ("permutation", "wafers"):
            return
        drawn[page] = what
        if page == "result":
            self._draw_result(run)
        elif page == "radius":
            self._draw_radius(run)
        elif page == "residuals":
            self._draw_residuals(run)
        elif page == "folds":
            self._draw_folds(run)
        elif page == "stability":
            self._draw_stability(run)
        elif page == "permutation":
            self._draw_perm(run)
        elif page == "wafers":
            self._draw_curve(run)
        else:
            self._draw_combos()

    def on_show(self) -> None:
        """The switch paints first; what changed while hidden is drawn in the next event (ui.md 9:
        first paint of a built tab under 50 ms, no stall over 100 ms)."""
        if not self.built:
            return
        if getattr(self, "_results_stale", False):
            self.debounce("show", 1, lambda: self._show_results() if self.visible else None)
        else:
            self.debounce("show", 1, lambda: self._draw_page() if self.visible else None)

    def _draw_run_buttons(self) -> None:
        opts = [(str(i), "#%d %s" % (p["exp_id"], p["tag"])) for i, p in enumerate(self.runs)]
        if self.runs_seg is not None and opts == getattr(self, "_run_opts", None):
            self.runs_seg.set(str(self.shown or 0))
            return
        self._run_opts = opts
        if self.runs_seg is not None:
            self.runs_seg.destroy()
            self.runs_seg = None
        if not self.runs:
            return
        self.runs_seg = Segmented(self.runs_host, opts, value=str(self.shown or 0),
                                  on_change=lambda v: self._pick_run(int(v)))
        self.runs_seg.pack(side="left")

    def _pick_run(self, i: int) -> None:
        self.shown = i
        self.fscatter = None
        self._show_results()

    def _empty_text(self) -> str:
        if self.message:
            return self.message
        if self.app.state.sem_dataset is None:
            return "Pick a SEM dataset above"
        if self.running is not None:
            return "Running: the results appear here as each scheme finishes"
        if not self._is_ready():
            return "The checklist on the left says what is missing before a run"
        return "Run (Ctrl+R) to fit the model; each ticked scheme is saved as an experiment"

    def _show_page(self) -> None:
        self.page_seg.set(self.page)
        own = self.page not in ("combinations", "images")   # the combinations belong to the pool, not to one run
        # D-55 (item 12): on a run's page the lines keep their rooms, empty or not (a page change is the user's)
        for lab in (self.summary_label, self.base_label, self.warn_label, self.ref_row):
            if own:
                lab.grid()
            else:
                lab.grid_remove()
        self._place_notes_btn()
        # the image comparison has no run's notes: their row (101 px at 1920x1080) goes to the page; and the page has
        # the tab's whole width (the wireframe's page of its own): the training settings column is not shown on it
        if self.page == "images":
            self.notes_row.grid_remove()
            self.setup_outer.grid_remove()
            self.cards["results"].grid(row=0, column=0, columnspan=2, sticky="nsew")
        else:
            self.notes_row.grid()
            self.setup_outer.grid()
            self.cards["results"].grid(row=0, column=1, columnspan=1, sticky="nsew")
        if own:
            self.runs_host.grid()
        else:
            self.runs_host.grid_remove()
        for k, pg in self.pages.items():
            pg.grid_remove()
        has = self._current() is not None
        if self.page in RUN_PAGES and not has:
            self.msg_label.configure(text=self._empty_text())
            self.msg_label.grid(row=0, column=0, sticky="nsew")
            return
        self.msg_label.grid_remove()
        self.pages[self.page].grid(row=0, column=0, sticky="nsew")

    def _draw_result(self, run: Optional[Dict[str, Any]]) -> None:
        c = self.charts
        if run is None:
            for k in ("parity", "bars", "fscatter"):
                c[k].clear()
            self.prune_label.grid_remove()
            return
        v = run["view"]
        self._draw_parity(run)
        b = v["bars"]
        if b["labels"]:
            c["bars"].set_data([short_name(f) for f in b["labels"]], b["values"], secondary=b["secondary"])
            c["bars"].set_title(COEF_BARS_TITLE)
            coef_bars_tip(c["bars"], b.get("coef") or [])
        else:
            c["bars"].show_message("The final model kept no feature")
        note = self.prune_note = str(v.get("prune_note") or "")
        self._fit_prune_note(self.prune_label.winfo_width())
        if note:
            self.prune_label.grid()
        else:
            self.prune_label.grid_remove()
        if self.fscatter is None:
            c["fscatter"].clear()
            c["fscatter"].grid_remove()
            self.result_right.rowconfigure(1, weight=0)      # the bars keep the height the scatter left

    def _draw_radius(self, run: Optional[Dict[str, Any]]) -> None:
        """W7: each die of the run, its held-out prediction against its radius on the wafer, TEM as a diamond."""
        self.radius_drawn = draw_run_radius(self.charts["radius"], run["view"].get("radius") if run else None,
                                            "%s, %s" % (run["level"], run["label"]) if run else "")

    def _draw_folds(self, run: Optional[Dict[str, Any]]) -> None:
        if run is None:
            self.fold_table.set_rows([])
            return
        v = run["view"]
        cols = v["fold_columns"]
        # D-30: the alpha chosen at an end of the grid, and which way the error went there
        # D-34: how many auto ranked in, what pruning dropped, the inner error (MSE) before and after
        # walk5: every header in words (model_jobs.FOLD_TITLES), the D-34 columns in view at 2048
        self.fold_table.set_columns([Column(k, mj.FOLD_TITLES.get(k, k), width=theme.px(70),
                                            anchor="w" if k in mj.FOLD_TEXT else "e",
                                            fmt=_text_cell if k in mj.FOLD_COUNTS or k in mj.FOLD_TEXT else None)
                                     for k in cols])
        self.fold_table.set_rows(v["fold_rows"])
        mj.fit_fold_columns(self.fold_table, theme.px)

    def _draw_parity(self, run: Dict[str, Any]) -> None:
        from semlab.ui.widgets.onerender import OneRender
        ch = OneRender(self.charts["parity"])
        try:
            self._draw_parity_on(ch, run)
        finally:
            ch.done()

    def _draw_parity_on(self, ch: Any, run: Dict[str, Any]) -> None:
        v = run["view"]
        comp = self.compares.get(run["label"])
        p, title = v["parity"], "Predicted against TEM (%s, %s)" % (run["level"], run["label"])
        if comp is not None and self.cell is not None:
            tr, ev = self.cell
            p = comp["parity"].get(self.cell)
            title = "Trained on %s TEM, scored on %s" % (tr, "structures" if ev == "STR" else "die means")
            if self.overlay:
                a = comp["parity"].get(("STR", ev))
                b = comp["parity"].get(("DIE", ev))
                if a and b:
                    import numpy as np
                    y = np.concatenate([a["y"], b["y"]])
                    yp = np.concatenate([a["y_pred"], b["y_pred"]])
                    groups = ["STR-trained"] * a["n"] + ["DIE-trained"] * b["n"]
                    # W7: one fit over both models' points (the brief: one line over all the points shown)
                    self.parity_caption = fit_words(y, yp)
                    ch.set_data(y, yp, groups=groups, labels=a["labels"] + b["labels"], identity=True, fit=True,
                                annotation=self.parity_caption or None, fit_label=FIT_LABEL,
                                identity_label=IDENTITY_LABEL)
                    ch.set_axis_labels("TEM", "Predicted")
                    ch.set_title("Scored on %s: STR-trained and DIE-trained" % (
                        "structures" if ev == "STR" else "die means"))
                    return
        if not p or not p["n"]:
            ch.show_message("Nothing was scored here")
            return
        # E-376: the result line right above the chart says R2, RMSE and n of the run: no caption repeats it
        # under the plot. A compare cell's parity (other rows) says its own n. W7 (owner, 2026-12-16): the
        # fitted line beside y = x, and the caption says which is which with the fit's slope and intercept
        ann = join_words(fit_words(p["y"], p["y_pred"]), "n = %d" % p["n"] if p is not v["parity"] else "")
        self.parity_caption = ann
        ann = ann or None
        groups = p["groups"]
        n_groups = len(set(groups)) if groups is not None else 0
        folded = self._parity_legend_folds(n_groups)
        self._parity_folded = folded
        if folded:
            # walk5: a legend of 21 dies left the plot 100 px wide at 1280: the legend folds to one
            # line, the plot takes the width, and the hover still names the point's group
            from semlab.plot.palette import categorical
            from semlab.plot.scatter import group_codes
            names, code = group_codes(groups)
            cols = categorical(len(names))
            noun = {"LODO": "die", "LOWO": "wafer", "LOFO": "site"}.get(str(run.get("label")), "group")
            # the fold line goes with the title: the annotation box is cut to the plot's width (walk 1280).
            # No count in it: a title cut at a word end read "...; 2..." (W3-ui-tabs-g captures), a number
            # that looks cut; the words cut anywhere still read whole
            title += "; one colour each %s" % noun
            ch.set_data(p["y"], p["y_pred"], color=[cols[int(c)] for c in code], labels=p["labels"],
                        identity=True, fit=True, annotation=ann, fit_label=FIT_LABEL, identity_label=IDENTITY_LABEL)
        else:
            ch.set_data(p["y"], p["y_pred"], groups=groups, labels=p["labels"], identity=True, fit=True,
                        annotation=ann, fit_label=FIT_LABEL, identity_label=IDENTITY_LABEL)
        ch.set_axis_labels("TEM", "Predicted")
        ch.set_title(title)

    def _parity_legend_folds(self, n_groups: int) -> bool:
        """Whether the parity plot's legend would leave the plot under 200 px (at 100 %): the legend
        takes up to 212 px beside it and the axes about 60."""
        if n_groups < 2:
            return False
        w = self.charts["parity"].winfo_width()
        if w <= 1:
            return False
        return w - theme.px(PARITY_LEGEND_PX) - theme.px(60) < theme.px(PARITY_PLOT_MIN)

    def _parity_resized(self, event: Any) -> None:
        run = self._current()
        if run is None or self.page != "result":
            return
        n = len(set(run["view"]["parity"]["groups"] or []))
        if self._parity_legend_folds(n) != getattr(self, "_parity_folded", None):
            self.debounce("parity_fold", 80, lambda: self._parity_refold(run))

    def _parity_refold(self, run: Dict[str, Any]) -> None:
        if self._current() is not run:
            return
        if not self.visible:
            # hidden by a switch inside the 80 ms: not drawn beside the next tab's paint (probe_lat,
            # 40-50 ms); the result page is drawn again on show
            self.__dict__.setdefault("_drawn", {}).pop("result", None)
            return
        self._draw_parity(run)

    def _draw_residuals(self, run: Optional[Dict[str, Any]]) -> None:
        if run is None:
            self.charts["box"].clear()
            self.charts["resmap"].clear()
            return
        res = run["view"]["residuals"]
        maps = sorted(res["maps"])
        self.res_cb.configure(values=["By wafer", "By die"] + ["Wafer map: %s" % w for w in maps])
        if self.setup["residuals"] not in self.res_cb.cget("values"):
            self.setup["residuals"] = "By wafer"
        self.res_var.set(self.setup["residuals"])
        view = self.setup["residuals"]
        box, wm = self.charts["box"], self.charts["resmap"]
        if view.startswith("Wafer map: "):
            m = res["maps"].get(view[len("Wafer map: "):])
            box.grid_remove()
            wm.grid()
            if m:
                wm.set_dies(m["x"], m["y"], m["values"], labels=m["labels"], diverging_scale=True)
                wm.set_title("Mean residual per die, %s" % view[len("Wafer map: "):])
            return
        wm.grid_remove()
        box.grid()
        cats, samples = res["by_wafer"] if view == "By wafer" else res["by_die"]
        if cats:
            box.set_data(cats, samples)
            box.set_title("Residuals (TEM - predicted) %s" % view.lower())
        else:
            box.show_message("No residuals")

    def _draw_stability(self, run: Optional[Dict[str, Any]]) -> None:
        h = self.charts["heat"]
        if run is None:
            h.clear()
            self.stab_table.set_rows([])
            return
        s = run["view"]["stability"]
        if s["features"] and s["folds"]:
            h.set_data(s["matrix"], s["folds"], [short_name(f) for f in s["features"]], diverging_scale=True)
            # short enough to stand whole at 528 px (1280x775 at 125 %): the longer one was cut
            h.set_title("Coefficient per feature and fold (white: not selected)")
        else:
            h.show_message("No fold selected any feature")
        self.stab_table.set_rows(s["rows"])

    def _draw_compare(self) -> None:
        run = self._current()
        comp = self.compares.get(run["label"]) if run else None
        if comp is None:
            self.compare_frame.grid_remove()
            return
        f = self.compare_frame
        if not hasattr(self, "cmp_cells"):           # built once, configured after
            P = theme.px
            heads = ["Trained with", "scored on structures", "scored on die means"]
            for j, t in enumerate(heads):
                ttk.Label(f, text=t, style="Muted.TLabel").grid(row=0, column=j, sticky="w", padx=(0, P(14)))
            self.cmp_cells = {}
            for i, tr in enumerate(("STR", "DIE")):
                ttk.Label(f, text="%s-level TEM" % tr).grid(row=i + 1, column=0, sticky="w", padx=(0, P(14)))
                for j, ev in enumerate(("STR", "DIE")):
                    b = ttk.Button(f, text="", style="Seg.TButton", takefocus=0,
                                   command=lambda a=tr, e=ev: self.act_pick_cell(a, e))
                    b.grid(row=i + 1, column=j + 1, sticky="w", padx=(0, P(6)), pady=1)
                    self.cmp_cells[(tr, ev)] = b
            self.overlay_var = tk.BooleanVar(value=self.overlay)
            ttk.Checkbutton(f, text="Overlay STR-trained and DIE-trained in the column", variable=self.overlay_var,
                            command=lambda: self.act_set_overlay(self.overlay_var.get())).grid(
                row=3, column=0, columnspan=3, sticky="w")
            self.cmp_words = ttk.Label(f, text="", justify="left")
            self.cmp_words.grid(row=4, column=0, columnspan=3, sticky="w")
            self.cards["results"].paint(f)
        for key, b in self.cmp_cells.items():
            c = comp["cells"].get(key)
            b.configure(text="R2 %s  RMSE %s  n %d" % (mj._f2(c["r2"]), mj._fmt(c["rmse"]), c["n"]) if c else "-",
                        style="SegOn.TButton" if self.cell == key else "Seg.TButton")
        self.overlay_var.set(self.overlay)
        self.cmp_words.configure(text=comp["words"])
        self.compare_frame.grid()

    # ------------------------------------------------------------------ combinations
    def _combo_sizes(self) -> Tuple[int, int]:
        try:
            lo, hi = int(self.size_lo.get()), int(self.size_hi.get())
        except ValueError:
            lo, hi = self.setup["combo_sizes"]
        lo, hi = max(1, min(lo, hi)), max(1, max(lo, hi))
        return lo, hi

    def _combo_must(self) -> List[str]:
        return [s.strip() for s in self.must_var.get().replace(";", ",").split(",") if s.strip()]

    def _combo_count(self) -> None:
        if not self.built or not hasattr(self, "combo_count_label"):
            return
        lo, hi = self._combo_sizes()
        must = self._combo_must()
        pool = self._pool()
        bad = [m for m in must if m not in pool]
        if bad:
            text = "Always include: %s is not in the pool" % ", ".join(bad)
        else:
            n = mj.count_subsets(len(pool), range(lo, hi + 1), len(must))
            text = "%d combinations of %d features" % (n, len(pool))
            if n > mj.COMBO_CAP:
                text += ": more than %d, refused" % mj.COMBO_CAP
            rows = self._rows_estimate()
            if rows > mj.LONG_ROWS:
                text += "; on %s rows this takes minutes" % format(rows, ",")
        if self.combo_running is not None:
            text = self.combo_running.get("text", text)
        self.combo_count_text = text
        self.combo_count_label.configure(text=text)

    def _rows_estimate(self) -> int:
        if self.tables is not None:
            return self.tables["n_rows_die"] if self.setup["level"] == "DIE" else self.tables["n_rows_str"]
        f = self.facts or {}
        return int(f.get("dies_with_tem", 0)) if self.setup["level"] == "DIE" else int(f.get("n_tem_values", 0))

    def act_set_combinations(self, sizes: Optional[Sequence[int]] = None, must: Optional[Sequence[str]] = None,
                             scheme: Optional[str] = None) -> None:
        if sizes is not None:
            self.size_lo.set(str(int(sizes[0])))
            self.size_hi.set(str(int(sizes[-1])))
        if must is not None:
            self.must_var.set(", ".join(must))
        if scheme is not None:
            self.combo_scheme_var.set(scheme)
        self.setup["combo_sizes"] = self._combo_sizes()
        self.setup["combo_must"] = self._combo_must()
        self.setup["combo_scheme"] = self.combo_scheme_var.get()
        self._save_setup()
        self._combo_count()

    def act_run_combinations(self) -> bool:
        if self.combo_running is not None or not self._is_ready():
            return False
        self.act_set_combinations()
        st = self.app.state
        level = "DIE" if self.setup["level"] == "DIE" else "STR"
        lo, hi = self._combo_sizes()
        scheme = self.combo_scheme_var.get()
        cfg = self._setup_dict(scheme, level)
        cfg["selection"] = {"method": "none", "n_features": None}
        cfg["main_feature"] = None          # each combination is its own feature set
        self.combo = None
        self.combo_error = ""
        self.combo_running = {"ctx": self._ctx, "t0": time.perf_counter(), "done": 0, "n": 0, "text": "Preparing...",
                              "time_left": ""}
        self.combo_bar.configure(value=0.0)
        self._combo_count()
        self._draw_combos()
        pool = self._pool()
        must = self._combo_must()

        def tables_in(t: Dict[str, Any]) -> None:
            self.tables = t
            table = t["die"] if level == "DIE" else t["str"]
            self.submit(_prepare_combos_step, table, pool, cfg, list(range(lo, hi + 1)), must,
                        max(4, self.app.jobs.cpu_processes * 4), name="Preparing the combinations", view="combos",
                        on_done=lambda pk: self._combos_prepared(pk, t), on_error=self._combos_failed)
        if self.tables is not None and self.tables.get("level_key") == (level, self.setup["die_features"]):
            tables_in(self.tables)
        else:
            self.submit(mj.build_tables, self.app.ws, self.app.tem_cache, self.prep, st.sem_dataset, st.tem_dataset,
                        level, self.setup["die_features"], [scheme], self.setup["site_scope"], self._excluded(),
                        name="Building the modelling table", view="combos",
                        on_done=lambda t: (t.__setitem__("level_key", (level, self.setup["die_features"])), tables_in(t)),
                        on_error=self._combos_failed)
        return True

    def _combos_prepared(self, pk: Dict[str, Any], tables: Dict[str, Any]) -> None:
        cr = self.combo_running
        if cr is None:
            return
        from semlab.ml import run_combination_batch
        cr["n"] = len(pk["batches"])
        cr["count"] = pk["count"]
        sizes = [int(getattr(b, "n_subsets", 0) or 0) for b in pk["batches"]]
        what = "%d combinations on %s rows" % (pk["count"], format(pk["n_rows"], ","))
        cr["text"] = what + ": started"
        self._combo_count()

        def item(i: int, res: Any) -> None:
            cr["done"] += 1
            el = time.perf_counter() - cr["t0"]
            left = el / cr["done"] * (cr["n"] - cr["done"])
            cr["time_left"] = "about %s left" % _duration(left)
            cr["text"] = "%s: batch %d of %d, %s" % (what, cr["done"], cr["n"], cr["time_left"])
            self.combo_bar.configure(value=cr["done"] / float(max(1, cr["n"])))
            self._combo_count()

        def done(parts: List[Any]) -> None:
            st = self.app.state
            d = mj.data_dict(None, self.prep, st.sem_dataset, st.tem_dataset, st.carearea, tables,
                             self.setup["die_features"], self._pool())
            name = "%s combinations" % (self.name_var.get().strip() or (self.facts or {}).get("next_name", "model"))
            self.submit(mj.finish_combinations, self.app.store, parts, name, d, pk["config"], pk["combos"],
                        name="Ranking the combinations", view="combos", on_done=self._combos_done,
                        on_error=self._combos_failed)
        del sizes
        self.submit_map(run_combination_batch, pk["batches"], name="Combinations (%d)" % pk["count"],
                        view="combo_map", on_item=item, on_done=done, on_error=self._combos_failed)

    def _combos_done(self, c: Dict[str, Any]) -> None:
        cr = self.combo_running
        self.combo_running = None
        if cr is None or cr["ctx"] != self._ctx:
            return
        self.combo = c
        self.combo_bar.configure(value=1.0)
        self.combo_count_label.configure(text="%d combinations scored in %s; saved as combination run #%d" % (
            c["n"], _duration(time.perf_counter() - cr["t0"]), c["run_id"]))
        self.combo_count_text = self.combo_count_label.cget("text")
        self.app.toast("Combination run #%d saved" % c["run_id"], kind="ok")
        self._draw_combos()

    def _combos_failed(self, exc: BaseException, text: str) -> None:
        self._cancel_combo_jobs()
        self.combo_running = None
        self.combo_error = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
        self.combo_count_label.configure(text=self.combo_error)
        self.combo_count_text = self.combo_error
        self._draw_combos()

    def _cancel_combo_jobs(self) -> None:
        for v in ("combos", "combo_map"):
            self.app.jobs.cancel_key(self.key(v))

    def act_cancel_combinations(self) -> None:
        if self.combo_running is None:
            return
        self._cancel_combo_jobs()
        self.combo_running = None
        self.combo_bar.configure(value=0.0)
        self._combo_count()
        self.combo_count_label.configure(text="Cancelled: nothing kept. " + self.combo_count_text)
        self.combo_count_text = self.combo_count_label.cget("text")

    def _draw_combos(self) -> None:
        if not self.charts:
            return
        c = self.combo
        self.combo_run_btn.state(["disabled"] if self.combo_running is not None or not self._is_ready()
                                 else ["!disabled"])
        if c is None:
            self.combo_table.set_rows([])
            if self.combo_error:
                self.charts["combos"].show_message(self.combo_error, "error")
            else:
                self.charts["combos"].clear()
            self.combo_note.configure(text=COMBO_NOTE % "N")
            return
        self.combo_note.configure(text=COMBO_NOTE % c["n"])
        self.combo_table.set_rows(c["rows"])
        self.combo_table.sort_by("rank", True)
        sc = c["scatter"]
        colors = [DIE_COLOR if b else "#9aa3ae" for b in sc["best"]]
        self.charts["combos"].set_data(sc["k"], sc["rmse"], color=colors, labels=sc["labels"])
        self.charts["combos"].set_axis_labels("k (features)", "RMSE")
        self.charts["combos"].set_title("RMSE against k (orange: best of each k)")

    def act_save_combinations(self, path: Optional[str] = None) -> Optional[str]:
        if self.combo is None:
            return None
        if path is None and not (self.app.test_mode or self.app.offscreen):
            path = filedialog.asksaveasfilename(parent=self.frame, defaultextension=".csv",
                                                filetypes=[("csv", "*.csv")], title="Save the combinations")
        if not path:
            return None
        self.submit(mj.save_csv, self.combo["table"], path, name="Saving the combinations", view="save",
                    on_done=lambda p: self.status("Saved %s" % p, "ok"))
        return path

    def act_use_combination(self, index: Optional[int] = None) -> bool:
        if self.combo is None:
            return False
        if index is None:
            cur = self.combo_table.current()
            index = cur if cur is not None else 0
        row = self.combo["rows"][int(index)]
        feats = row[0].split(";")
        self.act_set_pool(feats)
        self.act_set_selection("none", None)
        self.act_set_page("result")
        self.status("The pool is the %d features of that combination, selection None: Run when ready" % len(feats))
        return True

    def act_use_reference(self) -> bool:
        """D-36 (E-194), "Use the main feature alone": the pool becomes the one feature the selected model
        did not beat, selection None, and the run starts again with the same schemes; the status says so."""
        run = self._current()
        rc = (run["view"].get("reference") if run and run.get("view") else None) or {}
        if not mj.reference_words(rc) or self.running is not None:
            return False
        f = str(rc["feature"])
        before = len(self._pool())
        self.act_set_pool([f])
        self.act_set_selection("none", None)
        if f not in self._pool():
            self.status("%s is not among the features of this data; nothing was run" % f, "error")
            return False
        self.act_set_name("")
        ok = self.act_run()
        self.status(("Running again with %s alone (selection None; the pool had %d features)" % (f, before))
                    if ok else ("The pool is %s alone, selection None: Run when ready" % f))
        return ok

    # ------------------------------------------------------------------ permutation
    def act_run_permutation(self) -> bool:
        run = self._current()
        if run is None or self.perm_running is not None:
            return False
        self.perm_running = {"exp_id": run["exp_id"], "t0": time.perf_counter(), "ctx": self._ctx}
        self.perm_bar.configure(value=0.0)
        self._draw_perm(run)
        cfg = run["config"]
        self.submit(mj.prepare_permutation, run["table"], run["pool"], cfg, N_PERMUTATIONS,
                    max(4, self.app.jobs.cpu_processes * 2), name="Preparing the permutation test", view="perm",
                    on_done=lambda pk: self._perm_prepared(pk, run), on_error=self._perm_failed)
        return True

    def _perm_prepared(self, pk: Dict[str, Any], run: Dict[str, Any]) -> None:
        pr = self.perm_running
        if pr is None:
            return
        from semlab.ml import observed_r2, run_permutation_batch
        pr["obs"] = None
        pr["parts"] = None
        n = len(pk["batches"])
        done = [0]

        def item(i: int, res: Any) -> None:
            done[0] += 1
            self.perm_bar.configure(value=done[0] / float(max(1, n)))
            el = time.perf_counter() - pr["t0"]
            self.perm_label.configure(text="Shuffling: batch %d of %d, about %s left" % (
                done[0], n, _duration(el / done[0] * (n - done[0]))))

        def maybe() -> None:
            if pr["obs"] is None or pr["parts"] is None or self.perm_running is not pr:
                return
            self.submit(mj.finish_permutation, self.app.store, run["exp_id"], pr["obs"], pr["parts"],
                        name="Saving the permutation test", view="perm", on_done=self._perm_done,
                        on_error=self._perm_failed)
        self.submit_map(run_permutation_batch, pk["batches"], name="Permutation test (%d)" % pk["n"],
                        view="perm_map", on_item=item,
                        on_done=lambda parts: (pr.__setitem__("parts", parts), maybe()), on_error=self._perm_failed)
        self.submit_process(observed_r2, pk["data"], run["config"], name="Observed R2", view="perm_obs",
                            on_done=lambda v: (pr.__setitem__("obs", float(v)), maybe()), on_error=self._perm_failed)

    def _perm_done(self, p: Dict[str, Any]) -> None:
        pr = self.perm_running
        self.perm_running = None
        self.perm[p["exp_id"]] = p
        if pr is not None and pr["ctx"] == self._ctx:
            self._draw_perm(self._current())

    def _perm_failed(self, exc: BaseException, text: str) -> None:
        for v in ("perm", "perm_map", "perm_obs"):
            self.app.jobs.cancel_key(self.key(v))
        self.perm_running = None
        self.perm_label.configure(text="Permutation test failed: %s" % (str(exc).strip().splitlines() or ["?"])[0])

    def act_cancel_permutation(self) -> None:
        if self.perm_running is None:
            return
        for v in ("perm", "perm_map", "perm_obs"):
            self.app.jobs.cancel_key(self.key(v))
        self.perm_running = None
        self.perm_bar.configure(value=0.0)
        self.perm_label.configure(text="Cancelled: nothing stored")

    def _draw_perm(self, run: Optional[Dict[str, Any]]) -> None:
        h = self.charts.get("hist")
        if h is None:
            return
        busy = self.perm_running is not None
        self.perm_run_btn.state(["disabled"] if busy or run is None else ["!disabled"])
        if busy:
            return
        p = self.perm.get(run["exp_id"]) if run else None
        if p is None:
            h.clear()
            self.perm_label.configure(text="Could this score be chance? %d shuffles of TEM over the rows, each "
                                      "validated like the run #%d." % (N_PERMUTATIONS, run["exp_id"])
                                      if run else "Run a model first.")
            if run is not None and run["exp_id"] not in self.perm:
                self.submit(mj.stored_permutation, self.app.store, run["exp_id"], name="Reading the permutation test",
                            view="perm_read", on_done=lambda q: self._perm_read(q))
            return
        h.set_data(p["null"], bins=30, marker=p["observed"], marker_label="observed R2 %.3f" % p["observed"])
        h.set_title("Out-of-fold R2 of %d shuffled targets" % p["n"])
        self.perm_label.configure(text="Observed R2 %.3f against %d shuffles: p = %.3g" % (p["observed"], p["n"],
                                                                                           p["p"]))

    # ================================================================== Wafers needed (D-25)
    def _build_curve_controls(self, pg: Any) -> None:
        P = theme.px
        pg.columnconfigure(0, weight=1)
        pg.rowconfigure(2, weight=1)
        c = ttk.Frame(pg)
        c.grid(row=0, column=0, sticky="ew")
        self.curve_run_btn = ttk.Button(c, text="Run the wafer curve", style="Accent.TButton",
                                        command=self.act_run_wafer_curve)
        self.curve_run_btn.pack(side="left")
        ttk.Button(c, text="Cancel", width=-4, command=self.act_cancel_wafer_curve).pack(side="left", padx=(P(4), 0))
        self.curve_bar = ttk.Progressbar(c, mode="determinate", maximum=1.0, length=P(120))
        self.curve_bar.pack(side="left", padx=(P(8), 0))
        self.curve_label = ttk.Label(pg, text="", justify="left")
        self.curve_label.grid(row=1, column=0, sticky="ew", pady=(P(4), P(4)))
        _wrap(self.curve_label)
        self.curve_host = ttk.Frame(pg)
        self.curve_host.grid(row=2, column=0, sticky="nsew")
        self.curve_host.columnconfigure(0, weight=1)
        self.curve_host.rowconfigure(0, weight=1)
        self.curves = {}            # type: Dict[int, Dict[str, Any]]
        self.curve_running = None   # type: Optional[Dict[str, Any]]

    def act_run_wafer_curve(self) -> bool:
        """RMSE on a held-out wafer against the number of training wafers, in the pool, on demand."""
        run = self._current()
        if run is None or self.curve_running is not None:
            return False
        self.curve_running = {"exp_id": run["exp_id"], "t0": time.perf_counter(), "ctx": self._ctx}
        self.curve_bar.configure(value=0.0)
        self._draw_curve(run)
        self.submit(mj.prepare_wafer_curve, run["table"], run["pool"], run["config"], N_CURVE_DRAWS,
                    max(4, self.app.jobs.cpu_processes * 2), name="Preparing the wafer curve", view="curve",
                    on_done=lambda pk: self._curve_prepared(pk, run), on_error=self._curve_failed)
        return True

    def _curve_prepared(self, pk: Dict[str, Any], run: Dict[str, Any]) -> None:
        cr = self.curve_running
        if cr is None:
            return
        from semlab.ml import run_wafer_curve_batch
        n = len(pk["batches"])
        done = [0]

        def item(i: int, res: Any) -> None:
            done[0] += 1
            self.curve_bar.configure(value=done[0] / float(max(1, n)))
            el = time.perf_counter() - cr["t0"]
            self.curve_label.configure(text="Drawing training wafers: batch %d of %d, about %s left" % (
                done[0], n, _duration(el / done[0] * (n - done[0]))))
        self.submit_map(run_wafer_curve_batch, pk["batches"], name="Wafer curve (%d draws)" % pk["n"],
                        view="curve_map", on_item=item, on_error=self._curve_failed,
                        on_done=lambda parts: self.submit(mj.finish_wafer_curve, parts, name="Joining the wafer curve",
                                                          view="curve", on_done=lambda c: self._curve_done(c, run, pk),
                                                          on_error=self._curve_failed))

    def _curve_done(self, c: Dict[str, Any], run: Dict[str, Any], pk: Dict[str, Any]) -> None:
        cr = self.curve_running
        self.curve_running = None
        c["n_wafers"] = pk["n_wafers"]
        self.curves[run["exp_id"]] = c
        if cr is not None and cr["ctx"] == self._ctx:
            self._draw_curve(self._current())

    def _curve_failed(self, exc: BaseException, text: str) -> None:
        for v in ("curve", "curve_map"):
            self.app.jobs.cancel_key(self.key(v))
        self.curve_running = None
        self.curve_label.configure(text="The wafer curve failed: %s" % (str(exc).strip().splitlines() or ["?"])[0])
        self.curve_run_btn.state(["!disabled"])

    def act_cancel_wafer_curve(self) -> None:
        if self.curve_running is None:
            return
        for v in ("curve", "curve_map"):
            self.app.jobs.cancel_key(self.key(v))
        self.curve_running = None
        self.curve_bar.configure(value=0.0)
        self.curve_label.configure(text="Cancelled")
        self.curve_run_btn.state(["!disabled"])

    def _draw_curve(self, run: Optional[Dict[str, Any]]) -> None:
        ch = self.charts.get("curve")
        if ch is None:
            from semlab.plot import LineChart
            ch = self.charts["curve"] = LineChart(self.curve_host, width=theme.px(480), height=theme.px(260))
            ch.grid(row=0, column=0, sticky="nsew")
            ch.set_empty_message("Run the wafer curve to see whether one more wafer of TEM would help")
        busy = self.curve_running is not None
        self.curve_run_btn.state(["disabled"] if busy or run is None else ["!disabled"])
        if busy:
            return
        c = self.curves.get(run["exp_id"]) if run else None
        if c is None:
            ch.clear()
            self.curve_label.configure(
                text="Would one more wafer of TEM still help? RMSE on a held-out wafer against the number of training "
                     "wafers, up to %d draws of them per number, validated like run #%d." % (N_CURVE_DRAWS, run["exp_id"])
                if run else "Run a model first.")
            return
        from semlab.plot import LineSeries
        # k is the x of the line and of its band (semlab.plot draws the band at the x it is given, E-122;
        # no shift of our own)
        k = [float(v) for v in c["k"]]
        ch.set_series([LineSeries("RMSE on a held-out wafer (mean)", c["mean"], x=k, emphasis=True)],
                      band=(k, c["lo"], c["hi"]))
        ch.set_axis_labels("training wafers", "RMSE on the held-out wafer")
        ch.set_title("Wafers needed: 10th to 90th percentile band over the draws")
        last = c["mean"][-1] if c["mean"] else float("nan")
        prev = c["mean"][-2] if len(c["mean"]) > 1 else float("nan")
        gain = ""
        if prev == prev and last == last:
            gain = "; the last wafer added changed the RMSE from %s to %s" % (mj._fmt(prev), mj._fmt(last))
        self.curve_label.configure(text="%d wafers with TEM: k = %s%s." % (
            c.get("n_wafers", 0), ", ".join("%d" % k for k in c["k"]), gain))

    def _perm_read(self, q: Optional[Dict[str, Any]]) -> None:
        if q is None:
            return
        self.perm[q["exp_id"]] = q
        run = self._current()
        if run is not None and run["exp_id"] == q["exp_id"]:
            self._draw_perm(run)

    # ================================================================== user actions
    def act_set_level(self, level: str) -> None:
        if level not in mj.LEVELS:
            raise KeyError(level)
        if level != self.setup["level"]:
            self._clear_results("")
            self.tables = None
            self.combo = None
        self.setup["level"] = level
        self._save_setup()
        self._update_level_widgets()
        self._fill_pool()
        self._update_ready()
        self._combo_count()

    def act_set_die_features(self, value: str) -> None:
        if value not in ("all", "aligned"):
            raise KeyError(value)
        self.setup["die_features"] = value
        self.die_var.set(value)
        self.tables = None
        self._save_setup()
        self._fill_pool()
        self._update_ready()

    def act_set_pool(self, names: Sequence[str]) -> None:
        self.pool_list.set_checked([n for n in names])
        self._pool_changed()

    def act_check_pool(self, names: Sequence[str], on: bool = True) -> None:
        cur = set(self.pool_list.checked())
        cur = (cur | set(names)) if on else (cur - set(names))
        self.act_set_pool(sorted(cur))

    def act_pool_all(self) -> None:
        self.act_set_pool([f for f, _ in self._candidates()])

    def act_pool_none(self) -> None:
        self.act_set_pool([])

    def act_pool_invert(self) -> None:
        on = set(self.pool_list.checked())
        self.act_set_pool([f for f, _ in self._candidates() if f not in on])

    def act_take_features_checked(self) -> None:
        from semlab.ui.tabs import TAB_SPECS
        ft = self.app.tabs[[s.name for s in TAB_SPECS].index("features")]
        checked = list(ft.flist.checked()) if ft is not None and getattr(ft, "flist", None) is not None else []
        if not checked and self.prep is not None:
            checked = list(self.app.settings.get("features.%s.checked" % self.prep.dataset_id) or [])
        if checked:
            self.act_set_pool(checked)
        else:
            self.status("No feature is checked in the Features tab", "warn")

    def act_set_schemes(self, names: Sequence[str]) -> None:
        for s in mj.SCHEMES:
            self.scheme_vars[s].set(s in names)
        self._schemes_changed()

    def _scope_labels(self) -> List[Tuple[str, str]]:
        """LOFO's "a site is unique" words: under Each csv (D-45) a wafer is a csv, so "per csv"."""
        by_csv = str((self.facts or {}).get("wafer_by", "")) == "dataset"
        return [("wafer", "per csv" if by_csv else "per wafer"), ("number", "by number")]

    def _scope_words(self) -> None:
        labels = self._scope_labels()
        self.scope_combo.configure(values=[t for _, t in labels])
        self.scope_var.set(dict(labels)[self.setup["site_scope"]])

    def act_set_site_scope(self, scope: str) -> None:
        if scope not in dict(SCOPE_LABELS):
            raise KeyError(scope)
        self.setup["site_scope"] = scope
        self.scope_var.set(dict(self._scope_labels())[scope])
        self._save_setup()

    def act_set_selection(self, method: str, n_features: Optional[int] = None) -> None:
        self.method_var.set(dict(mj.METHODS)[method])
        self.k_var.set("auto" if not n_features else str(int(n_features)))
        self._selection_changed()

    def act_set_alphas(self, kind: str, text: str = "") -> None:
        if kind not in mj.ALPHA_SETS:
            raise KeyError(kind)
        self.alpha_var.set(kind)
        self.alpha_text_var.set(text)
        self._alphas_changed()

    def act_set_alpha_by(self, by: str) -> None:
        """Alpha chosen by: the validation's groups ("scheme") or single rows (RidgeCV, "rows"); D-30."""
        if by not in dict(mj.ALPHA_BY):
            raise KeyError(by)
        self.setup["alpha_by"] = by
        self.alpha_by_var.set(dict(mj.ALPHA_BY)[by])
        self._save_setup()

    def act_set_keep_main(self, on: bool) -> None:
        """"always keep the main feature" (SelectionConfig.keep; D-32, ticked by default)."""
        self.setup["keep_main"] = bool(on)
        self.keep_var.set(bool(on))
        self._save_setup()

    def act_set_prune(self, on: bool) -> None:
        """"drop features that do not lower the error" (SelectionConfig.prune; D-34, ticked by default)."""
        self.setup["prune"] = bool(on)
        self.prune_var.set(bool(on))
        self._save_setup()

    def _fit_prune_note(self, width: int) -> None:
        """The prune note on one line: whole when it fits, else cut in its middle (the tooltip has it)."""
        text = self.prune_note
        tall = self.frame.winfo_height() >= theme.px(NOTES_OPEN_HEIGHT)
        wrap = max(1, int(width) - theme.px(4)) if tall and width > 1 else 0
        if width > 1 and not tall:
            text = ellipsize_words(text, width - theme.px(4))
        if str(self.prune_label.cget("text")) != text or str(self.prune_label.cget("wraplength")) != str(wrap):
            # on a tall tab (2048) the whole sentence wraps; on a short one it is one line
            self.prune_label.configure(text=text, wraplength=wrap)

    def _place_prune(self, width: int) -> None:
        """The prune tick sits beside the keep tick when both fit, under it otherwise."""
        P = theme.px
        need = self.keep_check.winfo_reqwidth() + self.prune_check.winfo_reqwidth() + P(10)
        beside = width >= need
        if beside == self._prune_beside:
            return
        self._prune_beside = beside
        if beside:
            self.prune_check.grid_configure(row=0, column=1, padx=(P(10), 0))
        else:
            self.prune_check.grid_configure(row=1, column=0, padx=(0, 0))

    def act_set_name(self, text: str) -> None:
        self.name_var.set(text)

    def act_set_notes(self, text: str) -> None:
        self.notes_var.set(text)

    def act_show_run(self, label: Any) -> None:
        for i, p in enumerate(self.runs):
            if label in (i, p["tag"], p["label"], p["exp_id"]):
                self._pick_run(i)
                return
        raise KeyError(label)

    def act_set_page(self, page: str) -> None:
        if page not in dict(PAGES):
            raise KeyError(page)
        self.page = page
        self._show_page()
        if page == "combinations":
            self._combo_count()
        self._draw_page()

    def act_set_result_chart(self, which: str) -> None:
        """Parity or Features on a Result page too narrow for both side by side."""
        if which not in ("parity", "features"):
            raise KeyError(which)
        self.result_chart = which
        if self.charts:
            self.result_switch.set(which)
            self._fit_result(None)

    def _fit_result(self, width: Any) -> None:
        """Both charts side by side from RESULT_TWO_MIN, else the one the switch names over the whole
        width (rule R-49: a value label that loses its sign is worse than no label)."""
        pg = self.pages["result"]
        if width is None:
            width = pg.winfo_width()
        if width <= 1:
            return
        narrow = width < theme.px(RESULT_TWO_MIN)
        parity, right = self.charts["parity"], self.result_right
        if narrow == self.result_narrow and width is not None and getattr(self, "_result_laid", None) == (
                narrow, self.result_chart):
            return
        self._result_laid = (narrow, self.result_chart)
        self.result_narrow = narrow
        if not narrow:
            self.result_switch.grid_remove()
            parity.grid(row=1, column=0, columnspan=1, sticky="nsew", padx=(0, theme.px(4)))
            right.grid(row=1, column=1, columnspan=1, sticky="nsew")
            return
        self.result_switch.grid()
        if self.result_chart == "parity":
            right.grid_remove()
            parity.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=0)
        else:
            parity.grid_remove()
            right.grid(row=1, column=0, columnspan=2, sticky="nsew")

    def act_set_residuals(self, view: str) -> None:
        self.setup["residuals"] = view
        if self.charts:
            self.res_var.set(view)
            self._draw_page()

    def act_pick_bar(self, index: Any) -> None:
        run = self._current()
        if run is None or index is None:
            return
        labels = run["view"]["bars"]["labels"]
        if not (0 <= int(index) < len(labels)):
            return
        feat = labels[int(index)]
        self.fscatter = feat
        rows = run["result"].predictions["row"].to_numpy()

        def drawn(d: Dict[str, Any]) -> None:
            if self.fscatter != d["feature"]:
                return
            ch = self.charts["fscatter"]
            ch.grid()
            self.result_right.rowconfigure(1, weight=2)
            ch.set_data(d["x"], d["y"], fit=True)
            ch.set_axis_labels(d["feature"], "TEM")
            ch.set_title("%s against TEM" % d["feature"])
        self.submit(mj.feature_scatter, run["table"], rows, feat, name="Feature against TEM", view="fscatter",
                    on_done=drawn)

    def act_pick_cell(self, trained: str, evaluated: str) -> None:
        self.cell = (trained, evaluated)
        run = self._current()
        if run is not None:
            want = trained
            if run["level"] != want:
                for i, p in enumerate(self.runs):
                    if p["label"] == run["label"] and p["level"] == want:
                        self.shown = i
                        break
        self._show_results()

    def act_set_overlay(self, on: bool) -> None:
        self.overlay = bool(on)
        run = self._current()
        if run is not None and self.charts and self.visible and self.page == "result":
            self._draw_parity(run)
            self.__dict__.setdefault("_drawn", {})["result"] = (id(run), self.cell, self.overlay)

    def act_export_fold_csv(self, folder: Optional[str] = None) -> bool:
        run = self._current()
        if run is None:
            return False
        folder = self.app.ask_directory("Export fold csv into", folder) if folder is None or not (
            self.app.test_mode or self.app.offscreen) else folder
        if not folder:
            return False
        self.submit(mj.export_fold_csv, self.app.store, run["exp_id"], folder, name="Exporting the fold csv",
                    view="export", on_done=lambda paths: self.status("Wrote %s" % ", ".join(paths), "ok"))
        return True

    def act_fix(self, index: int) -> Optional[str]:
        line = self._readiness()[int(index)]
        if line["fix"] == "rows":
            self.act_open_rows(True)
        elif line["fix"]:
            self.app.select_tab(line["fix"])
        return line["fix"]

    # ================================================================== the test hook
    def test_state(self) -> Dict[str, Any]:
        base = super(Tab, self).test_state()
        run = self._current()
        v = run["view"] if run else None
        comp = self.compares.get(run["label"]) if run else None
        stab = v["stability"] if v else None
        sc = self.app.scope.page_state()
        import math as _m
        sel_cells = 0
        if stab is not None:
            sel_cells = int(sum(1 for row in stab["matrix"].tolist() for x in row if not _m.isnan(x)))
        cr = self.combo_running
        base.update({
            "ready": self._is_ready() and self.running is None,
            "readiness": self._readiness(),
            "level": self.setup["level"],
            "level_refusals": {lv: mj.level_refusal(self.facts, lv) for lv in mj.LEVELS},
            "die_features": self.setup["die_features"],
            "pool": self._pool(),
            "pool_text": self.pool_label.cget("text"),
            "candidates": self._candidates(),
            "img_kinds": _img_kinds([f for f, _g in self._candidates()]),
            "schemes": list(self.setup["schemes"]),
            "site_scope": self.setup["site_scope"],
            "coincide": self.coincide,
            "method": self.setup["method"],
            "n_features": self.setup["n_features"],
            "best_note": getattr(self, "best_note", ""),
            "alphas": self.setup["alphas"],
            "alpha_text": self.setup["alpha_text"],
            "name": self.name_var.get(),
            "notes": self.notes_var.get(),
            "running": self.running is not None,
            "progress": self.progress_text,
            "runs": [{"exp_id": p["exp_id"], "label": p["tag"], "level": p["level"],
                      "r2": float(p["view"]["metrics"].get("r2", float("nan"))),
                      "rmse": float(p["view"]["metrics"].get("rmse", float("nan"))), "n": p["view"]["n_rows"]}
                     for p in self.runs],
            "shown": run["tag"] if run else None,
            "summary": v["summary"] if v else "",
            "baselines": v["baselines"] if v else "",
            "cross_note": v["cross_note"] if v else "",
            "warnings": self._warn_list(v),
            "notes_shown": len(self.notes) if self._notes_full else min(1, len(self.notes)),
            "page": self.page,
            "result_charts": self.result_chart if self.result_narrow else "both",
            "parity": {"n": v["parity"]["n"] if v else 0, "groups": len(set(v["parity"]["groups"])) if v else 0,
                       "overlay": self.overlay, "legend_folded": bool(getattr(self, "_parity_folded", False)),
                       "title": title_of(self.charts.get("parity")) if self.charts else "",
                       "px": (self.charts["parity"].winfo_width(), self.charts["parity"].winfo_height())
                       if self.charts else (0, 0),
                       # W7: the caption under the plot: the fitted line and y = x named, the fit's numbers
                       "caption": getattr(self, "parity_caption", ""),
                       "left_out": list(self.charts["parity"].shown.left_out) if self.charts else []},
            "radius": dict(getattr(self, "radius_drawn", None) or {"title": "", "n": 0, "message": "", "shown": None},
                           what=self.charts["radius"].shown.what if self.charts else ""),
            "image_set": ({"id": self.img_set["id"], "name": self.img_set["name"], "columns": list(self.img_set["columns"]),
                           "dies_with": self.img_set["dies_with"], "dies_tem": self.img_set["dies_tem"]}
                          if self.img_set else None),
            "image_sets": [s["name"] for s in self.img_sets],
            "bars": dict(v["bars"]) if v else {"labels": [], "values": [], "secondary": []},
            "prune_note": str(v.get("prune_note") or "") if v else "",
            "prune_note_shown": bool(self.prune_label.winfo_ismapped()),
            "feature_scatter": self.fscatter,
            "residuals": self.setup["residuals"],
            "folds": len(v["fold_rows"]) if v else 0,
            "stability": {"features": stab["features"], "folds": stab["folds"], "weak": stab["weak"],
                          "n_rows": len(stab["rows"]), "selected": sel_cells} if stab else None,
            "compare": {"label": comp["label"], "words": comp["words"], "cell": self.cell,
                        "cells": {"%s/%s" % k: (c["r2"], c["rmse"], c["n"]) for k, c in comp["cells"].items()}}
            if comp else None,
            "combinations": {"count_text": getattr(self, "combo_count_text", ""), "running": cr is not None,
                             "time_left": cr.get("time_left", "") if cr else "",
                             "n": self.combo["n"] if self.combo else 0,
                             "best": self.combo["rows"][0][0] if self.combo and self.combo["rows"] else None,
                             "note": self.combo_note.cget("text"),
                             "run_id": self.combo["run_id"] if self.combo else None, "error": self.combo_error},
            "permutation": self._perm_state(run),
            "compare_images": self.compare_page.page_state(),
            "message": self.message,
            # D-49: "wafer" is the whole name (the row may show it cut), "key" the wafer's own (lot, wafer)
            "training_dies": [{"wafer": (self._train_whole.get(str(i)) or (None, self.train_tree.item(i, "text")))[1],
                               "key": list((self._train_whole.get(str(i)) or ((),))[0]),
                               "shown": self.train_tree.item(i, "text"),
                               "values": list(self.train_tree.item(i, "values"))} for i in self.train_tree.get_children()],
            "training_text": self.train_label.cget("text"),
            # W4-ui-budgets: what the setup column shows (rows wholly in view) and the Training dies columns
            "training_shown": bool(self.train_host.winfo_manager()),
            "training_columns": self._train_columns_shown(),
            "pool_rows_in_view": _rows_in_view(self.pool_list.tree),
            "scheme_texts": {sc: self.scheme_checks[sc].cget("text") for sc in self.scheme_checks},
            "curve": {"running": self.curve_running is not None, "text": self.curve_label.cget("text"),
                      "k": list((self.curves.get(run["exp_id"]) or {}).get("k", [])) if run else []},
            "main_feature": self._main(), "keep_main": self.setup["keep_main"], "prune": self.setup["prune"],
            "nested_rank": bool(self.setup.get("nested_rank", True)),
            "reference": {"text": self.ref_label.whole_text, "action": str(self.ref_btn.cget("text")),
                          "shown": bool(self.ref_btn.winfo_manager())},
            "prune_beside": self._prune_beside, "alpha_by": self.setup["alpha_by"],
            "enters": {k: self.pool_list.extra2(k) for k, _, _ in self.pool_list._items},
            "pool_groups": {k: x for k, _, x in self.pool_list._items},
            "fold_columns": list(v["fold_columns"]) if v else [],
            "metrics": dict(v["metrics"]) if v else {},
            # D-44, D-48: the Rows line here, its list the scope's (top bar)
            "rows_line": self.rows_label.cget("text"), "where": self._where(), "rows_open": self._rows_open(),
            "rows_columns": sc["columns"], "rows_column": sc["column"],
            "rows_values": sc["values"], "rows_checked": sc["checked"],
            "rows_note": sc["note"], "rows_draft": sc["draft"], "rows_error": self.rows_error,
            "rows_counts": sc["counts"],
            "table_rows": int(len(self.prep.df)) if self.prep is not None else 0,
        })
        return base

    def _perm_state(self, run: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        p = self.perm.get(run["exp_id"]) if run else None
        return {"running": self.perm_running is not None, "p": p["p"] if p else None,
                "observed": p["observed"] if p else None, "n": p["n"] if p else 0,
                "text": self.perm_label.cget("text")}


def _rows_in_view(tree: Any) -> int:
    """The rows of a Treeview wholly inside its height (test_state)."""
    h = tree.winfo_height()
    n = 0
    for iid in tree.get_children():
        b = tree.bbox(iid)
        if b and b[1] + b[3] <= h:
            n += 1
    return n


# ------------------------------------------------------------------------------------ thread jobs

def _list_image_sets(ctx: Any, store: Any) -> List[Dict[str, Any]]:
    """The saved image feature sets for the Image features list: "imgfeat-01 (25 images, 27 columns)"."""
    sets = store.image_feature_sets()
    return [{"id": int(i), "name": str(n), "label": "%s (%d images, %d columns)" % (n, int(k), int(c))}
            for i, n, k, c in zip(sets["id"], sets["name"], sets["n_images"], sets["n_columns"])]


def _prepare_step(ctx: Any, table: Any, other: Any, pool: Sequence[str], cfg: Dict[str, Any],
                  n_batches: int) -> Dict[str, Any]:
    """The run's config from plain values (semlab.ml loads here, not on the Tk thread), then
    prepare_xy and the fold batches."""
    from semlab.ml import ValidationConfig
    config = ValidationConfig.from_dict(cfg)
    out = mj.prepare_run(ctx, table, other, pool, config, n_batches)
    out["config"] = config
    return out


def _prepare_combos_step(ctx: Any, table: Any, pool: Sequence[str], cfg: Dict[str, Any], sizes: Sequence[int],
                         must: Sequence[str], n_batches: int) -> Dict[str, Any]:
    from semlab.ml import ValidationConfig
    config = ValidationConfig.from_dict(cfg)
    out = mj.prepare_combinations(ctx, table, pool, config, sizes, must, n_batches)
    out["config"] = config
    return out


def _duration(s: float) -> str:
    if not math.isfinite(s):
        return "?"
    if s < 90:
        return "%d s" % max(1, int(round(s)))
    if s < 5400:
        return "%d min" % int(round(s / 60.0))
    return "%.1f h" % (s / 3600.0)
