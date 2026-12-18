"""Experiments (ui.md section 8): the record of every model run. A run can be reopened, read, annotated,
compared, exported and deleted, its settings loaded back into the Model tab, and its model applied
(Predict).

Two cards (D-24). **Experiments**: a filter (name, tags, notes, dataset and feature names), the runs in a
VirtualTable, newest first, the two runs of one Compare run as neighbours (number, name, date, scheme,
level, R2, cross-level R2, RMSE, rows, groups, features, selection, SEM, TEM, model, tags); Compare (two
or more rows selected, or one run of a Compare pair), Export..., Delete, Reload, Hide runs. **The
selected run** (titled "#12 name"): Load settings into Model, Register model..., Predict with this
model, and the pages Summary | Parity | Features | Folds | Settings | Data | Predict, with the run's
Notes and Tags under them, saved 500 ms after the last keystroke (a pending save is written at once when
the selection changes). With Compare the card shows the pages Table | Parity | Features of the runs.

Every read and write is a thread job (semlab.ui.experiments_jobs); a page is drawn only when shown and
only when its content changed (R-48). A run saved in the Model tab ("experiments" on the bus) reloads
the list.

test_state() keys:
    experiments      [(id, name)] in the table's order (the filter applied);  selected  the id or None
    selection        the ids selected in the table;  filter  the filter text
    detail           the summary line of the selected run;  detail_page  the page shown
    detail_data      the detail job's result (summary lines, parity n, selection rows, settings, data lines)
    notes, tags      the boxes' text;  saved  {id: (notes, tags)} the last saves written
    compare          the Compare job's result or None;  compare_page
    runs_shown       whether the run list shows (it folds on a short window while Predict is open)
    predict          PredictPage.page_state() (model None before Predict with this model)
    model_column     {experiment id: "cd_top v3"} the Model column (D-26; "" when not registered)
    exported         the paths of the last Export;  deleted  the ids of the last Delete;  question  its text
    drawn            {page: number of draws} (R-48)

test_action(...) names:
    reload() / select(exp_id) / select_many(ids) / set_filter(text)
    set_page(page)                            a detail page, or the Predict page's "wafers" | "output"
    set_notes(text) / set_tags(text)          typed into the boxes (saved 500 ms later)
    compare(ids=None) / set_compare_page(page) / close_compare()
    export(folder=None, ids=None) / delete(confirm=None, ids=None) / load_settings(exp_id=None)
    predict(exp_id=None) / register_model(exp_id=None, answer=None) / show_runs(show)
    set_target(value_or_label) / select_wafer(wafer)
    set_filters(only_tem=None, only_unseen=None) / sort_output(key, ascending=True)
    save_output(folder, split=None) / cancel_save() / open_folder(folder) / open_alignment()
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence

from semlab.ui import experiments_jobs as xj
from semlab.ui import theme
from semlab.ui.coefwords import COEF_BARS_TITLE, coef_bars_tip
from semlab.ui.fitwords import FIT_LABEL, IDENTITY_LABEL, fit_words
from semlab.ui.tabs.base import TabBase
from semlab.ui.widgets.card import Card, card_gap
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.virtualtable import Column, VirtualTable

LIST_OPEN_HEIGHT = 800      # from this tab height (px at 100 %) the list shows 8 rows, below it 4
# under this tab height (px at 100 %) the list folds while Predict is open: the tab is about 470 at
# 1280x775 and 730 at 2048x1100 on the owner's 125 % (walk3 folded it at 2048 with 800)
LIST_FOLD_HEIGHT = 640
PREDICT_FOLD_HEIGHT = 760   # the Predict page with a model: its chart needs more room (W7 walk at 1280x775, 96 dpi)
EMPTY = "No experiments yet. Run a model in the Model tab; every run is recorded here."
SAVE_MS = 500               # notes and tags are saved this long after the last keystroke (ui.md 8)
PAGES = [("summary", "Summary"), ("parity", "Parity"), ("radius", "Radius"), ("features", "Features"),
         ("folds", "Folds"), ("settings", "Settings"), ("data", "Data"), ("predict", "Predict")]
COMPARE_PAGES = [("table", "Table"), ("parity", "Parity"), ("features", "Features")]
DIFF_COLOR = "#b45309"      # a Compare cell whose runs differ
SIDE_MIN = 760              # the Features page's width (px at 100 %) from which the bars stand beside the table


def _f3(v: Any) -> str:
    return xj.fmt(v, 3)


def _text_cell(x: Any) -> str:
    """A fold-table text cell: empty for a missing value (walk4 showed "nan" under alpha at grid end)."""
    if x is None or (isinstance(x, float) and x != x) or str(x) == "nan":
        return ""
    return str(x)


def _diff_color(v: Any) -> Optional[str]:
    return DIFF_COLOR if isinstance(v, xj.Differs) else None


def _text_box(parent: Any) -> Any:
    """A read-only, selectable text box with a scroll bar (Summary, Settings, Data)."""
    c = theme.COLORS
    box = ttk.Frame(parent)
    box.columnconfigure(0, weight=1)
    box.rowconfigure(0, weight=1)
    t = tk.Text(box, wrap="word", borderwidth=0, relief="flat", height=6, highlightthickness=0,
                background=c["panel"], foreground=c["text"], selectbackground=c["select"],
                selectforeground=c["select_text"], padx=theme.px(4), pady=theme.px(2), font="TkDefaultFont")
    t.grid(row=0, column=0, sticky="nsew")
    ys = ttk.Scrollbar(box, orient="vertical", command=t.yview)
    ys.grid(row=0, column=1, sticky="ns")
    t.configure(yscrollcommand=ys.set, state="disabled")
    box.text = t
    return box


def _set_text(t: Any, text: str) -> None:
    t.configure(state="normal")
    t.delete("1.0", "end")
    t.insert("1.0", text)
    t.configure(state="disabled")


class Tab(TabBase):
    name = "experiments"
    title = "Experiments"

    def __init__(self, app: Any, frame: Any) -> None:
        super(Tab, self).__init__(app, frame)
        self.all_runs = []          # type: List[Dict[str, Any]]   every run, in the list's order
        self.runs = []              # type: List[Dict[str, Any]]   the runs the filter lets through (table rows)
        self.selected = None        # type: Optional[int]
        self.page = None            # type: Any   the PredictPage
        self.detail = ""
        self.data = None            # type: Optional[Dict[str, Any]]   the detail job's result
        self.cmp = None             # type: Optional[Dict[str, Any]]   the Compare job's result
        self.mode = "detail"        # "detail" | "compare"
        self.detail_page = "summary"
        self.compare_page = "table"
        self.filter_text = ""
        self.refreshes = 0
        self.list_open = None       # type: Optional[bool]   None: by the tab's height
        self.predict_open = False
        self.charts = {}            # type: Dict[str, Any]
        self.drawn = {}             # type: Dict[str, Any]
        self.draws = {}             # type: Dict[str, int]
        self.saved = {}             # type: Dict[int, Any]
        self.exported = []          # type: List[str]
        self.deleted = []           # type: List[int]
        self.question = ""
        self._notes_for = None      # type: Optional[int]   the run whose notes and tags are in the boxes
        self._dirty = False
        self._filling = False

    # ------------------------------------------------------------------ building
    def build_content(self) -> None:
        P = theme.px
        f = self.frame
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        c = self.cards = {}
        lc = c["list"] = Card(f, "Experiments")
        lc.grid(row=0, column=0, sticky="nsew")
        self.compare_btn = lc.add_action("Compare", lambda: self.act_compare())
        self.export_btn = lc.add_action("Export...", lambda: self.act_export())
        self.delete_btn = lc.add_action("Delete", lambda: self.act_delete())
        lc.add_action("Reload", lambda: self.act_reload())
        self.runs_btn = lc.add_action("Hide runs", lambda: self.act_show_runs(not self._list_shown()))
        lc.body.columnconfigure(0, weight=1)
        fb = self.filter_row = ttk.Frame(lc.body)     # folds with the list: it filters the list
        fb.grid(row=0, column=0, sticky="ew", pady=(0, P(4)))
        # a grid master whose slaves are all removed keeps its old size (walk7: the folded card stayed 250 px
        # high and empty): one 1 px slave always stays
        ttk.Frame(lc.body, height=1).grid(row=2, column=0, sticky="ew")
        fb.columnconfigure(1, weight=1)
        ttk.Label(fb, text="Filter").grid(row=0, column=0, padx=(0, P(4)))
        self.filter_var = tk.StringVar(value="")
        self.filter_entry = ttk.Entry(fb, textvariable=self.filter_var, width=40)
        self.filter_entry.grid(row=0, column=1, sticky="w")
        self.filter_var.trace_add("write", lambda *a: self.debounce("filter", 150, self._apply_filter))
        self.count_label = ttk.Label(fb, text="", style="Muted.TLabel")
        self.count_label.grid(row=0, column=2, sticky="e", padx=(P(8), 0))
        self.list_host = ttk.Frame(lc.body, height=P(140))
        self.list_host.grid(row=1, column=0, sticky="ew")
        self.list_host.grid_propagate(False)
        self.list_host.columnconfigure(0, weight=1)
        self.list_host.rowconfigure(0, weight=1)
        cols = [Column("id", "#", width=P(36), anchor="e"), Column("name", "Name", width=P(190)),
                Column("created_at", "Date", width=P(124), fmt=xj._when), Column("scheme", "Scheme", width=P(56)),
                Column("level", "Level", width=P(40)), Column("r2", "R2", width=P(50), anchor="e", fmt=_f3),
                Column("cross_r2", "Cross R2", width=P(60), anchor="e", fmt=_f3),
                Column("rmse", "RMSE", width=P(54), anchor="e", fmt=_f3),
                Column("n_rows", "Rows", width=P(50), anchor="e"), Column("n_groups", "Groups", width=P(50), anchor="e"),
                Column("n_features", "Feat.", width=P(40), anchor="e"), Column("selection", "Selection", width=P(60)),
                Column("model", "Model", width=P(80)), Column("tags", "Tags", width=P(100)),
                Column("sem", "SEM", width=P(110)), Column("tem", "TEM", width=P(90))]
        self.table = VirtualTable(self.list_host, cols, jobs=self.app.jobs, show_filter=False, selectmode="extended",
                                  on_select=self._clicked, on_activate=lambda i: self.act_predict(),
                                  empty_text=EMPTY, job_name="Experiments")
        self.table.grid(row=0, column=0, sticky="nsew")
        # D-55 (W7-ui-layout-stable): the widths are the build's, at least the titles' ("Lev...", "Cross..." were cut in
        # walk1 at 1280); fitted on every fill they moved with the runs listed (Name 63 px before a run, 229 after)
        self.table.fit_headers()
        # the selected run
        dc = c["detail"] = Card(f, "")
        dc.grid(row=1, column=0, sticky="nsew", pady=(card_gap(), 0))
        self.load_btn = dc.add_action("Load settings into Model", lambda: self.act_load_settings())
        # D-26: a run the user keeps becomes a registered model (Models tab); nothing is registered by itself
        self.register_btn = dc.add_action("Register model...", lambda: self.act_register_model())
        self.predict_btn = dc.add_action("Predict with this model", lambda: self.act_predict())
        self.close_cmp_btn = dc.add_action("Back to the run", lambda: self.act_close_compare())
        self.close_cmp_btn.pack_forget()
        b = dc.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(1, weight=1)
        self.pagebar = Segmented(b, PAGES, value="summary", on_change=lambda v: self.act_set_page(v))
        self.pagebar.grid(row=0, column=0, sticky="w", pady=(0, P(4)))
        self.cmpbar = Segmented(b, COMPARE_PAGES, value="table", on_change=lambda v: self.act_set_compare_page(v))
        self.cmpbar.grid(row=0, column=0, sticky="w", pady=(0, P(4)))
        self.cmpbar.grid_remove()
        self.empty_label = ttk.Label(b, text=EMPTY, style="Muted.TLabel", justify="left")
        self.empty_label.grid(row=1, column=0, sticky="nw")
        host = self.page_host = ttk.Frame(b)
        host.grid(row=1, column=0, sticky="nsew")
        host.columnconfigure(0, weight=1)
        host.rowconfigure(0, weight=1)
        self.pages = {}             # type: Dict[str, Any]
        for key in [k for k, _ in PAGES] + ["c_" + k for k, _ in COMPARE_PAGES]:
            fr = ttk.Frame(host)
            fr.grid(row=0, column=0, sticky="nsew")
            fr.columnconfigure(0, weight=1)
            fr.rowconfigure(0, weight=1)
            fr.grid_remove()
            self.pages[key] = fr
        for key in ("summary", "settings", "data"):
            box = _text_box(self.pages[key])
            box.grid(row=0, column=0, sticky="nsew")
            setattr(self, key + "_text", box.text)
        fp = self.pages["features"]
        fp.columnconfigure(0, weight=3)
        fp.columnconfigure(1, weight=2)
        fp.rowconfigure(0, weight=0)        # the selection line keeps its height (walk2: a band around it)
        fp.rowconfigure(1, weight=1)
        self.sel_line = ttk.Label(fp, text="", style="Muted.TLabel", justify="left")
        self.sel_line.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, P(4)))
        self.sel_line.bind("<Configure>", lambda e: self.sel_line.configure(wraplength=max(80, e.width - 4)))
        scols = [Column("feature", "Feature", width=P(140)), Column("final", "Final", width=P(40)),
                 Column("freq", "Folds %", width=P(56), anchor="e", fmt=lambda v: xj.fmt(v, 3)),
                 Column("rank", "Rank", width=P(44), anchor="e", fmt=lambda v: xj.fmt(v, 3)),
                 # walk5: two quantities, two names: the formula's coefficient (per unit of the
                 # feature) and the bars' (per one standard deviation); then the folds' mean and sd
                 Column("coef_final", "Coef. (formula)", width=P(92), anchor="e", fmt=lambda v: xj.fmt(v, 4)),
                 Column("coef_sd1", "Per 1 SD", width=P(64), anchor="e", fmt=lambda v: xj.fmt(v, 4)),
                 Column("coef", "Folds mean", width=P(76), anchor="e", fmt=lambda v: xj.fmt(v, 4)),
                 Column("sd", "Folds sd", width=P(60), anchor="e", fmt=lambda v: xj.fmt(v, 3)),
                 Column("sign", "Same sign %", width=P(76), anchor="e", fmt=lambda v: xj.fmt(v, 3))]
        self.sel_table = VirtualTable(fp, scols, jobs=self.app.jobs, show_filter=False, selectmode="extended",
                                      empty_text="No selection stored", job_name="Selection")
        self.sel_table.grid(row=1, column=0, sticky="nsew")
        self.bars_host = ttk.Frame(fp, width=P(240), height=P(120))
        self.bars_host.grid(row=1, column=1, sticky="nsew", padx=(P(8), 0))
        self.bars_host.grid_propagate(False)
        fp.bind("<Configure>", lambda e: self._fit_side(e.width), add="+")
        self.fold_table = VirtualTable(self.pages["folds"], [Column("group", "group")], jobs=self.app.jobs,
                                       show_filter=False, selectmode="extended", empty_text="No folds stored",
                                       job_name="Folds")
        self.fold_table.grid(row=0, column=0, sticky="nsew")
        self.cmp_table = VirtualTable(self.pages["c_table"], [Column("what", "")], jobs=self.app.jobs,
                                      show_filter=False, selectmode="extended", empty_text="", job_name="Compare")
        self.cmp_table.grid(row=0, column=0, sticky="nsew")
        self.cmp_note = ttk.Label(self.pages["c_table"], text="Amber: the runs differ there.", style="Muted.TLabel")
        self.cmp_note.grid(row=1, column=0, sticky="w", pady=(P(4), 0))
        self.cmp_feat = VirtualTable(self.pages["c_features"], [Column("feature", "Feature")], jobs=self.app.jobs,
                                     show_filter=False, selectmode="extended", empty_text="", job_name="Compare")
        self.cmp_feat.grid(row=0, column=0, sticky="nsew")
        ttk.Label(self.pages["c_features"], text="Standardised coefficient of each feature each run kept; amber: "
                                                 "kept by some runs only.", style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(P(4), 0))
        from semlab.ui.widgets.predict import PredictPage
        self.page = PredictPage(self.pages["predict"], self.app, key=self.key("predict"),
                                on_open_alignment=self._open_alignment)
        self.page.grid(row=0, column=0, sticky="nsew")
        self.predict_empty = ttk.Label(self.pages["predict"], text="Predict with this model applies the run's "
                                       "model to the SEM data you choose, the wafers it never saw too.",
                                       style="Muted.TLabel")
        self.predict_empty.grid(row=0, column=0, sticky="n")
        self.page.grid_remove()
        # notes and tags of the selected run, edited in place
        nt = self.notes_row = ttk.Frame(b)
        nt.grid(row=2, column=0, sticky="ew", pady=(P(6), 0))
        nt.columnconfigure(1, weight=3)
        nt.columnconfigure(3, weight=1)
        ttk.Label(nt, text="Notes").grid(row=0, column=0, sticky="nw", padx=(0, P(4)))
        cc = theme.COLORS
        self.notes_box = tk.Text(nt, height=2, wrap="word", font="TkDefaultFont", relief="flat", borderwidth=0,
                                 highlightthickness=1, highlightbackground=cc["border"], highlightcolor=cc["accent"],
                                 background=cc["panel"], foreground=cc["text"], undo=True)
        self.notes_box.grid(row=0, column=1, sticky="ew")
        self.notes_box.bind("<<Modified>>", lambda e: self._typed())
        ttk.Label(nt, text="Tags").grid(row=0, column=2, sticky="nw", padx=(P(10), P(4)))
        self.tags_var = tk.StringVar(value="")
        self.tags_entry = ttk.Entry(nt, textvariable=self.tags_var, width=24)
        self.tags_entry.grid(row=0, column=3, sticky="new")
        self.tags_var.trace_add("write", lambda *a: self._typed())
        self.save_label = ttk.Label(nt, text="", style="Muted.TLabel")
        self.save_label.grid(row=1, column=1, columnspan=3, sticky="w")
        f.bind("<Configure>", lambda e: self._fit_list(e.height), add="+")
        self.subscribe("experiments", lambda **kw: self.act_reload())
        self.subscribe("models", lambda **kw: self.act_reload())         # the Model column
        self.subscribe("project", lambda **kw: self.act_reload())
        self._show_mode()
        # the list as soon as the project's store is open (a tab built before it, on a reopened workspace
        # shown first, listed nothing: W3-ui-experiments test 7)
        self.app.when_ready(self.act_reload)

    def _fit_side(self, width: int) -> None:
        wide = width >= theme.px(SIDE_MIN)
        if wide != bool(self.bars_host.winfo_manager()):
            if wide:
                self.bars_host.grid()
            else:
                self.bars_host.grid_remove()

    def _chart_shown(self) -> bool:
        """A page whose chart needs the height: Parity, Features, Predict (with a model), Compare's Parity."""
        if self.mode == "compare":
            return self.compare_page == "parity"
        if self.detail_page == "predict":
            return self.predict_open
        return self.detail_page in ("parity", "radius", "features")

    def _short(self) -> bool:
        # W7: the Predict page holds five lines over its chart; under the run list and the notes at 1280x775 at
        # 100 % (a 680 px tab) its Radius chart kept a 60 px plot and lost its legend and caption
        limit = PREDICT_FOLD_HEIGHT if (self.mode != "compare" and self.detail_page == "predict"
                                        and self.predict_open) else LIST_FOLD_HEIGHT
        return self.frame.winfo_height() < theme.px(limit)

    def _list_shown(self) -> bool:
        """On a short tab (1280x775) the run list folds while a chart page shows (walk1: the Features
        page's bars showed 1 of 3 under the list and the notes); Show runs brings it back."""
        if self.list_open is not None:
            return self.list_open
        return not (self._short() and self._chart_shown())

    def _fit_list(self, height: Optional[int] = None) -> None:
        """The run list takes 8 rows on a tall tab (6 with Predict open), 4 on a short one; on a short
        tab with Predict shown it folds (walk1 at 1280x775: the wafer map read "Too small" under it)."""
        if height is None:
            height = self.frame.winfo_height()
        tall = height >= theme.px(LIST_OPEN_HEIGHT)
        n = (6 if self.predict_open else 8) if tall else 4
        t = self.table
        h = t._head_h + n * t.row_h + t.hsb.winfo_reqheight() + theme.px(4)
        if int(self.list_host.cget("height")) != int(h):
            self.list_host.configure(height=int(h))
        shown = self._list_shown()
        self.runs_btn.configure(text="Hide runs" if shown else "Show runs")
        if shown != bool(self.list_host.winfo_manager()):
            # the filter row folds with the list it filters (walk6 c2: at interface 150 % on 1280x775 the
            # Predict pages kept no table row under it)
            if shown:
                self.filter_row.grid()
                self.list_host.grid()
            else:
                self.filter_row.grid_remove()
                self.list_host.grid_remove()
        # the notes and tags stay with the run's text pages on a short tab; a chart page takes their room
        notes = self.mode == "detail" and self.selected is not None and not (self._short() and self._chart_shown())
        if notes != bool(self.notes_row.winfo_manager()):
            if notes:
                self.notes_row.grid()
            else:
                self.notes_row.grid_remove()

    def act_show_runs(self, show: bool) -> None:
        """Show or fold the run list (folded by itself on a short window while Predict is shown)."""
        self.list_open = bool(show)
        self._fit_list()

    def refresh(self, changed: Any) -> None:
        self.refreshes += 1          # tests/ui/test_app.py TabsTest counts them (as on the placeholders)
        if "*" in changed and self.app.store is not None:
            self.act_reload()

    def on_show(self) -> None:
        if self.built:
            if self.app.store is not None and getattr(self, "_read_store", None) is not self.app.store:
                self.act_reload()           # built before the project's store was open (a reopened workspace)
            self.debounce("show", 1, lambda: self._draw() if self.visible else None)

    # ------------------------------------------------------------------ the list
    def act_reload(self) -> None:
        if self.app.store is None:
            return
        self._read_store = self.app.store
        self.submit(xj.list_job, self.app.store, self.app.ws, name="Reading the experiments", view="list",
                    on_done=self._listed)

    def _listed(self, rows: List[Dict[str, Any]]) -> None:
        self.all_runs = xj.order_runs(rows)
        self._apply_filter(keep=True)

    def act_set_filter(self, text: str) -> None:
        self.filter_var.set(text)
        self._apply_filter()

    def _apply_filter(self, keep: bool = True) -> None:
        self.filter_text = self.filter_var.get()
        runs = [r for r in self.all_runs if xj.matches(r, self.filter_text)]
        self.runs = runs
        self.table.set_rows([[r["id"], r["name"], r["created_at"], r["scheme"], r["level"], r["r2"],
                              r.get("cross_r2"), r["rmse"], r["n_rows"], r["n_groups"], r["n_features"],
                              r.get("selection", ""), r.get("model", ""), r["tags"], r.get("sem", ""),
                              r.get("tem", "")] for r in runs])
        n, total = len(runs), len(self.all_runs)
        self.count_label.configure(text=("%d of %d runs" % (n, total)) if self.filter_text.strip() else
                                   ("%d run%s" % (total, "" if total == 1 else "s")))
        ids = [int(r["id"]) for r in runs]
        if self.selected in ids:
            self.table.select([ids.index(self.selected)])
            self._refresh_row_detail()
        elif ids and not self.filter_text.strip():
            self.act_select(ids[0])
        elif not ids and not self.all_runs:
            self._show_empty()

    def _clicked(self) -> None:
        sel = self.table.selection()
        cur = self.table.current()
        if len(sel) > 1:
            self._update_buttons()
            return
        if cur is None or cur >= len(self.runs):
            return
        i = int(self.runs[cur]["id"])
        if i != self.selected:
            self._show_run(i)
        self._update_buttons()

    def act_select(self, exp_id: int) -> None:
        ids = [int(r["id"]) for r in self.runs]
        if int(exp_id) not in ids:
            raise KeyError("no experiment %s" % exp_id)
        self._show_run(int(exp_id))         # the state first: select() comes back through _clicked (R-78)
        self.table.select([ids.index(int(exp_id))])

    def act_select_many(self, ids: Sequence[int]) -> None:
        pos = [i for i, r in enumerate(self.runs) if int(r["id"]) in set(int(x) for x in ids)]
        self.table.select(pos)

    def _selected_ids(self) -> List[int]:
        return [int(self.runs[i]["id"]) for i in self.table.selection() if i < len(self.runs)]

    def _update_buttons(self) -> None:
        n = len(self._selected_ids())
        r = self._run(self.selected)
        pair = r is not None and r.get("pair") is not None
        self.compare_btn.state(["!disabled"] if (n >= 2 or pair) else ["disabled"])
        for btn in (self.export_btn, self.delete_btn):
            btn.state(["!disabled"] if n or self.selected is not None else ["disabled"])

    def _run(self, exp_id: Optional[int]) -> Optional[Dict[str, Any]]:
        if exp_id is None:
            return None
        return next((x for x in self.all_runs if int(x["id"]) == int(exp_id)), None)

    def _show_run(self, exp_id: int) -> None:
        self._flush_notes()
        self.selected = int(exp_id)
        self.mode = "detail"
        self._refresh_row_detail()
        self.data = None
        self._fill_notes()
        self._show_mode()
        self.submit(xj.detail_job, self.app.store, self.app.ws, int(exp_id), name="Reading the run", view="detail",
                    on_done=self._detail_in,
                    on_error=lambda exc, t: self.status("Cannot read #%d: %s" % (exp_id, exc), "error"))

    def _refresh_row_detail(self) -> None:
        r = self._run(self.selected)
        if r is None:
            return
        from semlab.ui.words import count
        self.detail = "#%d %s: %s, %s level, R2 %s, RMSE %s, %s in %s, %s%s" % (
            int(r["id"]), r["name"], r["scheme"], r["level"], _f3(r["r2"]), _f3(r["rmse"]), count(r["n_rows"], "row"),
            count(r["n_groups"], "group"), count(r["n_features"], "feature"),
            ("; tags " + r["tags"]) if r.get("tags") else "")
        if r.get("group"):
            self.detail += "; " + str(r["group"])
        if self.mode == "detail":
            self.cards["detail"].set_title("#%d %s" % (int(r["id"]), r["name"]))

    def relabel(self) -> None:
        """D-49: the Predict page's targets, wafers and csv named again (nothing predicted again), and the run's
        details read again from the store (its wafers by the display names of now; no SEM table is read)."""
        if self.page is not None:
            self.page.relabel(self._targets())
        if self.mode == "compare" and getattr(self, "cmp", None):
            # the Compare pages name the runs' csv and wafers too: read again from the store (no SEM table), drawn now,
            # not on their next draw (W7-ui-layout-rest)
            self.act_compare(list(self.cmp["ids"]))
        if self.selected is not None and self.data is not None:
            exp_id = int(self.selected)
            self.submit(xj.detail_job, self.app.store, self.app.ws, exp_id, name="Reading the run", view="detail",
                        on_done=self._detail_in,
                        on_error=lambda exc, t: self.status("Cannot read #%d: %s" % (exp_id, exc), "error"))

    def _detail_in(self, d: Dict[str, Any]) -> None:
        if int(d["id"]) != self.selected:
            return
        self.data = d
        self._draw()

    def _show_empty(self) -> None:
        self.selected = None
        self.data = None
        self.detail = ""
        self.cards["detail"].set_title("")
        self.empty_label.grid()
        self.page_host.grid_remove()
        self.pagebar.grid_remove()
        self.notes_row.grid_remove()

    # ------------------------------------------------------------------ pages
    def act_set_page(self, page: str) -> None:
        """A detail page; "wafers" / "files" / "output" are the Predict page's own panes (shown on the Predict
        page)."""
        if page in ("wafers", "files", "output"):
            if self.detail_page != "predict":
                self.act_set_page("predict")
            self.page.act_set_page(page)
            return
        if page not in dict(PAGES):
            raise KeyError(page)
        self.detail_page = page
        self.pagebar.set(page)
        self.mode = "detail"
        self._show_mode()
        if page == "predict" and self.page.page_state().get("model") is None and self.selected is not None:
            self.act_predict()

    def act_set_compare_page(self, page: str) -> None:
        if page not in dict(COMPARE_PAGES):
            raise KeyError(page)
        self.compare_page = page
        self.cmpbar.set(page)
        self._show_mode()

    def _show_mode(self) -> None:
        if not self.built:
            return
        cmp = self.mode == "compare"
        if self.selected is None and not cmp:
            self._show_empty()
            self._fit_list()
            return
        self.empty_label.grid_remove()
        self.page_host.grid()
        if cmp:
            self.pagebar.grid_remove()
            self.cmpbar.grid()
            self.notes_row.grid_remove()
            self.close_cmp_btn.pack(side="left", padx=(theme.px(4), 0))
            for btn in (self.load_btn, self.register_btn, self.predict_btn):
                btn.pack_forget()
        else:
            self.cmpbar.grid_remove()
            self.pagebar.grid()
            self.notes_row.grid()
            self.close_cmp_btn.pack_forget()
            for btn in (self.load_btn, self.register_btn, self.predict_btn):
                btn.pack(side="left", padx=(theme.px(4), 0))
        shown = ("c_" + self.compare_page) if cmp else self.detail_page
        for k, fr in self.pages.items():
            if k == shown:
                fr.grid()
            else:
                fr.grid_remove()
        self._fit_list()
        self._draw()

    def _draw(self) -> None:
        """Draw the page shown, only, and only when its content changed (R-48)."""
        if not self.built or not self.visible:
            return
        if self.mode == "compare":
            page, src = "c_" + self.compare_page, self.cmp
        else:
            page, src = self.detail_page, self.data
        if page == "predict" or src is None:
            return
        if self.drawn.get(page) is src:
            return
        self.drawn[page] = src
        self.draws[page] = self.draws.get(page, 0) + 1
        getattr(self, "_draw_" + page)(src)

    def _chart(self, name: str, kind: str, parent: Any) -> Any:
        ch = self.charts.get(name)
        if ch is None:
            from semlab import plot
            ch = self.charts[name] = getattr(plot, kind)(parent)
            if kind == "BarChart":
                ch.place(relwidth=1.0, relheight=1.0)
            else:
                ch.grid(row=0, column=0, sticky="nsew")
        return ch

    def _draw_summary(self, d: Dict[str, Any]) -> None:
        # the run's notes follow the summary in the same scrolled box, in amber: as a label under it they
        # took the whole page at 1280x775 and left the summary no line (walk1 of W3-ui-experiments)
        t = self.summary_text
        _set_text(t, "\n".join(d["summary"]))
        ref = d.get("reference")
        if ref:                 # D-36 (E-194): first, with its action as a link
            t.configure(state="normal")
            t.insert("1.0", ref[0] + "  ", ("ref",))
            t.insert("1.end", ref[1], ("ref_link",))
            t.insert("1.end", "\n\n")
            t.tag_configure("ref", foreground=theme.COLORS["error"])
            t.tag_configure("ref_link", foreground=theme.COLORS["accent"], underline=True)
            t.tag_bind("ref_link", "<Button-1>", lambda e=None: self.act_use_reference())
            t.tag_bind("ref_link", "<Enter>", lambda e=None: t.configure(cursor="hand2"))
            t.tag_bind("ref_link", "<Leave>", lambda e=None: t.configure(cursor=""))
            t.configure(state="disabled")
        w = d.get("warnings") or []
        if w:
            t.configure(state="normal")
            t.insert("end", "\n\nNotes of the run:\n" + "\n".join("- " + x for x in w), ("warn",))
            t.tag_configure("warn", foreground="#b45309")
            t.configure(state="disabled")

    def _draw_parity(self, d: Dict[str, Any]) -> None:
        ch = self._chart("parity", "ScatterChart", self.pages["parity"])
        p = d["parity"]
        if not p["n"]:
            ch.show_message("No prediction stored")
            return
        m = d["metrics"]
        # W7 (owner, 2026-12-16): the fitted line beside y = x; the caption's second line says which is which
        # and the fit's slope and intercept (D-47: outside the plot)
        fw = fit_words(p["y"], p["y_pred"])
        self.caption_parity = "R2 = %s   RMSE %s   n = %d%s" % (xj.fmt(m.get("r2"), 2), xj.fmt(m.get("rmse")), p["n"],
                                                               "\n" + fw if fw else "")
        ch.set_data(p["y"], p["y_pred"], groups=p["groups"], labels=p["labels"], identity=True, fit=True,
                    annotation=self.caption_parity, fit_label=FIT_LABEL, identity_label=IDENTITY_LABEL)
        ch.set_axis_labels("TEM", "Predicted")
        ch.set_title("Predicted against TEM (%s, %s; held out by the folds)" % (d["level"], d["scheme"]))

    def _draw_radius(self, d: Dict[str, Any]) -> None:
        """W7: the run's own dies, held-out prediction against the wafer radius (from its stored predictions)."""
        ch = self.charts.get("radius")
        if ch is None:
            from semlab.ui.widgets.radius import RUN_Y_TITLE, X_TITLE, make_chart
            ch = self.charts["radius"] = make_chart(self.pages["radius"])
            ch.grid(row=0, column=0, sticky="nsew")
            ch.set_axis_labels(X_TITLE, RUN_Y_TITLE)
        from semlab.ui.widgets.radius import draw_run_radius
        self.radius_drawn = draw_run_radius(ch, d.get("radius"), "%s, %s" % (d["level"], d["scheme"]))

    def _draw_features(self, d: Dict[str, Any]) -> None:
        self.sel_line.configure(text=d.get("selection_line", ""))
        self.sel_table.set_rows(d["selection"])
        self.sel_table.fit_per_set()        # D-55: fixed per column set, never from the rows of a fill
        ch = self._chart("bars", "BarChart", self.bars_host)
        b = d["bars"]
        if b["labels"]:
            ch.set_data(b["labels"], b["values"], secondary=b["secondary"])
            ch.set_title(COEF_BARS_TITLE)
            coef_bars_tip(ch, b.get("coef") or [])
        else:
            ch.show_message("The final model kept no feature")

    def _draw_folds(self, d: Dict[str, Any]) -> None:
        from semlab.ui.tabs import model_jobs as mj
        # D-34 and walk5: the same titles in words and the same order as the Model tab's Folds page
        text = mj.FOLD_TEXT
        self.fold_table.set_columns([Column(k, mj.FOLD_TITLES.get(k, k), width=theme.px(70),
                                            anchor="w" if k in text else "e",
                                            fmt=_text_cell if k in text or k.startswith("n_") or k == "k_ranked"
                                            else (lambda x: xj.fmt(x, 4)))
                                     for k in d["fold_columns"]])
        self.fold_table.set_rows(d["fold_rows"])
        mj.fit_fold_columns(self.fold_table, theme.px)

    def _draw_settings(self, d: Dict[str, Any]) -> None:
        _set_text(self.settings_text, "\n".join(d["settings"]))

    def _draw_data(self, d: Dict[str, Any]) -> None:
        _set_text(self.data_text, "\n".join(d["data"]))

    def _draw_c_table(self, c: Dict[str, Any]) -> None:
        P = theme.px
        self.cmp_table.set_columns([Column("what", "", width=P(150))] +
                                   [Column("r%d" % i, h, width=P(130), color=_diff_color) for i, h in enumerate(c["heads"])])
        self.cmp_table.set_rows(c["rows"])
        self.cmp_table.fit_per_set()

    def _draw_c_parity(self, c: Dict[str, Any]) -> None:
        ch = self._chart("c_parity", "ScatterChart", self.pages["c_parity"])
        p = c["parity"]
        if not p["n"]:
            ch.show_message("No prediction stored")
            return
        # W7: one fit over the points of every run compared (the brief's choice: one line over all shown)
        self.caption_c_parity = fit_words(p["y"], p["y_pred"]).replace("fit:", "fit over every run:")
        ch.set_data(p["y"], p["y_pred"], groups=p["groups"], labels=p["labels"], identity=True, fit=True,
                    annotation=self.caption_c_parity or None, fit_label=FIT_LABEL, identity_label=IDENTITY_LABEL)
        ch.set_axis_labels("TEM", "Predicted")
        ch.set_title("Predicted against TEM: %d runs, one colour each" % len(c["heads"]))

    def _draw_c_features(self, c: Dict[str, Any]) -> None:
        P = theme.px
        self.cmp_feat.set_columns([Column("feature", "Feature", width=P(150), color=_diff_color)] +
                                  [Column("r%d" % i, h, width=P(120), anchor="e") for i, h in enumerate(c["heads"])])
        self.cmp_feat.set_rows(c["features"])
        self.cmp_feat.fit_per_set()

    # ------------------------------------------------------------------ notes and tags (saved as you type)
    def _fill_notes(self) -> None:
        r = self._run(self.selected)
        self._filling = True
        try:
            self.notes_box.delete("1.0", "end")
            if r is not None:
                self.notes_box.insert("1.0", r.get("notes") or "")
            self.notes_box.edit_modified(False)
            self.notes_box.edit_reset()
            self.tags_var.set(r.get("tags", "") if r is not None else "")
        finally:
            self._filling = False
        self._notes_for = self.selected
        self._dirty = False
        self.save_label.configure(text="")

    def _typed(self) -> None:
        if self._filling:
            return
        if not self.notes_box.edit_modified() and self.notes_box.get("1.0", "end-1c") == self._stored_notes() \
                and self.tags_var.get() == self._stored_tags():
            return
        self.notes_box.edit_modified(False)
        if self._notes_for is None:
            return
        self._dirty = True
        self.save_label.configure(text="Not saved yet")
        self.debounce("save", SAVE_MS, self._save_notes)

    def _stored_notes(self) -> str:
        r = self._run(self._notes_for)
        return (r or {}).get("notes") or ""

    def _stored_tags(self) -> str:
        r = self._run(self._notes_for)
        return (r or {}).get("tags") or ""

    def _flush_notes(self) -> None:
        """A save still pending (typed less than 500 ms ago) is written now, for the run it belongs to."""
        afters = self.__dict__.get("_afters", {})
        old = afters.pop(self.key("save"), None)
        if old is not None:
            try:
                self.frame.after_cancel(old)
            except Exception:  # noqa: BLE001 - already run
                pass
            self.app.release(self.key("save"))       # wait_idle waits for a held timer otherwise
        if self._dirty:
            self._save_notes()

    def _save_notes(self) -> None:
        exp_id = self._notes_for
        if exp_id is None or not self._dirty:
            return
        notes = self.notes_box.get("1.0", "end-1c")
        tags = xj.parse_tags(self.tags_var.get())
        self._dirty = False
        r = self._run(exp_id)
        if r is not None:               # the filter and the Tags column follow at once
            r["notes"], r["tags"] = notes, ", ".join(tags)
            r["search"] = xj.search_text(r)
        self.submit(xj.update_job, self.app.store, int(exp_id), notes, tags, name="Saving the notes",
                    on_done=self._notes_saved,
                    on_error=lambda exc, t: self.status("Notes of #%d not saved: %s" % (exp_id, exc), "error"))

    def _notes_saved(self, res: Dict[str, Any]) -> None:
        self.saved[int(res["id"])] = (res["notes"], ", ".join(res["tags"] or []))
        if res["id"] == self._notes_for and not self._dirty:
            self.save_label.configure(text="Saved")
        # the Tags column of that row
        for i, r in enumerate(self.runs):
            if int(r["id"]) == int(res["id"]):
                self.table.rows[i][13] = r["tags"]
                self.table.repaint()
                break

    def act_set_notes(self, text: str) -> None:
        """Typed into the Notes box (replaces its text)."""
        self.notes_box.delete("1.0", "end")
        self.notes_box.insert("1.0", text)
        self._typed()

    def act_set_tags(self, text: str) -> None:
        self.tags_var.set(text)

    # ------------------------------------------------------------------ compare, export, delete
    def act_compare(self, ids: Optional[Sequence[int]] = None) -> bool:
        """Compare: two or more runs (the rows selected); one run of a Compare pair compares the two."""
        ids = [int(i) for i in ids] if ids is not None else self._selected_ids()
        if len(ids) == 1:
            r = self._run(ids[0])
            if r is not None and r.get("pair") is not None:
                ids = [ids[0], int(r["pair"])]
        if len(ids) < 2:
            self.status("Select two or more runs to compare (Ctrl or Shift click)", "warn")
            return False
        self._flush_notes()
        self.submit(xj.compare_job, self.app.store, ids, name="Comparing runs", view="compare", on_done=self._compared,
                    on_error=lambda exc, t: self.status("No comparison: %s" % exc, "error"))
        return True

    def _compared(self, c: Dict[str, Any]) -> None:
        self.cmp = c
        self.mode = "compare"
        self.cards["detail"].set_title("Compare " + ", ".join("#%d" % i for i in c["ids"]))
        self._show_mode()

    def act_close_compare(self) -> None:
        self.mode = "detail"
        self._refresh_row_detail()
        self._show_mode()

    def act_export(self, folder: Optional[str] = None, ids: Optional[Sequence[int]] = None) -> bool:
        """Export: one JSON per run (the whole record) plus its predictions csv, into a folder."""
        ids = [int(i) for i in ids] if ids is not None else (self._selected_ids() or
                                                             ([self.selected] if self.selected is not None else []))
        if not ids:
            return False
        folder = self.app.ask_directory("Export the runs to a folder", answer=folder) if folder is None else folder
        if not folder:
            return False
        self._flush_notes()
        n = len(ids)
        self.submit(xj.export_job, self.app.store, ids, folder, name="Exporting %d run%s" % (n, "" if n == 1 else "s"),
                    view="export", on_done=lambda paths: self._exported(paths, folder),
                    on_error=lambda exc, t: self.status("Not exported: %s" % exc, "error"))
        return True

    def _exported(self, paths: List[str], folder: str) -> None:
        self.exported = list(paths)
        text = "Exported %d run%s to %s" % (len(paths) // 2, "" if len(paths) == 2 else "s", folder)
        self.status(text, "ok")
        self.app.toast(text, "Open folder", lambda: self.page.act_open_folder(folder), kind="ok")

    def act_delete(self, confirm: Optional[bool] = None, ids: Optional[Sequence[int]] = None) -> bool:
        """Delete: asks once, naming the runs; a run that is a registered model's version says so (the
        model keeps working, contracts 2.6)."""
        ids = [int(i) for i in ids] if ids is not None else (self._selected_ids() or
                                                             ([self.selected] if self.selected is not None else []))
        if not ids:
            return False
        runs = [r for r in (self._run(i) for i in ids) if r is not None]
        names = ", ".join("#%d %s" % (int(r["id"]), r["name"]) for r in runs)
        reg = ["#%d is %s" % (int(r["id"]), r["model"]) for r in runs if r.get("model")]
        q = "Delete %s?" % names
        if reg:
            q += " %s: a registered model's version keeps its model and keeps working; only the run's record goes." \
                 % "; ".join(reg)
        for i in ids:             # what happens to a group a run is in (E-599): asked before, said in the question
            try:
                eff = self.app.store.delete_effect(int(i))
            except Exception:  # noqa: BLE001 - a store without groups
                eff = None
            if eff is not None:
                q += " " + str(eff.words)
        self.question = q
        if not self.app.confirm("Delete runs", q, answer=confirm):
            return False
        self._flush_notes()
        self.submit(xj.delete_job, self.app.store, ids, name="Deleting runs", view="delete", on_done=self._deleted,
                    on_error=lambda exc, t: self.status("Not deleted: %s" % exc, "error"))
        return True

    def _deleted(self, done: Dict[str, Any]) -> None:
        ids = list(done["ids"])
        self.deleted = list(ids)
        if self.selected in ids:
            self.selected = None
            self._notes_for = None
        if self.mode == "compare":
            self.mode = "detail"
        self.status(" ".join(["Deleted %s." % ", ".join("#%d" % i for i in ids)] + list(done["effects"])), "ok")
        self.app.bus.publish("models", kind="changed")      # Models' Open experiment greys
        self.act_reload()

    # ------------------------------------------------------------------ load settings into Model
    def act_load_settings(self, exp_id: Optional[int] = None) -> bool:
        """Load settings into Model: the Model tab filled from the record (context, setup, pool) and
        shown; what cannot be restored is named there."""
        if exp_id is not None:
            self.act_select(exp_id)
        if self.selected is None or self.app.store is None:
            return False
        self.submit(xj.settings_job, self.app.store, self.app.ws, int(self.selected), name="Reading the settings",
                    view="settings", on_done=self._settings_in,
                    on_error=lambda exc, t: self.status("Settings not loaded: %s" % exc, "error"))
        return True

    def act_use_reference(self) -> bool:
        """D-36 (E-194), "Use the main feature alone" on the run's page: its settings go to the Model tab
        with the pool that one feature and selection None, and the Model tab runs them once the feature
        is in (it says what it did)."""
        d = self.data
        if not (d or {}).get("reference") or self.selected is None or self.app.store is None:
            return False
        f = str((d.get("reference_check") or {}).get("feature") or "")
        self.submit(xj.settings_job, self.app.store, self.app.ws, int(self.selected), name="Reading the settings",
                    view="settings", on_done=lambda s: self._settings_in(s, alone=f),
                    on_error=lambda exc, t: self.status("Settings not loaded: %s" % exc, "error"))
        return True

    def _settings_in(self, s: Dict[str, Any], alone: str = "") -> None:
        ctx = dict(s["context"])
        if ctx:
            self.app.state.set(**ctx)
        m = self.app.tab("model")
        self.app.select_tab("model")
        if alone:
            s = dict(s, pool=[alone], setup=dict(s["setup"], method="none", n_features=None), run_alone=alone)
        m.act_load_settings(s)

    # ------------------------------------------------------------------ register (D-26)
    def act_register_model(self, exp_id: Optional[int] = None, answer: Optional[Dict[str, Any]] = None) -> bool:
        """Register model...: the dialog (new model or new version of one, a note, Put in use now) for the
        selected run (or `exp_id`). `answer` (tests): the dialog's fields, then Register is pressed."""
        if exp_id is not None:
            self.act_select(exp_id)
        if self.selected is None or self.app.ws is None:
            return False
        from semlab.ui.widgets.register import open_register
        r = self._run(self.selected)
        open_register(self.app, int(self.selected), str(r["name"]), on_done=self._registered, answer=answer)
        return True

    def _registered(self, res: Dict[str, Any]) -> None:
        text = "#%d registered as %s v%d%s" % (res["exp_id"], res["name"], res["version"],
                                               " (in use)" if res["stage"] == "in_use" else "")
        self.status(text, "ok")
        self.app.toast(text, "Open Models", lambda: self.app.select_tab("models"), kind="ok")

    # ------------------------------------------------------------------ predict
    def _targets(self) -> List[Any]:
        from semlab.ui.state import SEPARATOR
        return [(v, lab) for v, lab in self.app.context_bar.options("sem_dataset") if v != SEPARATOR and v is not None]

    def act_predict(self, exp_id: Optional[int] = None) -> bool:
        """Predict with this model: the selected run's (or `exp_id`'s) final model on the Predict page."""
        if exp_id is not None:
            self.act_select(exp_id)
        if self.selected is None or self.app.store is None:
            return False
        from semlab.ui import predict_jobs as pj
        self.submit(pj.model_info, self.app.store, int(self.selected), name="Reading the model", view="model",
                    on_done=self._model_in)
        return True

    def _model_in(self, info: Dict[str, Any]) -> None:
        self.predict_empty.grid_remove()
        self.page.grid()
        self.predict_open = True
        self.detail_page = "predict"
        self.pagebar.set("predict")
        self.mode = "detail"
        self._show_mode()
        self.page.set_model(info, self._targets(), self.app.state.sem_dataset)

    def _open_alignment(self, target: Any, info: Dict[str, Any]) -> None:
        """A target without the alignment the model needs: the Alignment tab on that SEM data, the
        model's TEM dataset and care area."""
        fields = {"sem_dataset": target}
        if info.get("tem_id") is not None:
            fields["tem_dataset"] = info["tem_id"]
        if info.get("carearea") is not None:
            fields["carearea"] = info["carearea"]
        self.app.state.set(**fields)
        self.app.select_tab("alignment")

    # pass-through actions of the Predict page
    def act_set_target(self, value: Any) -> None:
        self.page.act_set_target(value)

    def act_select_wafer(self, wafer: Any) -> None:
        self.page.act_select_wafer(wafer)

    def act_set_filters(self, only_tem: Optional[bool] = None, only_unseen: Optional[bool] = None) -> None:
        self.page.act_set_filters(only_tem, only_unseen)

    def act_sort_output(self, key: Optional[str], ascending: bool = True) -> None:
        self.page.act_sort_output(key, ascending)

    def act_save_output(self, folder: Optional[str] = None, split: Optional[str] = None) -> bool:
        return self.page.act_save_output(folder, split)

    def act_cancel_save(self) -> None:
        self.page.act_cancel_save()

    def act_open_folder(self, folder: str) -> None:
        self.page.act_open_folder(folder)

    def act_open_alignment(self) -> None:
        self.page.act_open_alignment()

    # ------------------------------------------------------------------ test hook
    def test_state(self) -> Dict[str, Any]:
        base = super(Tab, self).test_state()
        built = self.built
        base.update({"experiments": [(int(r["id"]), str(r["name"])) for r in self.runs], "selected": self.selected,
                     "selection": self._selected_ids() if built else [], "filter": self.filter_text,
                     "model_column": {int(r["id"]): r.get("model", "") for r in self.all_runs},
                     "runs_shown": self._list_shown() if built else False, "mode": self.mode,
                     "detail": self.detail, "detail_page": self.detail_page, "detail_data": self.data,
                     "notes": self.notes_box.get("1.0", "end-1c") if built else "",
                     "tags": self.tags_var.get() if built else "", "saved": dict(self.saved),
                     "compare": self.cmp, "compare_page": self.compare_page, "exported": list(self.exported),
                     "deleted": list(self.deleted), "question": self.question, "drawn": dict(self.draws),
                     # W7: the Radius page drawn, and the captions (the fit's words) of the parity charts
                     "radius": dict(getattr(self, "radius_drawn", None) or {}),
                     "captions": {k: getattr(self, "caption_" + k, "") for k in ("parity", "c_parity")},
                     "predict": self.page.page_state() if self.page is not None else {}})
        return base
