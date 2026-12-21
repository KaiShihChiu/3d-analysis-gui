"""Models (ui.md 8b, decision D-26): the models the user chose to keep, with their versions, history and
the complete formula that can be copied.

The owner: "A trained model also needs a model history and a model registry, and the complete formula,
model to feature coefficients, that can be copied directly (if it is Ridge)."

Two cards (D-24). **Models** (left): one row per registered name: the version in use (else the latest),
its stage, its RMSE; Rename, Delete. **The selected version** (right), titled "cd_top  v3  in use", with
Export in its title line and five pages:
- Formula: the formula in a monospaced, selectable box that holds exactly what Copy formula puts on the
  clipboard; the style (Text, Excel, Python, Standardised); "full precision" (ticked: `digits=None`, every
  number reads back exactly; unticked: 6 significant digits); Copy with notes (the comment lines too);
  Check (the copied text applied to the training table with `evaluate_formula`, the largest difference
  from the model's own prediction). A model that is not linear greys the page with the reason.
- Coefficients: `coefficient_table` with Copy table (tab-separated, header, every number in full) and
  Save csv, beside it the bars of the standardised coefficients.
- Versions: newest first, with Put in use, Archive, Compare with previous (or the selected version with
  the one shown: `ModelRegistry.diff`), Open experiment; the RMSE of each version as a line.
- History: the append-only history of this model, or of all models; it cannot be edited.
- Predict: the Predict page of Experiments (semlab.ui.widgets.predict) with this version as the model.

Lists and tables are read in thread jobs (semlab.ui.models_jobs); copying is immediate. Copies go
through `self._to_clipboard(text)`, which tests replace (R-16: never the owner's clipboard).

test_state() keys:
    models        [{"name", "shown", "stage", "rmse", "n_versions", ...}] the Models card's rows
    selected      (name, version) or None;  title  the right card's title;  page  the page shown
    message       the empty state ("" when a model is shown)
    formula       the text in the box (= what Copy formula copies);  style;  full_precision
    formula_error the reason when the model has no formula ("" otherwise)
    check         the Check line ("" before Check);  check_result  {"max_diff", "n", ...} or None
    summary       the line under the formula
    coefficients  the coefficient rows;  versions  the versions rows (newest first)
    diff          {"lines", "coefficients", "metrics"} of the last Compare, or None
    history       the history rows shown;  history_all  whether "All models" is ticked
    predict       PredictPage.page_state()

test_action(...) names:
    reload() / select(name, version=None) / set_page(page)
    set_style(style) / set_full_precision(on) / copy_formula() / copy_with_notes() / check()
    set_per_line(on) / set_names(csv_name or None) / set_version_note(note, version=None)
More test_state() keys (W3-ui-experiments): per_line, names_as, names_choices, note (the Versions note box).
    copy_table() / save_csv(path) / put_in_use(version=None) / archive(version=None)
    compare(version=None, against=None) / open_experiment(version=None) / show_all_history(on)
    rename(new_name) / delete(confirm=None, version=None) / export(folder)
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from semlab.ui import theme
from semlab.ui import models_jobs as mj
from semlab.ui.tabs.base import TabBase
from semlab.ui.widgets.card import Card, card_gap
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.virtualtable import Column, VirtualTable

PAGES = [("formula", "Formula"), ("coefficients", "Coefficients"), ("versions", "Versions"),
         ("history", "History"), ("predict", "Predict")]
STAGE_COLORS = {"in_use": "#1b7f3b", "candidate": "#a05a00", "archived": "#6b7280"}
# from this page width (px at 100 %) the RMSE line of the versions and the coefficient bars stand beside
# their tables; below it the table has the width (1280x775)
SIDE_MIN = 760
PROJECT_NAMES = "the project"   # the features' own names; a csv the name map renamed is offered beside it


def _f(v: Any, fmt: str = "%.3g") -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if x != x else fmt % x


def _full(v: Any) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if x != x else repr(x)


def _stage_color(v: Any) -> Optional[str]:
    return STAGE_COLORS.get({"in use": "in_use"}.get(str(v), str(v)))


class Tab(TabBase):
    name = "models"
    title = "Models"

    def __init__(self, app: Any, frame: Any) -> None:
        super(Tab, self).__init__(app, frame)
        self.models = []            # type: List[Dict[str, Any]]
        self.sel_name = None        # type: Optional[str]
        self.sel_version = None     # type: Optional[int]
        self.detail = None          # type: Optional[Dict[str, Any]]
        self.formula = None         # type: Optional[Dict[str, Any]]
        self.style_value = "text"
        self.check_result = None    # type: Optional[Dict[str, Any]]
        self.check_line = ""
        self.diff = None            # type: Optional[Dict[str, Any]]
        self.history = []           # type: List[Dict[str, Any]]
        self.page = "formula"
        self.message = mj.EMPTY
        self.copied = []            # type: List[str]   what the last copies put (for the status line)
        self._drawn_predict = None  # type: Any
        self.refreshes = 0

    # ------------------------------------------------------------------ building
    def build_content(self) -> None:
        P = theme.px
        f = self.frame
        # the list keeps its own width; the selected version takes the rest (walk1 at 1280: with weights the
        # list took 450 px and the formula's buttons ran off the right edge)
        f.columnconfigure(0, weight=0, minsize=P(250))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        g = card_gap()
        self.cards = {}             # type: Dict[str, Card]
        lc = self.cards["list"] = Card(f, "Models")
        lc.grid(row=0, column=0, sticky="nsew", padx=(0, g))
        # a fixed width: the table and its filter asked for 490 px at 1280 and cut the versions' columns
        lc.configure(width=P(300), height=P(200))
        lc.grid_propagate(False)
        self.rename_btn = lc.add_action("Rename", lambda: self.act_rename())
        self.delete_btn = lc.add_action("Delete", lambda: self.act_delete())
        lc.body.columnconfigure(0, weight=1)
        lc.body.rowconfigure(0, weight=1)
        # the four columns end inside the card's 300 px with the scroll bar (walk5: the last header read "RMSI")
        cols = [Column("name", "Name", width=P(92)), Column("v", "Ver.", width=P(46)),
                Column("stage", "Stage", width=P(68), color=_stage_color),
                Column("rmse", "RMSE", width=P(50), anchor="e")]
        self.list_table = VirtualTable(lc.body, cols, jobs=self.app.jobs, show_filter=True, selectmode="browse",
                                       on_select=self._list_clicked, empty_text="No model yet", job_name="Models")
        self.list_table.grid(row=0, column=0, sticky="nsew")
        self.list_note = ttk.Label(lc.body, text="", style="Muted.TLabel", justify="left")
        self.list_note.grid(row=1, column=0, sticky="ew", pady=(P(4), 0))
        self.list_note.bind("<Configure>", lambda e: self.list_note.configure(wraplength=max(80, e.width - 4)))
        dc = self.cards["detail"] = Card(f, "")
        dc.grid(row=0, column=1, sticky="nsew")
        self.export_btn = dc.add_action("Export...", lambda: self.act_export())
        b = dc.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(1, weight=1)
        self.pagebar = Segmented(b, PAGES, value="formula", on_change=lambda v: self.act_set_page(v))
        self.pagebar.grid(row=0, column=0, sticky="w", pady=(0, P(6)))
        self.empty_label = ttk.Label(b, text=mj.EMPTY, style="Muted.TLabel", justify="left")
        self.empty_label.grid(row=1, column=0, sticky="nw")
        self.pages = {}             # type: Dict[str, Any]
        for key, _ in PAGES:
            fr = ttk.Frame(b)
            fr.grid(row=1, column=0, sticky="nsew")
            fr.grid_remove()
            self.pages[key] = fr
        self._build_formula(self.pages["formula"])
        self._build_coefficients(self.pages["coefficients"])
        self._build_versions(self.pages["versions"])
        self._build_history(self.pages["history"])
        self._build_predict(self.pages["predict"])
        self.subscribe("models", lambda **kw: self.act_reload())
        self.subscribe("experiments", lambda **kw: self.act_reload())
        self.subscribe("project", lambda **kw: self.act_reload())
        self.app.when_ready(self.act_reload)
        self._show_page()

    def _build_formula(self, p: Any) -> None:
        P = theme.px
        p.columnconfigure(0, weight=1)
        p.rowconfigure(1, weight=1)
        bar = ttk.Frame(p)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, P(4)))
        self.style_seg = Segmented(bar, mj.STYLE_LABELS, value="text", on_change=lambda v: self.act_set_style(v))
        self.style_seg.grid(row=0, column=0, sticky="w")
        self.full_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="full precision", variable=self.full_var,
                        command=lambda: self.act_set_full_precision(self.full_var.get())).grid(
            row=0, column=1, sticky="w", padx=(P(10), 0))
        # one line is the default: it is what pastes into one cell (W3-ui-experiments)
        self.per_line_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="one term per line", variable=self.per_line_var,
                        command=lambda: self.act_set_per_line(self.per_line_var.get())).grid(
            row=0, column=2, sticky="w", padx=(P(10), 0))
        # the copy buttons on their own line: beside the styles they ran off the right edge at 1280x775
        btns = ttk.Frame(bar)
        btns.grid(row=1, column=0, columnspan=3, sticky="w", pady=(P(4), 0))
        # ui.md 8b: "Names as in [csv]": the features under a csv's own column names (the name map)
        ttk.Label(btns, text="Names as in").grid(row=0, column=3, padx=(P(12), P(4)))
        self.names_var = tk.StringVar(value=PROJECT_NAMES)
        self.names_combo = ttk.Combobox(btns, textvariable=self.names_var, state="readonly", width=22,
                                        values=[PROJECT_NAMES])
        self.names_combo.grid(row=0, column=4)
        self.names_combo.bind("<<ComboboxSelected>>", lambda e: self.act_set_names(self.names_var.get()))
        self.csv_names = []         # type: List[Dict[str, Any]]
        self.copy_btn = ttk.Button(btns, text="Copy formula", style="Accent.TButton", width=-4,
                                   command=lambda: self.act_copy_formula())
        self.copy_btn.grid(row=0, column=0)
        self.copy_notes_btn = ttk.Button(btns, text="Copy with notes", width=-4,
                                         command=lambda: self.act_copy_with_notes())
        self.copy_notes_btn.grid(row=0, column=1, padx=(P(4), 0))
        self.check_btn = ttk.Button(btns, text="Check", width=-4, command=lambda: self.act_check())
        self.check_btn.grid(row=0, column=2, padx=(P(4), 0))
        box = ttk.Frame(p)
        box.grid(row=1, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        c = theme.COLORS
        # monospaced and selectable; Ctrl+C copies the selection (a disabled Text still selects and copies)
        # Consolas (TkFixedFont's Courier New cut the underscores of GLR_FSW_L0 at 125 %: walk3)
        self.text = tk.Text(box, height=6, wrap="none", font=("Consolas", 10), borderwidth=0, relief="flat",
                            spacing1=theme.px(1), spacing3=theme.px(1),
                            highlightthickness=1, highlightbackground=c["border"], highlightcolor=c["border"],
                            background=c["panel"], foreground=c["text"], selectbackground=c["select"],
                            selectforeground=c["select_text"], padx=P(6), pady=P(4))
        self.text.grid(row=0, column=0, sticky="nsew")
        xs = ttk.Scrollbar(box, orient="horizontal", command=self.text.xview)
        xs.grid(row=1, column=0, sticky="ew")
        ys = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        ys.grid(row=0, column=1, sticky="ns")
        self.text.configure(xscrollcommand=xs.set, yscrollcommand=ys.set, state="disabled")
        self.check_label = ttk.Label(p, text="", justify="left")
        self.check_label.grid(row=2, column=0, sticky="ew", pady=(P(4), 0))
        self.check_label.grid_remove()
        self.summary_label = ttk.Label(p, text="", style="Muted.TLabel", justify="left")
        self.summary_label.grid(row=3, column=0, sticky="ew", pady=(P(4), 0))
        for lab in (self.check_label, self.summary_label):
            lab.bind("<Configure>", lambda e, w=lab: w.configure(wraplength=max(80, e.width - 4)))

    def _build_coefficients(self, p: Any) -> None:
        P = theme.px
        p.columnconfigure(0, weight=3)
        p.columnconfigure(1, weight=2)
        p.rowconfigure(1, weight=1)
        bar = ttk.Frame(p)
        bar.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, P(4)))
        ttk.Button(bar, text="Copy table", width=-4, command=lambda: self.act_copy_table()).grid(row=0, column=0)
        ttk.Button(bar, text="Save csv...", width=-4, command=lambda: self.act_save_csv()).grid(
            row=0, column=1, padx=(P(4), 0))
        cols = [Column("feature", "Feature", width=P(150)), Column("coef", "Coefficient", width=P(96), anchor="e", fmt=_f),
                Column("std", "Standardised", width=P(90), anchor="e", fmt=_f),
                Column("impute", "Missing ->", width=P(76), anchor="e", fmt=_f),
                Column("min", "Trained min", width=P(80), anchor="e", fmt=_f),
                Column("max", "Trained max", width=P(80), anchor="e", fmt=_f)]
        self.coef_table = VirtualTable(p, cols, jobs=self.app.jobs, show_filter=False, selectmode="extended",
                                       empty_text="No coefficient", job_name="Coefficients")
        self.coef_table.grid(row=1, column=0, sticky="nsew")
        self.coef_host = ttk.Frame(p, width=P(240), height=P(120))
        self.coef_host.grid(row=1, column=1, sticky="nsew", padx=(P(8), 0))
        self.coef_host.grid_propagate(False)
        self.coef_chart = None      # type: Any
        p.bind("<Configure>", lambda e: self._fit_side(self.coef_host, e.width), add="+")

    def _build_versions(self, p: Any) -> None:
        P = theme.px
        p.columnconfigure(0, weight=3)
        p.columnconfigure(1, weight=2)
        p.rowconfigure(1, weight=1)
        p.rowconfigure(3, weight=1)
        bar = ttk.Frame(p)
        bar.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, P(4)))
        for i, (text, fn) in enumerate((("Put in use", lambda: self.act_put_in_use()),
                                        ("Archive", lambda: self.act_archive()),
                                        ("Compare with previous", lambda: self.act_compare()),
                                        ("Open experiment", lambda: self.act_open_experiment()))):
            btn = ttk.Button(bar, text=text, width=-4, command=fn)
            btn.grid(row=0, column=i, padx=(0 if i == 0 else P(4), 0))
            if text == "Open experiment":
                self.open_exp_btn = btn
            if text == "Compare with previous":
                self.compare_btn = btn
        # the selected version's note, edited here (ModelRegistry.update writes it to the history)
        nb = ttk.Frame(bar)
        nb.grid(row=1, column=0, columnspan=4, sticky="w", pady=(P(4), 0))
        self.note_title = ttk.Label(nb, text="Note:")
        self.note_title.grid(row=0, column=0, padx=(0, P(4)))
        self.note_var = tk.StringVar(value="")
        self.note_entry = ttk.Entry(nb, textvariable=self.note_var, width=44)
        self.note_entry.grid(row=0, column=1)
        self.note_entry.bind("<Return>", lambda e: self.act_set_version_note(self.note_var.get()))
        ttk.Button(nb, text="Save note", width=-4, command=lambda: self.act_set_version_note(self.note_var.get())).grid(
            row=0, column=2, padx=(P(4), 0))
        cols = [Column("v", "Version", width=P(54), anchor="e"), Column("stage", "Stage", width=P(70), color=_stage_color),
                Column("date", "Date", width=P(120)), Column("level", "Level", width=P(40)),
                Column("scheme", "Validation", width=P(66)), Column("k", "Feat.", width=P(40), anchor="e"),
                Column("w", "Wafers", width=P(50), anchor="e"), Column("d", "Dies", width=P(40), anchor="e"),
                Column("r2", "R2", width=P(50), anchor="e", fmt=_f), Column("rmse", "RMSE", width=P(54), anchor="e", fmt=_f),
                Column("note", "Note", width=P(160))]
        self.ver_table = VirtualTable(p, cols, jobs=self.app.jobs, show_filter=False, selectmode="extended",
                                      on_select=self._ver_clicked, empty_text="No version", job_name="Versions")
        self.ver_table.grid(row=1, column=0, sticky="nsew")
        self.ver_host = ttk.Frame(p, width=P(240), height=P(110))
        self.ver_host.grid(row=1, column=1, sticky="nsew", padx=(P(8), 0))
        self.ver_host.grid_propagate(False)
        self.ver_chart = None       # type: Any
        self.diff_label = ttk.Label(p, text="", justify="left", style="Muted.TLabel")
        self.diff_label.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(P(6), 0))
        self.diff_label.bind("<Configure>", lambda e: self.diff_label.configure(wraplength=max(80, e.width - 4)))
        dcols = [Column("what", "Coefficient / metric", width=P(150)), Column("before", "Before", width=P(96), anchor="e"),
                 Column("after", "After", width=P(96), anchor="e"), Column("change", "Change", width=P(96), anchor="e")]
        self.diff_table = VirtualTable(p, dcols, jobs=self.app.jobs, show_filter=False, selectmode="extended",
                                       empty_text="Select a version and Compare with previous; select two to compare them",
                                       job_name="Compare")
        self.diff_table.grid(row=3, column=0, columnspan=2, sticky="nsew")
        p.bind("<Configure>", lambda e: self._fit_side(self.ver_host, e.width), add="+")

    def _build_history(self, p: Any) -> None:
        P = theme.px
        p.columnconfigure(0, weight=1)
        p.rowconfigure(1, weight=1)
        self.all_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(p, text="All models (deleted ones too)", variable=self.all_var,
                        command=lambda: self.act_show_all_history(self.all_var.get())).grid(
            row=0, column=0, sticky="w", pady=(0, P(4)))
        cols = [Column("at", "When", width=P(130)), Column("name", "Model", width=P(110)),
                Column("v", "Version", width=P(54), anchor="e"), Column("event", "Event", width=P(90)),
                Column("detail", "Detail", width=P(320))]
        self.hist_table = VirtualTable(p, cols, jobs=self.app.jobs, show_filter=True, selectmode="extended",
                                       empty_text="No history", job_name="History")
        self.hist_table.grid(row=1, column=0, sticky="nsew")

    def _build_predict(self, p: Any) -> None:
        from semlab.ui.widgets.predict import PredictPage
        p.columnconfigure(0, weight=1)
        p.rowconfigure(0, weight=1)
        self.predict_page = PredictPage(p, self.app, key=self.key("predict"), on_open_alignment=self._open_alignment)
        self.predict_page.grid(row=0, column=0, sticky="nsew")

    def _fit_side(self, host: Any, width: int) -> None:
        """The chart beside a table only when the page is wide enough (1280: the table keeps the width)."""
        wide = width >= theme.px(SIDE_MIN)
        if wide != bool(host.winfo_manager()):
            if wide:
                host.grid()
            else:
                host.grid_remove()
            # without the chart the table takes its column too (walk1 of W3-ui-experiments: at 1280 the
            # versions table stood in 60 % of the page beside an empty column)
            table = self.coef_table if host is self.coef_host else self.ver_table
            table.grid_configure(columnspan=1 if wide else 2)

    # ------------------------------------------------------------------ the list
    def refresh(self, changed: Any) -> None:
        self.refreshes += 1
        if "*" in changed:
            self.act_reload()

    def act_reload(self) -> None:
        if self.app.ws is None:
            return
        self.submit(mj.list_models, self.app.ws, name="Reading the models", view="list", on_done=self._listed)

    def _listed(self, rows: List[Dict[str, Any]]) -> None:
        self.models = rows
        self.list_table.set_rows([[r["name"], "v%d" % r["shown"], mj.STAGE_WORDS.get(r["stage"], r["stage"]),
                                   _f(r["rmse"])] for r in rows])
        self.list_table.fit_columns(sample=1000, grow_only=True)       # W15 H: as wide as the longest name; the bar scrolls
        names = [r["name"] for r in rows]
        if self.sel_name in names:
            self.list_table.select([names.index(self.sel_name)])
            self._read(self.sel_name, self.sel_version if self._has_version(self.sel_version) else None)
        elif rows:
            self.act_select(rows[0]["name"])
        else:
            self._show_empty(mj.EMPTY)
        n = len(rows)
        self.list_note.configure(text="%d model%s; Register model in Experiments adds one." % (n, "" if n == 1 else "s")
                                 if rows else "")

    def _has_version(self, version: Optional[int]) -> bool:
        if version is None or self.detail is None:
            return False
        return any(v["version"] == version for v in self.detail.get("versions", []))

    def _list_clicked(self) -> None:
        cur = self.list_table.current()
        if cur is not None and cur < len(self.models) and self.models[cur]["name"] != self.sel_name:
            self.act_select(self.models[cur]["name"])

    def act_select(self, name: str, version: Optional[int] = None) -> None:
        names = [r["name"] for r in self.models]
        if name not in names:
            raise KeyError("no registered model %r" % name)
        if name != self.sel_name:
            self.diff = None
            self.check_result, self.check_line = None, ""
        self.sel_name = name            # before select(): its on_select comes back here otherwise
        self.list_table.select([names.index(name)])
        self._read(name, version)

    def _read(self, name: str, version: Optional[int]) -> None:
        self.submit(mj.read_model, self.app.ws, name, version, name="Reading the model", view="read",
                    on_done=self._model_in, on_error=lambda exc, t: self._show_empty("Cannot read %s: %s" % (name, exc)))

    def _show_empty(self, text: str) -> None:
        self.message = text
        self.detail = None
        self.formula = None
        self.sel_version = None
        self.cards["detail"].set_title("")
        self.empty_label.configure(text=text)
        self.empty_label.grid()
        self.pagebar.grid_remove()
        for fr in self.pages.values():
            fr.grid_remove()
        self.export_btn.state(["disabled"])
        for b in (self.rename_btn, self.delete_btn):
            b.state(["disabled"])

    def _model_in(self, d: Dict[str, Any]) -> None:
        if d["version"] != self.sel_version:
            self.check_result, self.check_line = None, ""
        self.detail = d
        self.sel_version = d["version"]
        self.message = ""
        self.empty_label.grid_remove()
        self.pagebar.grid()
        self.export_btn.state(["!disabled"])
        for b in (self.rename_btn, self.delete_btn):
            b.state(["!disabled"])
        self.cards["detail"].set_title(self._title())
        self.summary_label.configure(text=d["summary"])
        self.coef_table.set_rows([[r[0], r[1], r[2], r[3], r[4], r[5]] for r in d["coefficients"]])
        self.coef_table.fit_per_set()       # D-55: the build's widths, never from the rows
        self.ver_table.set_rows([[v["version"], mj.STAGE_WORDS.get(v["stage"], v["stage"]), v["created_at"].replace("T", " ")[:16],
                                  v["level"], v["scheme"], v["n_features"], v["n_wafers"], v["n_dies"], v["r2"], v["rmse"],
                                  v["note"]] for v in d["versions"]])
        self.ver_table.fit_per_set()
        ids = [v["version"] for v in d["versions"]]
        if self.sel_version in ids:
            self.ver_table.select([ids.index(self.sel_version)])
        self._fill_check()
        self._draw_charts()
        self._read_formula()
        self._read_csv_names()
        self._read_history()
        self._fill_note()
        self._show_page()

    def _title(self) -> str:
        d = self.detail
        if d is None:
            return ""
        return "%s  v%d  %s" % (d["name"], d["version"], mj.STAGE_WORDS.get(d["stage"], d["stage"]))

    def _draw_charts(self) -> None:
        d = self.detail
        if d is None:
            return
        from semlab.plot import BarChart, LineChart, LineSeries
        if self.coef_chart is None:
            self.coef_chart = BarChart(self.coef_host)
            self.coef_chart.place(relwidth=1.0, relheight=1.0)
            self.ver_chart = LineChart(self.ver_host)
            self.ver_chart.place(relwidth=1.0, relheight=1.0)
        rows = d["coefficients"]
        self.coef_chart.set_title("Standardised coefficients")
        self.coef_chart.set_data([r[0] for r in rows], [r[2] for r in rows],
                                 colors=[theme.COLORS["accent"] if (r[2] == r[2] and r[2] >= 0) else "#c2410c"
                                         for r in rows])
        vs = list(reversed(d["versions"]))          # oldest first along x
        self.ver_chart.set_title("RMSE of each version")
        self.ver_chart.set_series([LineSeries("RMSE", [v["rmse"] for v in vs], x=[v["version"] for v in vs],
                                              emphasis=True)])

    # ------------------------------------------------------------------ pages
    def act_set_page(self, page: str) -> None:
        if page not in self.pages:
            raise KeyError(page)
        self.page = page
        self.pagebar.set(page)
        self._show_page()

    def _show_page(self) -> None:
        if self.detail is None:
            return
        for k, fr in self.pages.items():
            if k == self.page:
                fr.grid()
            else:
                fr.grid_remove()
        if self.page == "predict":
            self._open_predict()

    def _open_predict(self) -> None:
        """The Predict page with this version as the model (read when the page is first shown for it)."""
        d = self.detail
        if d is None:
            return
        key = (d["name"], d["version"])
        if self._drawn_predict == key:
            return
        self._drawn_predict = key
        self.submit(mj.version_model_info, self.app.ws, d["name"], d["version"], name="Reading the model",
                    view="predict_model", on_done=self._predict_model_in)

    def relabel(self) -> None:
        """D-49: the Predict page's targets, wafers and csv named again; nothing is predicted again."""
        page = getattr(self, "predict_page", None)
        if page is not None:
            from semlab.ui.state import SEPARATOR
            page.relabel([(v, lab) for v, lab in self.app.context_bar.options("sem_dataset")
                          if v != SEPARATOR and v is not None])

    def _predict_model_in(self, info: Dict[str, Any]) -> None:
        from semlab.ui.state import SEPARATOR
        targets = [(v, lab) for v, lab in self.app.context_bar.options("sem_dataset") if v != SEPARATOR and v is not None]
        self.predict_page.set_model(info, targets, self.app.state.sem_dataset)

    def _open_alignment(self, target: Any, info: Dict[str, Any]) -> None:
        fields = {"sem_dataset": target}
        if info.get("tem_id") is not None:
            fields["tem_dataset"] = info["tem_id"]
        if info.get("carearea") is not None:
            fields["carearea"] = info["carearea"]
        self.app.state.set(**fields)
        self.app.select_tab("alignment")

    # ------------------------------------------------------------------ formula
    def _digits(self) -> Optional[int]:
        return None if self.full_var.get() else 6

    def _read_formula(self) -> None:
        d = self.detail
        if d is None:
            return
        self.submit(mj.formula_job, self.app.ws, d["name"], d["version"], self.style_value, self._digits(),
                    bool(self.per_line_var.get()), self._names(),
                    name="Writing the formula", view="formula", on_done=self._formula_in)

    def _names(self) -> Optional[Dict[str, str]]:
        hit = next((c for c in self.csv_names if c["name"] == self.names_var.get()), None)
        return dict(hit["names"]) if hit else None

    def _read_csv_names(self) -> None:
        d = self.detail
        if d is None or self.app.ws is None:
            return
        self.submit(mj.csv_names_job, self.app.ws, list(d["features"]), name="Reading the csv names",
                    view="csv_names", on_done=self._csv_names_in)

    def _csv_names_in(self, rows: List[Dict[str, Any]]) -> None:
        self.csv_names = rows
        values = [PROJECT_NAMES] + [r["name"] for r in rows]
        self.names_combo.configure(values=values, state="readonly" if rows else "disabled")
        if self.names_var.get() not in values:
            self.names_var.set(PROJECT_NAMES)
            self._read_formula()

    def act_set_per_line(self, on: bool) -> None:
        """one term per line (ticked) or one line (the default); the box and the copy change together."""
        self.per_line_var.set(bool(on))
        self._read_formula()

    def act_set_names(self, csv_name: Optional[str]) -> bool:
        """Names as in [csv]: the formula with that csv's own column names (None: the project's)."""
        value = PROJECT_NAMES if csv_name in (None, "", PROJECT_NAMES) else str(csv_name)
        if value != PROJECT_NAMES and value not in [c["name"] for c in self.csv_names]:
            return False
        self.names_var.set(value)
        self._read_formula()
        return True

    def _formula_in(self, fm: Dict[str, Any]) -> None:
        self.formula = fm
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", fm["plain"] if not fm["error"] else fm["error"])
        t.configure(state="disabled", foreground=theme.COLORS["muted"] if fm["error"] else theme.COLORS["text"])
        lines = max(2, min(14, (fm["plain"] or fm["error"]).count("\n") + 2))
        t.configure(height=lines)
        state = ["disabled"] if fm["error"] else ["!disabled"]
        for b in (self.copy_btn, self.copy_notes_btn, self.check_btn):
            b.state(state)

    def act_set_style(self, style: str) -> None:
        if style not in [k for k, _ in mj.STYLE_LABELS]:
            raise KeyError(style)
        self.style_value = style
        self.style_seg.set(style)
        self._read_formula()

    def act_set_full_precision(self, on: bool) -> None:
        self.full_var.set(bool(on))
        self._read_formula()

    def _to_clipboard(self, text: str) -> None:
        """The one place this tab writes the system clipboard; tests replace it (R-16)."""
        from semlab.ui.widgets.jobs import to_clipboard
        to_clipboard(self.frame, text)

    def act_copy_formula(self) -> bool:
        fm = self.formula
        if not fm or fm["error"]:
            return False
        self._copy(fm["plain"], "Formula copied (%s, %s)" % (dict(mj.STYLE_LABELS)[fm["style"]],
                                                             "full precision" if fm["digits"] is None else "6 digits"))
        return True

    def act_copy_with_notes(self) -> bool:
        fm = self.formula
        if not fm or fm["error"]:
            return False
        self._copy(fm["full"], "Formula copied with its notes")
        return True

    def _copy(self, text: str, what: str) -> None:
        self._to_clipboard(text)
        self.copied.append(text)
        self.status(what, "ok")

    def act_check(self) -> bool:
        """Check: what Copy formula copies, applied to the training table (a thread job)."""
        d, fm = self.detail, self.formula
        if d is None or not fm or fm["error"]:
            return False
        if fm["style"] == "excel":
            # evaluate_formula reads the structured references too; nothing to change
            pass
        self.check_line = "Check: applying the formula to the training table..."
        self._fill_check()
        self.submit(mj.check_job, self.app.ws, self.app.tables, self.app.tem_cache, d["name"], d["version"],
                    fm["plain"], name="Checking the formula", view="check", on_done=self._checked,
                    on_error=lambda exc, t: self._checked({"error": str(exc), "n": 0}))
        return True

    def _checked(self, c: Dict[str, Any]) -> None:
        self.check_result = c
        self.check_line = mj.check_text(c)
        self._fill_check()

    def _fill_check(self) -> None:
        if self.check_line:
            ok = self.check_result is not None and not self.check_result.get("error") and \
                self.check_result.get("max_diff", 1.0) <= 1e-9
            self.check_label.configure(text=self.check_line,
                                       foreground=theme.COLORS["ok"] if ok else theme.COLORS["text"])
            self.check_label.grid()
        else:
            self.check_label.configure(text="")
            self.check_label.grid_remove()

    # ------------------------------------------------------------------ coefficients
    def act_copy_table(self) -> bool:
        d = self.detail
        if d is None:
            return False
        self._copy(mj.coefficients_tsv(d["coefficients"]), "Coefficient table copied (tab-separated, with the header)")
        return True

    def act_save_csv(self, path: Optional[str] = None) -> bool:
        d = self.detail
        if d is None:
            return False
        if path is None:
            if self.app.test_mode or getattr(self.app, "offscreen", False):
                return False
            from tkinter import filedialog
            path = filedialog.asksaveasfilename(parent=self.app.root, title="Save the coefficients",
                                                defaultextension=".csv", initialfile="%s_v%d_coefficients.csv"
                                                % (d["name"], d["version"]), filetypes=[("csv", "*.csv")])
            if not path:
                return False
        self.submit(mj.coefficients_csv_job, self.app.ws, d["name"], d["version"], path, name="Saving the coefficients",
                    view="save_csv", on_done=lambda p: self.status("Saved %s" % p, "ok"),
                    on_error=lambda exc, t: self.status("Not saved: %s" % exc, "error"))
        return True

    # ------------------------------------------------------------------ versions
    def _ver_clicked(self) -> None:
        cur = self.ver_table.current()
        d = self.detail
        if d is None or cur is None or cur >= len(d["versions"]):
            return
        v = d["versions"][cur]["version"]
        if v != self.sel_version and len(self.ver_table.selection()) <= 1:
            self._read(d["name"], v)

    def _version(self, version: Optional[int]) -> Optional[int]:
        return int(version) if version is not None else self.sel_version

    def act_put_in_use(self, version: Optional[int] = None) -> bool:
        d = self.detail
        v = self._version(version)
        if d is None or v is None:
            return False
        prev = next((x["version"] for x in d["versions"] if x["stage"] == "in_use" and x["version"] != v), None)
        say = "%s v%d is in use%s" % (d["name"], v, (" (v%d is archived)" % prev) if prev is not None else "")
        self.sel_version = v            # the card shows the version just put in use
        self._change(mj.stage_job, d["name"], v, "in_use", say=say)
        return True

    def act_archive(self, version: Optional[int] = None) -> bool:
        d = self.detail
        v = self._version(version)
        if d is None or v is None:
            return False
        self._change(mj.stage_job, d["name"], v, "archived", say="%s v%d archived" % (d["name"], v))
        return True

    def _fill_note(self) -> None:
        d = self.detail
        if d is None:
            return
        v = next((x for x in d["versions"] if x["version"] == self.sel_version), None)
        self.note_title.configure(text="Note of v%d:" % self.sel_version if v else "Note:")
        self.note_var.set(v["note"] if v else "")

    def act_set_version_note(self, note: str, version: Optional[int] = None) -> bool:
        """The note of the selected version (or `version`), stored and written to the history."""
        d = self.detail
        v = self._version(version)
        if d is None or v is None:
            return False
        old = next((x["note"] for x in d["versions"] if x["version"] == v), None)
        if old is not None and str(note) == old:
            return False
        self._change(mj.note_job, d["name"], v, str(note), say="%s v%d: note saved" % (d["name"], v))
        return True

    def _change(self, fn: Any, *args: Any, say: str) -> None:
        self.submit(fn, self.app.ws, *args, name="Changing the model", view="change",
                    on_done=lambda r: (self.status(say, "ok"), self.app.bus.publish("models", kind="changed")),
                    on_error=lambda exc, t: self.status("Not changed: %s" % exc, "error"))

    def act_compare(self, version: Optional[int] = None, against: Optional[int] = None) -> bool:
        """Compare with previous; with two versions selected in the table, those two."""
        d = self.detail
        if d is None:
            return False
        if version is None and against is None:
            sel = sorted(d["versions"][i]["version"] for i in self.ver_table.selection() if i < len(d["versions"]))
            if len(sel) >= 2:
                against, version = sel[0], sel[-1]
        v = self._version(version)
        if v is None:
            return False
        self.submit(mj.diff_job, self.app.ws, d["name"], v, against, name="Comparing versions", view="diff",
                    on_done=self._diff_in,
                    on_error=lambda exc, t: (self.diff_label.configure(text=str(exc)), self.diff_table.set_rows([])))
        return True

    def _diff_in(self, df: Dict[str, Any]) -> None:
        self.diff = df
        self.diff_label.configure(text="\n".join(df["lines"]))
        rows = [[f, _full(b), _full(a), _full(c)] for f, b, a, c in df["coefficients"]]
        rows += [[m, _f(b, "%.4g"), _f(a, "%.4g"), _f(a - b, "%+.3g") if a == a and b == b else ""]
                 for m, b, a in df["metrics"]]
        self.diff_table.set_rows(rows)
        self.diff_table.fit_per_set()

    def act_open_experiment(self, version: Optional[int] = None) -> bool:
        """Open experiment: the run the version came from, in Experiments (greyed when it was deleted)."""
        d = self.detail
        v = self._version(version)
        if d is None or v is None:
            return False
        exp = next((x["experiment_id"] for x in d["versions"] if x["version"] == v), None)
        if exp is None:
            self.status("%s v%d: its experiment was deleted; the version keeps its model" % (d["name"], v), "warn")
            return False
        e = self.app.tab("experiments")
        self.app.select_tab("experiments")
        try:
            e.act_select(int(exp))
        except KeyError:
            e.act_reload()
        return True

    # ------------------------------------------------------------------ history
    def _read_history(self) -> None:
        name = None if self.all_var.get() else (self.detail or {}).get("name")
        if self.app.ws is None:
            return
        self.submit(mj.history_job, self.app.ws, name, name="Reading the history", view="history",
                    on_done=self._history_in)

    def _history_in(self, rows: List[Dict[str, Any]]) -> None:
        self.history = rows
        self.hist_table.set_rows([[r["at"].replace("T", " "), r["name"], "" if r["version"] is None else r["version"],
                                   r["event"], r["detail"]] for r in rows])
        self.hist_table.fit_per_set()

    def act_show_all_history(self, on: bool) -> None:
        self.all_var.set(bool(on))
        self._read_history()

    # ------------------------------------------------------------------ the list's actions
    def act_rename(self, new_name: Optional[str] = None) -> bool:
        name = self.sel_name
        if name is None:
            return False
        new = self.app.ask_string("Rename model", "New name of %s:" % name, name, answer=new_name)
        if not new or new.strip() == name:
            return False
        self.sel_name = new.strip()
        self._change(mj.rename_job, name, new.strip(), say="%s renamed %s" % (name, new.strip()))
        return True

    def act_delete(self, confirm: Optional[bool] = None, version: Optional[int] = None) -> bool:
        """Delete the model (or one version); asks once, naming the versions, a version in use as such."""
        d = self.detail
        if d is None:
            return False
        vs = [x for x in d["versions"] if version is None or x["version"] == int(version)]
        words = ", ".join("v%d%s" % (x["version"], " (in use)" if x["stage"] == "in_use" else "") for x in vs)
        what = ("%s %s" % (d["name"], words)) if version is not None else ("%s and its versions %s" % (d["name"], words))
        if not self.app.confirm("Delete model", "Delete %s? Its history is kept." % what, answer=confirm):
            return False
        if version is None:
            self.sel_name, self.sel_version = None, None
        self._change(mj.delete_job, d["name"], None if version is None else int(version), say="Deleted %s" % what)
        return True

    def act_export(self, folder: Optional[str] = None) -> bool:
        """Export: a folder with model.json, formula.txt (and the Excel and Python forms), coefficients.csv."""
        d = self.detail
        if d is None:
            return False
        folder = self.app.ask_directory("Export the model to a folder", answer=folder) if folder is None else folder
        if not folder:
            return False
        self.submit(mj.export_job, self.app.ws, d["name"], d["version"], folder, name="Exporting the model",
                    view="export", on_done=lambda paths: (self.status("Exported %s v%d: %d files in %s" % (
                        d["name"], d["version"], len(paths), folder), "ok"), self._read_history()),
                    on_error=lambda exc, t: self.status("Not exported: %s" % exc, "error"))
        return True

    # ------------------------------------------------------------------ test hook
    def test_state(self) -> Dict[str, Any]:
        base = super(Tab, self).test_state()
        d = self.detail
        fm = self.formula or {}
        base.update({
            "models": [dict(m) for m in self.models], "message": self.message,
            "selected": (d["name"], d["version"]) if d else None, "title": self._title(), "page": self.page,
            "formula": self.text.get("1.0", "end-1c") if (fm and not fm.get("error")) else "",
            "style": self.style_value, "full_precision": bool(self.full_var.get()),
            "per_line": bool(self.per_line_var.get()), "names_as": self.names_var.get(),
            "names_choices": [PROJECT_NAMES] + [c["name"] for c in self.csv_names], "note": self.note_var.get(),
            "formula_error": fm.get("error", ""), "check": self.check_line, "check_result": self.check_result,
            "summary": d["summary"] if d else "", "coefficients": list(d["coefficients"]) if d else [],
            "versions": list(d["versions"]) if d else [], "diff": self.diff, "history": list(self.history),
            "history_all": bool(self.all_var.get()),
            "predict": self.predict_page.page_state() if self.predict_page is not None else {}})
        return base
