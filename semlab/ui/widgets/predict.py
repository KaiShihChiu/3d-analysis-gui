"""PredictPage: a trained model applied to SEM data of the project (ui.md 8 "Predict", D-12, D-25, D-28).

One reusable page: Experiments opens it for a run, the Models tab will open it for a registered
version. It takes the model's description (`semlab.ui.predict_jobs.model_info`: the FinalModel as a
dict, its level, name, care area and TEM dataset) and shows

    Target [SEM data v]  care area (the model's)  [Predict]  progress
    the refusal or the notes (with "Open Alignment" when an alignment is missing)
    the score line split by SEEN ("unseen wafers with TEM: RMSE ..; training dies: .. (not validation)")
    [Wafers | Files | Output]
      Wafers: the wafer list (wafer, trained (3 of 50 dies) | unseen, dies, outside the trained range,
              RMSE) left of the map of the selected wafer (training dies ringed)
      Files:  one line per csv: rows, dies, dies with TEM, the range of the prediction, RMSE against
              TEM where the csv has TEM (W3-ui-predict-per-csv); a click shows that csv's rows in Output
      Output: one csv's inference output in a VirtualTable (csv [v]; the file's own columns, then the
              added ones, tinted), "only dies with TEM", "only unseen wafers", Save output... (one file
              per csv | one file), a progress bar per file and Cancel, the summary line

What the page holds is bounded by one csv, whatever the number of csv predicted: the prediction keeps
each csv's output in a file of the page's keep folder (`predict_jobs.predict_job`), the page reads the
csv shown back on demand (`member_rows_job`), and Save output writes the kept files one by one. The keep
folder goes when the page does (or a newer prediction replaces it).

Every computation is a thread job (semlab.ui.predict_jobs) keyed by the page; the table reads its rows
from the frame's column arrays (`FrameRows`), so 240,000 rows scroll without strings made in advance.
"""
import os
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui import predict_jobs as pj
from semlab.ui.project import carearea_text, csv_label, name_tip, own_csv_name, wafer_label, wafer_tip, xy_label
from semlab.ui.words import count
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.titletip import set_title, title_tip
from semlab.ui.widgets.virtualtable import Column, VirtualTable

ADDED_TINT = "#1d4ed8"       # the text of the columns the program added (D-28: told from the file's own)
AMBER = "#b54708"
PAGES = [("wafers", "Wafers"), ("files", "Files"), ("output", "Output")]
# W7-ui-fit-and-radius: the Wafers page's chart; "Radius" follows the wafer picked in the list
VIEWS = [("map", "Map"), ("radius", "Radius"), ("radius_all", "Radius, all wafers")]
SPLITS = [("source", "one file per csv"), ("one", "one file")]


class _FlowLabel(ttk.Label):
    """A label on a line that flows to two lines (`_flow_bar`, `_flow_output`): a new text asks the line
    to flow again (a frame squeezed by grid sends no <Configure> when its words grow, walk7 c2)."""

    def __init__(self, master: Any, on_text: Any, **kw: Any) -> None:
        super().__init__(master, **kw)
        self._on_text = on_text

    def configure(self, cnf: Any = None, **kw: Any) -> Any:
        r = super().configure(cnf, **kw)
        if "text" in kw or (isinstance(cnf, dict) and "text" in cnf):
            self._on_text()
        return r

    config = configure


class FrameRows(object):
    """Rows of the inference output for a VirtualTable: the frame's column arrays and, under a filter,
    the indices of the rows kept. Nothing is turned into text before it is drawn."""

    def __init__(self, cols: Sequence[Any], idx: Any = None) -> None:
        self._cols = list(cols)
        self._idx = idx
        self._n = len(idx) if idx is not None else (len(self._cols[0]) if self._cols else 0)

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, i: int) -> Tuple[Any, ...]:
        k = int(self._idx[i]) if self._idx is not None else i
        return tuple(c[k] for c in self._cols)

    def column(self, j: int) -> Any:
        c = self._cols[j]
        return c if self._idx is None else c[self._idx]


def _pct(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if f != f else "%.1f %%" % (100.0 * f)


def _num(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if f != f else "%.3g" % f


def _int(v: Any) -> str:
    try:
        return "{:,}".format(int(v))
    except (TypeError, ValueError):
        return ""


def _amber(v: Any) -> Optional[str]:
    try:
        return AMBER if float(v) > pj.OUTSIDE_AMBER else None
    except (TypeError, ValueError):
        return None


class PredictPage(ttk.Frame):
    def __init__(self, master: Any, app: Any, key: str, on_open_alignment: Optional[Callable[..., Any]] = None,
                 **kw: Any) -> None:
        super(PredictPage, self).__init__(master, **kw)
        self.app = app
        self.job_key = key                    # the page's job key: the latest request wins
        self.on_open_alignment = on_open_alignment
        self.info = None                      # type: Optional[Dict[str, Any]]
        self.result = None                    # type: Optional[Dict[str, Any]]
        self.target = None                    # type: Any
        self.targets = []                     # type: List[Tuple[Any, str]]
        self.running = False
        self.message = ""
        self.fix = ""
        self.page = "wafers"
        self.picked_wafer = None              # type: Any
        self.only_tem = tk.BooleanVar(value=False)
        self.only_unseen = tk.BooleanVar(value=False)
        self.split_var = tk.StringVar(value="source")
        self.saving = False
        self.save_summary = ""
        self.save_paths = []                  # type: List[str]
        self.save_progress_text = ""
        self.opened = None                    # type: Optional[str]   the folder a toast click opened
        self.shown = None                     # type: Optional[Dict[str, Any]]   the csv in Output (its rows)
        self.shown_csv = None                 # type: Optional[str]
        self.save_written = []                # type: List[str]   the files a save finished (also when cancelled)
        self._keep_root = None                # type: Optional[str]   the page's keep folder (predict_jobs)
        self._runs = 0
        self._run_dir = None                  # type: Optional[str]
        self._build()

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        P = theme.px
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        bar = self.target_bar = ttk.Frame(self)
        bar.grid(row=0, column=0, sticky="ew")
        left, words, right = self.bar_left, self.bar_words, self.bar_right = ttk.Frame(bar), ttk.Frame(bar), ttk.Frame(bar)
        self.bar_narrow = None                # type: Optional[Tuple[bool, bool]]   (narrow, short)
        for f in (bar, left, words, right):          # a part's words change its width: flow again
            f.bind("<Configure>", lambda e: self._flow_bar(), add="+")
        ttk.Label(left, text="Target").pack(side="left")
        self.target_var = tk.StringVar(value="")
        self.target_cb = ttk.Combobox(left, textvariable=self.target_var, state="readonly", width=28)
        self.target_cb.pack(side="left", padx=(P(4), 0))
        self.target_cb.bind("<<ComboboxSelected>>", lambda e: self._target_picked())
        self._reflow_id = None                # type: Any
        self.area_label = _FlowLabel(words, self._reflow, text="", style="Muted.TLabel")
        self.area_label.pack(side="left")
        self.predict_btn = ttk.Button(right, text="Predict", style="Accent.TButton", width=-4,
                                      command=lambda: self.act_predict())
        self.predict_btn.pack(side="left")
        self.bar = ttk.Progressbar(right, mode="determinate", maximum=1.0, length=P(110))
        self.bar.pack(side="left", padx=(P(8), 0))
        self.progress_label = _FlowLabel(right, self._reflow, text="", style="Muted.TLabel")
        self.progress_label.pack(side="left", padx=(P(6), 0))
        self._flow_bar()
        msg = ttk.Frame(self)
        msg.grid(row=1, column=0, sticky="ew")
        msg.columnconfigure(0, weight=1)
        self.msg_frame = msg
        # D-55 (W7-ui-layout-stable): the message, the score and the counts keep their rooms before the first
        # prediction (two message lines, one on a short page; one score line; the counts cut beside the page bar):
        # they came with the result and moved the table and the map down
        self.msg_label = CutLabel(msg, text="", style="Muted.TLabel", lines=2)
        self.msg_label.grid(row=0, column=0, sticky="ew", pady=(P(4), 0))
        self.align_btn = ttk.Button(msg, text="Open Alignment", width=-4, command=lambda: self.act_open_alignment())
        self.align_btn.grid(row=0, column=1, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        # ui.md 3: a csv that lacks the model's features under these names: Names... with its closest ones
        self.names_btn = ttk.Button(msg, text="Open Names...", width=-4, command=lambda: self.act_open_names())
        self.names_btn.grid(row=0, column=3, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        self.names_btn.grid_remove()
        self.names_csv = ""
        # W11-ui-recipe C (D-58): image features made under other settings than the model's: the recipe it was trained
        # with put on these csv (the Image features tab's step 5 opens with them chosen)
        self.recipe_btn = ttk.Button(msg, text="Apply recipe", width=-4, command=lambda: self.act_apply_recipe())
        self.recipe_btn.grid(row=0, column=2, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        self.recipe_btn.grid_remove()
        self.recipe_name = ""
        self.recipe_csv = []             # type: List[int]
        # D-48: a Rows condition that keeps no row of the target: Change rows... (the list under the top bar)
        self.rows_btn = ttk.Button(msg, text="Change rows...", width=-4,
                                   command=lambda: self.app.scope.act_open(True))
        self.rows_btn.grid(row=0, column=4, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        self.rows_btn.grid_remove()
        # E31 (W6-ui-after-scope): and "Every row", as in the Features and Alignment notes
        self.every_btn = ttk.Button(msg, text="Every row", width=-4, command=lambda: self.app.scope.act_apply({}))
        self.every_btn.grid(row=0, column=5, sticky="ne", padx=(P(4), 0), pady=(P(4), 0))
        self.every_btn.grid_remove()
        self.asked_where = {}                 # type: Dict[str, List[str]]   the condition of the latest request
        self._where_stale = False
        self._unsub_where = self.app.bus.subscribe("context", self._context_changed)
        self._unsub_tab = self.app.bus.subscribe("tab_shown", self._tab_shown)
        # E-509: the top bar's SEM choices read again (a csv added, a collection's members changed)
        self.members_note = ""                # the held result is of other members than the target's of now
        self._unsub_choices = self.app.bus.subscribe("choices", lambda **kw: self._choices_in())
        self.bind("<Map>", lambda e=None: self._shown(), add="+")
        self.bind("<Destroy>", lambda e=None: self._unsub(e), add="+")
        # the notes fold to the first one (at 1280x775 five notes took three lines and left the map
        # "Too small"; walk1 of W3-ui-tabs-c)
        self.notes = []                       # type: List[str]
        self.notes_open = False
        self.notes_btn = ttk.Button(msg, text="", style="Small.TButton", width=-4,
                                    command=lambda: self.act_show_notes(not self.notes_open))
        self.notes_btn.grid(row=0, column=2, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        self.notes_btn.grid_remove()
        msg.rowconfigure(0, minsize=self.notes_btn.winfo_reqheight() + P(4))
        self.score_label = CutLabel(self, text="")
        self.score_label.grid(row=2, column=0, sticky="ew", pady=(P(4), 0))
        sw = ttk.Frame(self)
        sw.grid(row=3, column=0, sticky="ew", pady=(P(4), P(4)))
        self.page_seg = Segmented(sw, PAGES, value=self.page, on_change=lambda v: self.act_set_page(v))
        self.page_seg.pack(side="left")
        self.counts_label = CutLabel(sw, text="", style="Muted.TLabel")
        self.counts_label.pack(side="left", fill="x", expand=True, padx=(P(10), 0))
        host = ttk.Frame(self)
        host.grid(row=4, column=0, sticky="nsew")
        host.columnconfigure(0, weight=1)
        host.rowconfigure(0, weight=1)
        self.pages = {k: ttk.Frame(host) for k, _ in PAGES}
        self._build_wafers(self.pages["wafers"])
        self._build_files(self.pages["files"])
        self._build_output(self.pages["output"])
        self._show_page()
        self.bind("<Configure>", self._recut_lines, add="+")

    # D-40: at interface 150 % on 1280x775 the page is about 330 px high and the notes, the score and the counts
    # took five lines, so no table row and no Output control showed (W3-ui-tabs-g c2, walk1 c2 of this run).
    # On a page under SHORT_PAGE (px at 100 %) each of them is one line, cut after a whole word; the whole
    # text is its tooltip (and the notes stay behind "All N notes").
    SHORT_PAGE = 300

    def _short_page(self) -> bool:
        h = self.winfo_height()
        return 1 < h < theme.px(self.SHORT_PAGE)

    def _line(self, label: Any, text: str) -> None:
        full = self.__dict__.setdefault("_full_lines", {})
        full[str(label)] = text
        tips = self.__dict__.setdefault("_line_tips", {})
        if isinstance(label, CutLabel):         # D-55: it cuts itself and has its own tooltip
            self._cut_line(label)
            return
        if str(label) not in tips:
            from semlab.ui.widgets.tooltip import Tooltip
            tips[str(label)] = Tooltip(label, lambda w, lab=label: (
                self._full_lines.get(str(lab)) if str(lab.cget("text")) != self._full_lines.get(str(lab)) else None))
        self._cut_line(label)

    def _cut_line(self, label: Any) -> None:
        text = self.__dict__.get("_full_lines", {}).get(str(label), "")
        shown = text
        if not hasattr(self, "counts_label"):          # the Target line flows during _build
            return
        opened = label is self.msg_label and self.notes_open       # "All N notes" asked for every line
        if isinstance(label, CutLabel):
            if label is self.msg_label:     # the room is the page's (short or not) or the user's ("All N notes")
                if opened:
                    label.set_lines(999, pad=False)
                else:
                    label.set_lines(1 if self._short_page() else 2)
            if label.whole_text != text:
                label.configure(text=text)
            return
        if text and self._short_page() and not opened:
            from semlab.ui.widgets.tooltip import ellipsize_words
            if label is self.counts_label:      # packed beside the page bar: the room the bar leaves
                w = label.master.winfo_width() - self.page_seg.winfo_reqwidth() - theme.px(14)
            elif label is self.area_label:      # on the Target line: the room Target and Predict leave
                if not (self.bar_narrow and self.bar_narrow[1]):
                    w = 0
                else:
                    w = (self.target_bar.winfo_width() - self.bar_left.winfo_reqwidth()
                         - self.bar_right.winfo_reqwidth() - theme.px(24))
            else:
                w = label.winfo_width()
            if w > 1:
                shown = ellipsize_words(text.replace("\n", " "), w - theme.px(6))
            elif label is self.area_label and w != 0:
                shown = ""                      # no room left at all: the tooltip of Target has them
        if str(label.cget("text")) != shown:
            label.configure(text=shown)

    def _recut_lines(self, e: Any = None) -> None:
        for lab in (self.msg_label, self.score_label, self.counts_label):
            self._cut_line(lab)
        if hasattr(self, "area_label"):
            self._flow_bar()             # a page that turns short (or tall) moves the model's words

    def _wrap(self, label: Any, pad: int = 8) -> None:
        last = [0]

        def on(e: Any) -> None:
            w = max(80, e.width - pad)
            if abs(w - last[0]) > 4:
                last[0] = w
                label.configure(wraplength=w)
        label.bind("<Configure>", on, add="+")

    def _build_wafers(self, pg: Any) -> None:
        from semlab.plot import WaferMap
        P = theme.px
        # D-55 (W7-ui-layout-stable, blocker 4): the table and the map share the width 2 : 3 from P(500) up, whatever
        # the rows say; the table was P(450) for columns of P(664) (the last cut while the map had room) and took
        # weight 1 when a wafer had a note, so the split flipped with the data
        pg.columnconfigure(0, weight=2, minsize=P(500))
        pg.columnconfigure(1, weight=3)
        pg.rowconfigure(0, weight=1)
        # W7-ui-csv-label rider: Seen is 180 so "trained (6 of 16 dies)" stands whole at 2048 (it was cut at 160); a
        # long display name in Wafer is cut with its whole in the tooltip (D-49)
        cols = [Column("wafer", "Wafer", width=P(120)), Column("seen", "Seen", width=P(180)),
                Column("dies", "Dies", width=P(40), anchor="e"),
                Column("outside", "Outside", width=P(62), anchor="e", fmt=_pct, color=_amber),
                Column("rmse", "RMSE", width=P(54), anchor="e", fmt=_num),
                # a wafer without a prediction is listed with the reason the Files page gives (W3-ui-align-large);
                # it takes the width the others leave (keep_filled), the whole note under the map
                Column("note", "Note", width=P(60), minwidth=P(60),
                       tip="why a wafer has no prediction (all notes: Notes)")]
        self.wafer_table = VirtualTable(pg, cols, jobs=self.app.jobs, show_filter=False, selectmode="browse",
                                        on_select=self._wafer_clicked, empty_text="Predict to see the wafers",
                                        job_name="Predict wafers")
        self.wafer_table.grid(row=0, column=0, sticky="nsew")
        self.wafer_table.keep_filled("note")
        from semlab.ui.widgets.tooltip import Tooltip
        self.wafer_tip = Tooltip(self.wafer_table.body, self._wafer_cell_tip)
        # under the map, not under the table: only a wafer without a map has a note, and the table keeps its
        # height (under it, the line pushed the selected last row out of view: walk1 edge c1)
        self.wafer_note = self._note_line(pg, column=1)
        # W7-ui-fit-and-radius: the map or the Radius chart, one at a time under a switch. At 1280x775 the page
        # holds about 300 px of chart height: two charts stacked read "Too small", side by side each was under
        # 350 px wide beside the table (R-49: one chart, fold before squeezing)
        col = self.chart_col = ttk.Frame(pg)
        col.grid(row=0, column=1, sticky="nsew", padx=(P(8), 0))
        col.columnconfigure(0, weight=1)
        col.rowconfigure(1, weight=1)
        self.view = "map"
        self.view_seg = Segmented(col, VIEWS, value=self.view, on_change=lambda v: self.act_set_view(v))
        self.view_seg.grid(row=0, column=0, sticky="w", pady=(0, P(4)))
        self.wmap = WaferMap(col, width=P(320), height=P(220))
        self.wmap.grid(row=1, column=0, sticky="nsew")
        self.wmap.set_empty_message("Select a wafer")
        self.wmap.on_select(self._map_die_clicked)
        title_tip(self.wmap)            # D-49: a title cut by the chart is whole in its tooltip
        from semlab.ui.widgets.radius import X_TITLE, Y_TITLE, make_chart
        self.rchart = make_chart(col, width=P(320), height=P(220))
        self.rchart.grid(row=1, column=0, sticky="nsew")
        self.rchart.grid_remove()
        self.rchart.set_axis_labels(X_TITLE, Y_TITLE)
        self.rchart.set_empty_message("Predict to see the dies against the wafer radius")
        self.rchart.on_select(self._radius_die_clicked)
        title_tip(self.rchart)
        self.radius_pts = None                # type: Optional[Dict[str, Any]]
        self.radius_title = ""
        self.picked_die = None                # type: Optional[Tuple[str, str, int, int]]

    def _build_files(self, pg: Any) -> None:
        """One line per csv predicted (W3-ui-predict-per-csv): what the owner checks before opening one."""
        P = theme.px
        pg.columnconfigure(0, weight=1)
        pg.rowconfigure(0, weight=1)
        cols = [Column("csv", "csv", width=P(170)), Column("rows", "Rows", width=P(70), anchor="e", fmt=_int),
                Column("dies", "Dies", width=P(48), anchor="e", fmt=_int),
                Column("tem", "Dies with TEM", width=P(90), anchor="e", fmt=_int),
                Column("lo", "Predicted from", width=P(96), anchor="e", fmt=_num),
                Column("hi", "to", width=P(60), anchor="e", fmt=_num),
                Column("rmse", "RMSE vs TEM", width=P(84), anchor="e", fmt=_num,
                       tip="against TEM on this csv's dies with TEM (structures, or dies for a DIE model)"),
                Column("unseen", "Unseen rows", width=P(84), anchor="e", fmt=_int),
                # the csv's own notes (D-39: a csv left without predictions says why), free text last
                Column("note", "Note", width=P(240), tip="what the prediction says of this csv (all notes: Notes)")]
        self.files_table = VirtualTable(pg, cols, jobs=self.app.jobs, show_filter=False, selectmode="browse",
                                        on_select=self._file_clicked, empty_text="Predict to see one line per csv",
                                        job_name="Predict files")
        self.files_table.grid(row=0, column=0, sticky="nsew")
        self.files_note = self._note_line(pg)
        self._files_w = 0
        self.files_table.bind("<Configure>", lambda e=None: self._files_resized(e), add="+")

    def _note_line(self, pg: Any, column: int = 0) -> Any:
        """The selected row's whole note, wrapped, in a line of the page (W3-ui-train-facts: the Note cell
        cut "No prediction: no SEM position of this csv is w..." and only the tooltip had the rest). Takes
        no room while the selected row has no note."""
        lab = ttk.Label(pg, text="", style="Muted.TLabel", justify="left")
        lab.grid(row=1, column=column, sticky="ew", pady=(theme.px(4), 0), padx=(theme.px(8) if column else 0, 0))
        lab.grid_remove()
        self._wrap(lab)
        return lab

    def _show_note(self, label: Any, text: str) -> bool:
        """Show `text` in a note line (or remove the line); True when the line came or went."""
        text = str(text or "")
        if str(label.cget("text")) != text:
            label.configure(text=text)
        was = bool(label.winfo_manager())
        if text:
            label.grid()
        else:
            label.grid_remove()
        return was != bool(text)

    def _files_resized(self, e: Any = None) -> None:
        w = int(getattr(e, "width", 0) or 0)
        if w > 1 and abs(w - self._files_w) > 8 and self.result is not None:
            self._files_w = w
            self._fit_files_columns(w)

    def _build_output(self, pg: Any) -> None:
        P = theme.px
        pg.columnconfigure(0, weight=1)
        pg.rowconfigure(3, weight=1)
        bar = ttk.Frame(pg)
        bar.grid(row=0, column=0, sticky="ew")
        self.output_bar = bar
        # the filters and the saving controls share one line while it fits (at 1280x775 a second line left
        # the table no rows); narrower (interface 150 %: the line asked 1750 px of 1234, walk5 c2) the saving
        # controls go to a line of their own
        a = self.out_filters = ttk.Frame(bar)
        b = self.out_saving = ttk.Frame(bar)
        self.out_narrow = None                # type: Optional[bool]
        for f in (bar, a, b):
            f.bind("<Configure>", lambda e: self._flow_output(), add="+")
        # one csv's rows at a time: what the page holds is bounded by one csv (W3-ui-predict-per-csv)
        self.csv_var = tk.StringVar(value="")
        self.csv_cb = ttk.Combobox(a, textvariable=self.csv_var, state="readonly", width=13)
        self.csv_cb.pack(side="left", padx=(0, P(10)))
        self.csv_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_show_csv(self.csv_var.get()))
        from semlab.ui.widgets.tooltip import Tooltip
        # D-49: a display name, cut by the box, whole with the csv's own name here
        self.csv_cb_tip = Tooltip(self.csv_cb, lambda e=None: name_tip(self.csv_var.get()) or None)
        ttk.Checkbutton(a, text="only dies with TEM", variable=self.only_tem,
                        command=lambda: self._apply_filters()).pack(side="left")
        ttk.Checkbutton(a, text="only unseen wafers", variable=self.only_unseen,
                        command=lambda: self._apply_filters()).pack(side="left", padx=(P(10), 0))
        self.shown_label = _FlowLabel(a, self._reflow, text="", style="Muted.TLabel")
        self.shown_label.pack(side="left", padx=(P(10), 0))
        self.save_btn = ttk.Button(b, text="Save output...", width=-4, command=lambda: self.act_save_output())
        self.save_btn.pack(side="left")
        for value, text in SPLITS:
            ttk.Radiobutton(b, text=text, value=value, variable=self.split_var).pack(side="left", padx=(P(8), 0))
        self.save_bar = ttk.Progressbar(b, mode="determinate", maximum=1.0, length=P(70))
        self.save_bar.pack(side="left", padx=(P(10), 0))
        self.cancel_btn = ttk.Button(b, text="Cancel", width=-4, command=lambda: self.act_cancel_save())
        self.cancel_btn.pack(side="left", padx=(P(4), 0))
        self.cancel_btn.state(["disabled"])
        self.save_label = ttk.Label(pg, text="", style="Muted.TLabel", justify="left")
        self.save_label.grid(row=2, column=0, sticky="ew", pady=(P(2), 0))
        self._wrap(self.save_label)
        self.save_label.grid_remove()
        self.out_table = VirtualTable(pg, [Column("none", "")], jobs=self.app.jobs, show_filter=True,
                                      empty_text="Predict to see the output", job_name="Inference output")
        self.out_table.grid(row=3, column=0, sticky="nsew", pady=(P(4), 0))
        self._flow_output()

    def _reflow(self) -> None:
        """Both lines flow again once Tk is idle (one pass for any number of new words)."""
        if self._reflow_id is not None:
            return

        def run() -> None:
            self._reflow_id = None
            try:
                self._flow_bar()
                if hasattr(self, "out_filters"):
                    self._flow_output()
            except tk.TclError:
                pass
        self._reflow_id = self.after_idle(run)

    def _flow_output(self) -> None:
        """The Output page's line: filters and saving side by side when both fit, else two lines."""
        P = theme.px
        w = int(self.output_bar.winfo_width())
        need = self.out_filters.winfo_reqwidth() + P(16) + self.out_saving.winfo_reqwidth()
        narrow = w > 1 and need > w
        if narrow == self.out_narrow:
            return
        self.out_narrow = narrow
        self.out_filters.grid(row=0, column=0, sticky="w")
        if narrow:
            self.out_saving.grid(row=1, column=0, sticky="w", padx=0, pady=(P(4), 0))
        else:
            self.out_saving.grid(row=0, column=1, sticky="w", padx=(P(16), 0), pady=0)

    def _flow_bar(self) -> None:
        """The Target line: the model's words (care area, level, features) go under the target and Predict
        when the line does not fit (interface 150 % at 1280: the progress bar was cut, walk5 c2)."""
        P = theme.px
        w = int(self.target_bar.winfo_width())
        need = (self.bar_left.winfo_reqwidth() + self.bar_right.winfo_reqwidth() + self._area_width()
                + P(20))
        narrow = w > 1 and need > w
        # D-40 (W3-ui-align-large walk2 c2): on a short page the words stay on the Target line, cut after
        # a whole word (the tooltip has them all): their own line pushed Save output... out of the page
        short = narrow and self._short_page()
        if (narrow, short) == self.bar_narrow:
            self._cut_line(self.area_label)
            return
        self.bar_narrow = (narrow, short)
        self.bar_left.grid(row=0, column=0, sticky="w")
        if short:
            self.bar_right.grid(row=0, column=1, sticky="w", padx=(P(10), 0))
            self.bar_words.grid(row=0, column=2, sticky="w", padx=(P(10), 0), pady=0, columnspan=1)
        elif narrow:
            self.bar_right.grid(row=0, column=1, sticky="w", padx=(P(10), 0))
            self.bar_words.grid(row=1, column=0, columnspan=2, sticky="w", pady=(P(2), 0))
        else:
            self.bar_words.grid(row=0, column=1, sticky="w", padx=(P(10), 0), pady=0, columnspan=1)
            self.bar_right.grid(row=0, column=2, sticky="w", padx=(P(10), 0))
        self._cut_line(self.area_label)

    def _area_width(self) -> int:
        """The model's words at full length (the label may show them cut)."""
        text = self.__dict__.get("_full_lines", {}).get(str(self.area_label), "")
        font = ttk.Style().lookup("Muted.TLabel", "font") or "TkDefaultFont"
        try:
            f = tkfont.nametofont(font) if isinstance(font, str) else font
            return int(f.measure(text)) + theme.px(4)
        except tk.TclError:
            return self.bar_words.winfo_reqwidth()

    # ------------------------------------------------------------------ the model and the target
    def set_model(self, info: Dict[str, Any], targets: Sequence[Tuple[Any, str]], target: Any) -> None:
        """A model to apply (predict_jobs.model_info) and the SEM data to offer; `target` is chosen
        (the context bar's SEM data by default). Predicts at once."""
        self.info = info
        self.targets = [(v, lab) for v, lab in targets]
        self.target_cb.configure(values=[lab for _, lab in self.targets])
        if target not in [v for v, _ in self.targets] and self.targets:
            target = self.targets[0][0]
        self.target = target
        self.target_var.set(self._label_of(target))
        self._line(self.area_label, "%s (the model's)   %s model, %d feature%s" % (
            carearea_text(info.get("carearea")), info.get("level", "STR"), len(info.get("features") or []),
            "" if len(info.get("features") or []) == 1 else "s"))
        self.act_predict()

    def _label_of(self, value: Any) -> str:
        for v, lab in self.targets:
            if v == value:
                return lab
        return ""

    def _target_picked(self) -> None:
        lab = self.target_var.get()
        for v, l in self.targets:
            if l == lab:
                self.act_set_target(v)
                return

    def act_set_target(self, value: Any) -> None:
        """Another SEM data of the project as the target (a value or its label)."""
        hit = [v for v, l in self.targets if v == value or l == value]
        if not hit:
            raise KeyError("%r is not a target (offered: %s)" % (value, ", ".join(l for _, l in self.targets)))
        self.target = hit[0]
        self.target_var.set(self._label_of(self.target))
        self.act_predict()

    # ------------------------------------------------------------------ predicting
    def act_predict(self) -> bool:
        if self.info is None or self.target is None or self.app.ws is None:
            return False
        if self.saving:                      # the files being saved belong to the result replaced now
            self.act_cancel_save()
        self.running = True
        self.result = None
        self.members_note = ""
        self._clear()
        self._set_message("", "")
        self.bar.configure(value=0.0)
        self.progress_label.configure(text="Predicting...")
        if self._keep_root is None:
            self._keep_root = pj.new_keep_dir()
        self._runs += 1
        run_dir = os.path.join(self._keep_root, "run-%d" % self._runs)
        self._run_dir = run_dir
        # D-48: the target's rows are those the data scope's Rows condition keeps for it
        from semlab.ui.scope import rows_for
        self.asked_where = rows_for(self.app, self.target)
        self.app.jobs.submit(pj.predict_job, self.app.ws, self.app.tables, self.app.tem_cache, dict(self.info),
                             self.target, run_dir, self.asked_where, name="Predicting with %s" % self.info["name"],
                             key=self.job_key + ".run", on_done=self._predicted, on_error=self._failed,
                             on_progress=self._progress, on_cancel=lambda: self._stopped())
        return True

    def _context_changed(self, changed: Any, state: Any) -> None:
        """D-48: the target's Rows condition changed: predicted again (now when the page shows, else when shown);
        never the rows of another condition left on screen."""
        if self.info is None or self.target is None or "where" not in set(changed):
            return
        from semlab.ui.scope import rows_for
        from semlab.ui.rows import where_key
        if where_key(rows_for(self.app, self.target)) == where_key(self.asked_where):
            return
        shown = self._on_screen()
        if shown:
            self.act_predict()
        else:
            self._where_stale = True

    def _on_screen(self) -> bool:
        """Viewable, and in the tab shown (a tab stacked under the shown one is viewable to Tk, W7)."""
        shows = getattr(self.app, "shows", None)
        try:
            return bool(shows(self)) if shows is not None else bool(self.winfo_viewable())
        except tk.TclError:
            return False

    def _tab_shown(self, name: str = "") -> None:
        """A raised tab maps nothing, so no <Map> comes: the App's "tab_shown" stands for it."""
        if self._where_stale and self._on_screen():
            self._shown()

    def _shown(self) -> None:
        if self._where_stale:
            self._where_stale = False
            self.act_predict()

    def _choices_in(self) -> None:
        """E-509: the target list follows the top bar's SEM choices of now (a collection's "(6 wafers)"), and a held
        result whose collection holds other csv now says so in the message line (a room there from the start,
        D-55); nothing is predicted again unasked."""
        if self.info is None:
            return
        from semlab.ui.state import SEPARATOR
        targets = [(v, lab) for v, lab in self.app.context_bar.options("sem_dataset")
                   if v != SEPARATOR and v is not None]
        if targets and targets != self.targets:
            self.targets = targets
            self.target_cb.configure(values=[lab for _, lab in targets])
            self.target_var.set(self._label_of(self.target))
        self._check_members()

    def _check_members(self) -> None:
        r = self.result
        now = (getattr(self.app, "members_of", None) or {}).get(self.target)
        note = ""
        if r is not None and now is not None and r.get("sem_key") == self.target:
            before = set([str(f["name"]) for f in r["files"]] + [str(x["name"]) for x in (r.get("left_out") or [])])
            if before != set(str(n) for n in now):
                from semlab.ui.words import count
                note = "This result is of the %s %s held before; it holds %s now: press Predict." % (
                    count(len(before), "csv"), r.get("name") or "the collection", count(len(now), "csv"))
        if note != self.members_note:
            self.members_note = note
            self._fill_notes()

    def _unsub(self, e: Any = None) -> None:
        if e is not None and getattr(e, "widget", self) is not self:
            return
        fn, self._unsub_where = self._unsub_where, None
        if fn is not None:
            fn()
        fn, self._unsub_tab = getattr(self, "_unsub_tab", None), None
        if fn is not None:
            fn()
        fn, self._unsub_choices = getattr(self, "_unsub_choices", None), None
        if fn is not None:
            fn()

    def _drop_runs(self, keep: Optional[str]) -> None:
        """The keep folders of earlier predictions go (a thread job: a few large files); the latest
        prediction's folder stays (it may be running) and so does `keep` (the result shown)."""
        root = self._keep_root
        if not root or not os.path.isdir(root):
            return
        stay = {keep, self._run_dir}
        old = [os.path.join(root, n) for n in os.listdir(root)
               if n.startswith("run-") and os.path.join(root, n) not in stay]
        if old:
            self.app.jobs.submit(_drop_job, old, name="Removing an earlier prediction's files")

    def _progress(self, frac: Optional[float], text: str) -> None:
        if frac is not None:
            self.bar.configure(value=float(frac))
        self.progress_label.configure(text=text or "")

    def _stopped(self) -> None:
        self.running = False
        self.progress_label.configure(text="")
        self._drop_runs(None)

    def _failed(self, exc: BaseException, text: str) -> None:
        self.running = False
        self.bar.configure(value=0.0)
        self.progress_label.configure(text="")
        self._drop_runs(None)
        if isinstance(exc, pj.Refused):
            fix = exc.fix
            if fix == "recipe":
                self.recipe_name = str(getattr(exc, "recipe", "") or "")
                self.recipe_csv = [int(d) for d in (getattr(exc, "csv", None) or [])]
                self.names_csv = ""
            else:
                self.names_csv = getattr(exc, "csv", "") or ""
            self._set_message(exc.text, fix)
        else:
            self._set_message("The prediction failed: %s" % exc, "")

    def _set_message(self, text: str, fix: str) -> None:
        self.message = text
        self.fix = fix
        self._line(self.msg_label, text)
        self.msg_label.configure(style="CardError.TLabel" if fix or (text and self.result is None)
                                 else "CardMuted.TLabel")
        if fix == "alignment":
            self.align_btn.grid()
        else:
            self.align_btn.grid_remove()
        if fix == "names":
            self.names_btn.grid()
        else:
            self.names_btn.grid_remove()
        if fix == "recipe":
            self.recipe_btn.configure(text="Apply recipe %s to these csv" % self.recipe_name)
            self.recipe_btn.grid()
        else:
            self.recipe_btn.grid_remove()
        if fix == "rows":                # D-48: the list under the top bar's Rows, or every row (E31)
            self.rows_btn.grid()
            self.every_btn.grid()
        else:
            self.rows_btn.grid_remove()
            self.every_btn.grid_remove()

    def _clear(self) -> None:
        self.wafer_table.set_rows([])
        self.wmap.clear()
        self.wmap.set_title("")          # no wafer's title over an empty map (walk1 N09: a refused target)
        self.map_title = ""
        self.wmap.set_empty_message("Select a wafer")
        self.picked_die = None
        self.radius_pts = None
        self.radius_title = ""
        self.rchart.clear()
        self.rchart.set_title("")
        self.rchart.set_empty_message("Predict to see the dies against the wafer radius")
        self.out_table.set_rows([])
        self.files_table.set_rows([])
        self._show_note(self.wafer_note, "")
        self._show_note(self.files_note, "")
        self.shown = None
        self.shown_csv = None
        self.csv_var.set("")
        self.csv_cb.configure(values=[])
        self._line(self.score_label, "")
        self._line(self.counts_label, "")
        self.shown_label.configure(text="")
        self.picked_wafer = None
        self.notes = []
        self.notes_btn.grid_remove()
        if not self.saving:              # a former target's save words are not this output's (walk7 c3:
            self._save_text("")          # "1 file written ... P05-LOT03_W02" under All SEM csv)
            self.save_paths = []
            self.save_written = []
            self.save_bar.configure(value=0.0)

    def _predicted(self, r: Dict[str, Any]) -> None:
        if r["sem_key"] != self.target:
            return
        self.running = False
        self.result = r
        self._drop_runs(r.get("keep"))
        self.bar.configure(value=1.0)
        self.progress_label.configure(text="")
        self.notes = list(r["warnings"])
        self._fill_notes()
        self._line(self.score_label, r["score_line"])
        self._line(self.counts_label, pj.summary_text(r["counts"]))
        self.wafer_table.set_rows([self._wafer_row(w) for w in r["wafers"]])
        # D-55: the widths are the build's (Note fills); fitted and capped per result, and with a weight from
        # whether a wafer had a note, the table and the map moved with every prediction
        files = r["files"]
        # a csv left without predictions first: at 1280x775 the Files page shows 7 lines and walk8 (edge) had
        # the one csv the owner must see, LOT03_W02, on the 8th
        self.files_order = pj.files_order(files)
        # W3-ui-align-large (look fault 4): a csv without a prediction says why in its Note, not "Dies 0";
        # a csv the collection reads no row of is listed after them, with the plan's words
        self.files_table.set_rows(self._files_rows())
        self.files_table.fit_per_set()      # D-55: the build's widths, never from the rows
        self._fit_files_columns()
        # D-49: each csv by its display name (the saved files and the output's SOURCE keep the csv's own name)
        self.csv_cb.configure(values=[csv_label(name=f["name"]) for f in files])
        if files:
            # Output shows the first csv; its rows are read when Output is shown (only that csv is held)
            self.shown_csv = files[0]["name"]
            self.csv_var.set(csv_label(name=self.shown_csv))
            if self.page == "output":
                self.act_show_csv(self.shown_csv)
        first = next((i for i, w in enumerate(r["wafers"]) if w["kind"] == "unseen"), 0)
        self.picked_die = None
        if r["wafers"]:
            self.act_select_wafer(r["wafers"][first]["wafer"])
        if self.view == "radius_all" or (self.view == "radius" and not r["wafers"]):
            self._draw_radius()
        self._check_members()           # E-509: members changed while it ran
        if self.on_done_hook is not None:
            self.on_done_hook(r)

    @staticmethod
    def _wafer_row(w: Dict[str, Any]) -> List[Any]:
        return [wafer_label(*w["wafer"]), w["seen"], w["n_dies"] if w["kind"] != "none" else "", w["outside"],
                w["rmse"], w.get("note", "")]

    def _files_rows(self) -> List[List[Any]]:
        r = self.result
        if r is None:
            return []
        files = r["files"]
        return ([[csv_label(name=f["name"]), f["rows"], f["dies"] if pj.has_prediction(f) else None, f["tem_dies"],
                  f["lo"], f["hi"], f["rmse"], f["unseen_rows"], pj.file_note(f)]
                 for f in (files[i] for i in self.files_order)]
                + [[csv_label(name=x["name"]), None, None, None, float("nan"), float("nan"), float("nan"), None,
                    x["note"]] for x in (r.get("left_out") or [])])

    def _wafer_cell_tip(self, e: Any = None) -> Optional[str]:
        """A Wafer cell: its whole name when cut, with the csv a display name stands for (D-49)."""
        if e is None or self.result is None:
            return None
        hit = self.wafer_table.cell_at(e.x, e.y)
        if hit is None or hit[1] != 0 or hit[0] >= len(self.result["wafers"]):
            return None
        w = self.result["wafers"][hit[0]]["wafer"]
        whole = wafer_label(*w)
        more = wafer_tip(*w)
        if more:
            return more
        return whole if self.wafer_table.cell_text(hit[0], "wafer") != whole else None

    def relabel(self, targets: Optional[Sequence[Tuple[Any, str]]] = None) -> None:
        """D-49: the target list, the wafers, the csv and the map's title named by the display names of now; the
        prediction is not run again and the selection stays."""
        if targets is not None:
            self.targets = [(v, lab) for v, lab in targets]
            self.target_cb.configure(values=[lab for _, lab in self.targets])
            self.target_var.set(self._label_of(self.target))
        r = self.result
        if r is None:
            return
        rows = self.wafer_table.rows
        if len(rows) == len(r["wafers"]):
            for i, w in enumerate(r["wafers"]):
                rows[i][:] = self._wafer_row(w)
            self.wafer_table.refresh()
        rows = self.files_table.rows
        new = self._files_rows()
        if len(rows) == len(new):
            for i, row in enumerate(new):
                rows[i][:] = row
            self.files_table.refresh()
        self.csv_cb.configure(values=[csv_label(name=f["name"]) for f in r["files"]])
        if self.shown_csv:
            self.csv_var.set(csv_label(name=self.shown_csv))
        if self.picked_wafer is not None and self.map_title:
            w = next((x for x in r["wafers"] if tuple(x["wafer"]) == self.picked_wafer), None)
            if w is not None:
                self.map_title = self._map_title(w)
                set_title(self.wmap, self.map_title)
        if self.view != "map":
            self._draw_radius()

    def _map_title(self, w: Dict[str, Any]) -> str:
        # short: at 1280 "(trained (12 of 25 dies)); ringed: training dies" was cut (walk4); the list says it
        return "%s: predicted TEM per die%s" % (
            wafer_label(*w["wafer"]), "; marked: training dies" if w["kind"] == "trained" else " (%s wafer)" % w["kind"])

    @staticmethod
    def _cap_columns(table: Any, caps: Dict[str, int]) -> None:
        """No free-text column wider than its cap (100 % px): fit_columns gives a column its longest text,
        and a 60-character csv name or a whole note pushed the numbers beside it out of the page."""
        changed = False
        for col in table.columns:
            cap = caps.get(col.key)
            if cap is not None and col.width > theme.px(cap):
                col.width = theme.px(cap)
                changed = True
        if changed:
            table.widths_changed()

    def _fit_files_columns(self, width: Optional[int] = None) -> None:
        """The Files page: the csv name at most 220 px (100 %), the Note takes the width left (at least
        160 px), so the note ends inside the page (W3-ui-tabs-g captures: it was cut at the right)."""
        t = self.files_table
        if not t.columns:
            return
        w = int(width if width is not None else t.winfo_width())
        csv_cap = theme.px(220)
        cols = list(t.columns)
        changed = False
        if cols[0].width > csv_cap:
            cols[0].width = csv_cap
            changed = True
        note = cols[-1]
        if w > 1:
            rest = sum(c.width for c in cols[:-1]) + theme.px(24)       # the scroll bar and borders
            want = max(theme.px(160), w - rest)
            if note.width != want:
                note.width = want
                changed = True
        elif note.width > theme.px(400):
            note.width = theme.px(400)
            changed = True
        if changed:
            t.widths_changed()

    # ------------------------------------------------------------------ one csv's rows (on demand)
    def _file_of(self, name: str) -> Optional[Dict[str, Any]]:
        r = self.result
        if r is None:
            return None
        return next((f for f in r["files"] if f["name"] == name), None)

    def _file_clicked(self) -> None:
        cur = self.files_table.current()
        rows = self.files_table.rows
        if self._show_note(self.files_note, rows[cur][-1] if cur is not None and cur < len(rows) else "") \
                and cur is not None:
            # the line takes the table's last lines: keep the selected row in view once the table is resized
            self.after_idle(lambda: self.files_table.winfo_exists() and self.files_table.see(cur))
        order = getattr(self, "files_order", None) or []
        if cur is None or self.result is None or cur >= len(order):
            return
        name = self.result["files"][order[cur]]["name"]
        self.act_show_csv(name)

    def act_show_csv(self, name: str) -> bool:
        """Show one csv's rows in Output (read back from the keep folder in a thread job); `name` is the csv's own
        name or its display name (D-49)."""
        f = self._file_of(name) or self._file_of(own_csv_name(name))
        if f is None:
            raise KeyError("%r is not a csv of the prediction" % (name,))
        name = f["name"]
        self.shown_csv = name
        self.csv_var.set(csv_label(name=name))
        if self.shown is not None and self.shown.get("path") == f["path"]:
            return False
        self.shown = None
        self.out_table.set_rows([])
        self.shown_label.configure(text="reading...")          # the csv's name is in the list beside
        self.app.jobs.submit(pj.member_rows_job, f["path"], name="Reading the output of %s" % name,
                             key=self.job_key + ".rows", on_done=self._rows_in,
                             on_error=lambda e, t: self.shown_label.configure(text="not read: %s" % e))
        return True

    def _rows_in(self, d: Dict[str, Any]) -> None:
        f = self._file_of(self.shown_csv or "")
        if f is None or f["path"] != d["path"]:
            return
        self.shown = d
        added = set(self.result["added"]) if self.result else set()
        cols = [Column(str(c), str(c), width=theme.px(90), tint=ADDED_TINT if c in added else None,
                       anchor="e" if c in added and c not in ("STRUCTURE", "SEEN", "SOURCE", "MODEL", "LEVEL") else "w")
                for c in d["columns"]]
        self.out_table.set_columns(cols)
        self._apply_filters()
        self.out_table.fit_per_set()        # D-55: fixed per column set, never from the rows of a fill

    on_done_hook = None   # type: Optional[Callable[[Dict[str, Any]], None]]

    def _fill_notes(self) -> None:
        notes = self.notes
        lead = self.__dict__.get("members_note", "")     # E-509: first, the line that the result is of before
        if not notes:
            self._set_message(lead, "")
            self.notes_btn.grid_remove()
            return
        if self.notes_open or len(notes) == 1:
            text = "\n".join(notes)
        else:
            text = "%d notes. %s" % (len(notes), notes[0])
        self._set_message("\n".join(t for t in (lead, text) if t), "")
        if len(notes) > 1:
            self.notes_btn.configure(text="Fewer notes" if self.notes_open else "All %d notes" % len(notes))
            self.notes_btn.grid()
        else:
            self.notes_btn.grid_remove()

    def act_show_notes(self, show: bool) -> None:
        """All the notes of the prediction, or only the first."""
        self.notes_open = bool(show)
        self._fill_notes()

    # ------------------------------------------------------------------ wafers and the map
    def _wafer_clicked(self) -> None:
        cur = self.wafer_table.current()
        if cur is None or self.result is None or cur >= len(self.result["wafers"]):
            return
        if tuple(self.result["wafers"][cur]["wafer"]) == self.picked_wafer:
            return
        self.act_select_wafer(self.result["wafers"][cur]["wafer"], from_table=True)

    def act_select_wafer(self, wafer: Any, from_table: bool = False) -> None:
        """Draw the map of one wafer of the target (a (lot, wafer) pair or its label)."""
        if self.result is None:
            return
        ws = self.result["wafers"]
        if isinstance(wafer, str):
            k = next((i for i, w in enumerate(ws) if wafer_label(*w["wafer"]) == wafer), None)
        else:
            k = next((i for i, w in enumerate(ws) if tuple(w["wafer"]) == tuple(wafer)), None)
        if k is None:
            raise KeyError("%r is not a wafer of the target" % (wafer,))
        w = ws[k]
        self.picked_wafer = tuple(w["wafer"])
        if not from_table:
            self.wafer_table.select([k])
        if self._show_note(self.wafer_note, w.get("note") or ""):    # the whole note, under the map
            # the line's row takes height from the table's: keep the selected row in view once it is resized
            self.after_idle(lambda: self.wafer_table.winfo_exists() and self.wafer_table.see(k))
        d = self.result["dies"].get(self.picked_wafer)
        if d is None or not len(d["x"]):
            self.wmap.clear()
            self.wmap.set_title("")
            self.map_title = ""
            # its whole note stands under the table (W3-ui-train-facts): the map does not say it twice
            self.wmap.set_empty_message("No prediction on this wafer")
            if self.view == "radius":
                self._draw_radius()
            return
        labels = []
        for x, y, p, t, s in zip(d["x"], d["y"], d["pred"], d["tem"], d["seen"]):
            lab = "%s %s: predicted %s" % (xy_label(int(x), int(y)), pj.SEEN_WORDS.get(s, s), _num(p))
            if t == t:
                lab += ", TEM %s, residual %s" % (_num(t), _num(t - p))
            labels.append(lab)
        self.wmap.set_dies(d["x"], d["y"], d["pred"], labels=labels, marked=[s == "train" for s in d["seen"]])
        self.map_title = self._map_title(w)
        set_title(self.wmap, self.map_title)
        mine = self.picked_die is not None and tuple(self.picked_die[:2]) == self.picked_wafer
        self.wmap.set_selected(tuple(self.picked_die[2:]) if mine else None)
        if self.view == "radius":
            self._draw_radius()
        elif self.view == "radius_all":
            self._select_radius_die()

    # ------------------------------------------------------------------ the Radius chart (W7)
    def act_set_view(self, view: str) -> None:
        """The Wafers page's chart: "map" (the wafer picked), "radius" (its dies against the wafer radius) or
        "radius_all" (every wafer's). Only the chart shown is drawn."""
        if view not in dict(VIEWS):
            raise KeyError(view)
        self.view = view
        self.view_seg.set(view)
        if view == "map":
            self.rchart.grid_remove()
            self.wmap.grid()
        else:
            self.wmap.grid_remove()
            self.rchart.grid()
            self._draw_radius()

    def _radius_wafers(self) -> List[Any]:
        r = self.result
        if r is None:
            return []
        if self.view == "radius_all":
            return [tuple(w["wafer"]) for w in r["wafers"] if w["kind"] != "none"]
        return [self.picked_wafer] if self.picked_wafer is not None else []

    def _draw_radius(self) -> None:
        from semlab.ui.widgets.onerender import OneRender
        from semlab.ui.widgets.radius import radius_counts, radius_points, radius_series
        ch = self.rchart
        wafers = self._radius_wafers()
        if self.result is None or not wafers:
            self.radius_pts = None
            self.radius_title = ""
            ch.clear()
            ch.set_title("")
            ch.set_empty_message("Predict to see the dies against the wafer radius" if self.result is None
                                 else "Select a wafer")
            return
        pts = self.radius_pts = radius_points(self.result["dies"], wafers, pj.SEEN_WORDS)
        pts["counts"] = radius_counts(pts)          # test_state's counts, made once (R-171)
        one = self.view == "radius"
        if not pts["x"]:
            self.radius_title = ""
            ch.clear()
            ch.set_title("")
            ch.set_empty_message("No die has a radius on the wafer (the csv has no WAFERRADIUS and no WAFERXREL / "
                                 "WAFERYREL)" if pts["no_radius"] else "No prediction on this wafer")
            return
        n_w = len(set(pts["groups"]))
        self.radius_title = ("%s: predicted TEM per die against the wafer radius" % wafer_label(*wafers[0]) if one
                             else "Every wafer (%d): predicted TEM per die against the wafer radius" % n_w)
        s = radius_series(pts)
        pts["die_of"] = s["die_of"]
        r = OneRender(ch)
        r.set_data(s["x"], s["y"], groups=s["groups"], labels=s["labels"], marker=s["marker"],
                   marker_names=s["marker_names"], y_names=s["y_names"])
        r.set_title(self.radius_title)
        r.done()
        self._select_radius_die()

    def _select_radius_die(self) -> None:
        pts = self.radius_pts
        if pts is None or self.view == "map":
            return
        key = self.picked_die
        i = pts["keys"].index(key) if key is not None and key in pts["keys"] else None
        self.rchart.set_selected([] if i is None else [i])

    def _radius_die_clicked(self, payload: Any) -> None:
        """A die picked on the Radius chart: its wafer in the list (all wafers) and the die on the wafer map."""
        from semlab.ui.widgets.radius import die_of_pick
        pts = self.radius_pts
        i = die_of_pick(pts, payload)          # a TEM diamond is a pick of its die (E-493)
        if i is None:
            return
        key = pts["keys"][i]
        self.picked_die = key
        wafer = (key[0], key[1])
        if wafer != self.picked_wafer:
            self.act_select_wafer(wafer)          # draws the map of that wafer with the die selected
        else:
            self.wmap.set_selected((key[2], key[3]))
            self._select_radius_die()

    def _map_die_clicked(self, payload: Any) -> None:
        """A die picked on the wafer map: the same die on the Radius chart."""
        if self.picked_wafer is None or payload is None:
            return
        try:
            self.picked_die = (str(self.picked_wafer[0]), str(self.picked_wafer[1]), int(payload[0]), int(payload[1]))
        except (TypeError, ValueError, IndexError):
            return
        self._select_radius_die()

    def act_pick_die(self, die: Any) -> bool:
        """Tests and walks: pick (lot, wafer, x, y) as a click on the chart shown would."""
        key = (str(die[0]), str(die[1]), int(die[2]), int(die[3]))
        if self.view == "map":
            if (key[0], key[1]) != self.picked_wafer:
                self.act_select_wafer((key[0], key[1]))
            self._map_die_clicked((key[2], key[3]))
            self.wmap.set_selected((key[2], key[3]))
            return True
        pts = self.radius_pts
        if pts is None or key not in pts["keys"]:
            return False
        self._radius_die_clicked(pts["keys"].index(key))
        return True

    # ------------------------------------------------------------------ the output pane
    def act_set_page(self, page: str) -> None:
        if page not in dict(PAGES):
            raise KeyError(page)
        self.page = page
        self.page_seg.set(page)
        self._show_page()

    def _show_page(self) -> None:
        for k, pg in self.pages.items():
            if k == self.page:
                pg.grid(row=0, column=0, sticky="nsew")
            else:
                pg.grid_remove()
        if self.page == "output" and self.shown is None and self.shown_csv and self.result is not None:
            self.act_show_csv(self.shown_csv)

    def act_set_filters(self, only_tem: Optional[bool] = None, only_unseen: Optional[bool] = None) -> None:
        if only_tem is not None:
            self.only_tem.set(bool(only_tem))
        if only_unseen is not None:
            self.only_unseen.set(bool(only_unseen))
        self._apply_filters()

    def _apply_filters(self) -> None:
        """The two filters on the csv shown: a row mask from its arrays, no recomputation."""
        d = self.shown
        if self.result is None or d is None:
            return
        import numpy as np
        mask = None
        if self.only_tem.get():
            mask = np.asarray(d["has_tem"], dtype=bool)
        if self.only_unseen.get():
            u = np.asarray(d["unseen"], dtype=bool)
            mask = u if mask is None else (mask & u)
        idx = None if mask is None else np.flatnonzero(mask)
        rows = FrameRows(d["cols"], idx)
        self.out_table.set_rows(rows)
        n = len(rows)
        total = d["n"]
        self.shown_label.configure(text="{:,} of {:,} rows".format(n, total) if idx is not None
                                   else count(total, "row"))

    def act_sort_output(self, key: Optional[str], ascending: bool = True) -> None:
        self.out_table.sort_by(key, ascending)

    def act_save_output(self, folder: Optional[str] = None, split: Optional[str] = None) -> bool:
        """Save output...: the folder (asked; in a test `folder`), one file per csv (default) or one
        file; written in a thread job, the page stays usable."""
        r = self.result
        if r is None or self.saving:
            return False
        if split is not None:
            if split not in dict(SPLITS):
                raise KeyError(split)
            self.split_var.set(split)
        folder = self.app.ask_directory("Save the inference output into", folder)
        if not folder:
            return False
        self.saving = True
        self.save_paths = []
        self.save_written = []
        self.save_bar.configure(value=0.0)
        self.cancel_btn.state(["!disabled"])
        self.save_btn.state(["disabled"])
        self._save_text("Writing...")
        # the files put in place by the job; Cancel closes it, so the words name exactly the files on disk
        written = pj.SaveLedger()
        summary = pj.saved_summary(r, model=(self.info or {}).get("name", ""))
        self.app.jobs.submit(pj.save_output_job, list(r["files"]), folder, self.split_var.get(), written, summary,
                             name="Saving the inference output", key=self.job_key + ".save",
                             on_done=self._saved, on_error=self._save_failed, on_progress=self._save_progress,
                             on_cancel=lambda: self._save_ended(self._cancel_words(written.close())))
        return True

    def _cancel_words(self, written: List[str]) -> str:
        """What a cancelled save left: the whole files it wrote, by name (contracts 1.6: whole files only)."""
        self.save_written = list(written)
        self.save_paths = list(written)
        n = len(self.result["files"]) if self.result else 0
        if self.split_var.get() == "one":
            return "Cancelled: predictions.csv was not written."
        if not written:
            return "Cancelled: no file was written."
        names = [os.path.basename(p) for p in written]
        shown = ", ".join(names[:3]) + (" and %d more" % (len(names) - 3) if len(names) > 3 else "")
        return "Cancelled: %d of %d files written whole (%s); the others were not written." % (len(names), n, shown)

    def _save_text(self, text: str) -> None:
        self.save_summary = text
        self.save_label.configure(text=text)
        if text:
            self.save_label.grid()
        else:
            self.save_label.grid_remove()

    def _save_progress(self, frac: Optional[float], text: str) -> None:
        if frac is not None:
            self.save_bar.configure(value=float(frac))
        self.save_progress_text = text or ""
        if text:
            self._save_text(text)

    def _save_ended(self, text: str) -> None:
        self.saving = False
        self.cancel_btn.state(["disabled"])
        self.save_btn.state(["!disabled"])
        self._save_text(text)

    def _save_failed(self, exc: BaseException, text: str) -> None:
        self._save_ended("Not saved: %s" % exc)

    def _saved(self, s: Dict[str, Any]) -> None:
        self.save_paths = list(s["paths"])
        self.save_written = list(s["paths"])
        self.save_bar.configure(value=1.0)
        r = self.result
        data = [p for p in s["paths"] if os.path.basename(p) != pj.SUMMARY_NAME]
        text = pj.summary_text(r["counts"], written=len(data)) if r is not None else ""
        if len(data) < len(s["paths"]):
            text += " (and %s)" % pj.SUMMARY_NAME
        # the folder by its last two parts: the whole path took two more lines of a 1280 window (walk2);
        # the toast names it whole and opens it
        tail = os.path.join(*[p for p in os.path.normpath(s["folder"]).split(os.sep)[-2:] if p])
        self._save_ended("%s, in ...%s%s" % (text, os.sep, tail))
        folder = s["folder"]
        self.app.toast("Inference output saved in %s" % folder, "Open folder", lambda: self.act_open_folder(folder),
                       kind="ok")

    def act_cancel_save(self) -> None:
        self.app.jobs.cancel_key(self.job_key + ".save")

    def act_open_folder(self, folder: str) -> None:
        """The toast's action: the folder in the file manager (never from a test: D-18)."""
        self.opened = folder
        if getattr(self.app, "test_mode", False) or getattr(self.app, "offscreen", False):
            return
        try:
            os.startfile(folder)     # type: ignore[attr-defined]   Windows
        except (AttributeError, OSError):
            pass

    def act_open_alignment(self) -> None:
        if self.on_open_alignment is not None and self.info is not None:
            self.on_open_alignment(self.target, self.info)

    def act_apply_recipe(self) -> bool:
        """"Apply recipe <name> to these csv": the Image features tab, step 5, with the recipe and the refused csv chosen."""
        if not self.recipe_name or not self.recipe_csv:
            return False
        tab = self.app.tab("imgfeat")
        self.app.select_tab("imgfeat")
        return bool(tab.recipe.act_prepare(self.recipe_name, list(self.recipe_csv)))

    def act_open_names(self) -> Any:
        """Open Names... (ui.md 3) with the refused csv in its preview."""
        return self.app.open_names(csv=self.names_csv or None)

    # ------------------------------------------------------------------ test hook
    def page_state(self) -> Dict[str, Any]:
        """The test hook's view of the page (never named `state`: a ttk widget method)."""
        r = self.result
        rows = self.out_table.rows
        return {
            "model": self.info["name"] if self.info else None, "target": self.target,
            "target_label": self.target_var.get(), "area_text": self.__dict__.get("_full_lines", {}).get(
                str(self.area_label), str(self.area_label.cget("text"))),
            "running": self.running, "message": self.message, "fix": self.fix, "members_note": self.members_note,
            # D-48: the target's Rows condition asked and predicted; the note when it is not the model's
            "where": dict(self.asked_where), "predicted_where": dict(r.get("where") or {}) if r else None,
            "where_note": next((w for w in (r["warnings"] if r else []) if w.startswith("The model was trained on ")),
                               ""),
            "recipe_button": (self.recipe_btn.cget("text") if self.recipe_btn.grid_info() else ""),
            "rows_button": bool(self.rows_btn.grid_info()), "every_button": bool(self.every_btn.grid_info()),
            "score_line": r["score_line"] if r else "", "score": list(r["score"]) if r else [],
            "wafers": [{"wafer": tuple(w["wafer"]), "seen": w["seen"], "kind": w["kind"], "n_dies": w["n_dies"],
                        "outside": w["outside"], "rmse": w["rmse"], "note": w.get("note", "")}
                       for w in (r["wafers"] if r else [])],
            "left_out": [dict(x) for x in ((r.get("left_out") or []) if r else [])],
            "files_rows": [list(self.files_table.rows[i]) for i in range(len(self.files_table.rows))] if r else [],
            "picked_wafer": self.picked_wafer, "map_n": len(self.wmap._xi) if r else 0,
            "map_marked": int(sum(self.wmap._marked)) if r and self.wmap._marked is not None else 0,
            "page": self.page, "counts": dict(r["counts"]) if r else {},
            "columns": [c.title for c in self.out_table.columns] if r else [],
            "tinted": [c.title for c in self.out_table.columns if c.tint] if r else [],
            "n_shown": len(rows) if r else 0, "view_len": self.out_table.view_len(),
            "only_tem": bool(self.only_tem.get()), "only_unseen": bool(self.only_unseen.get()),
            "sort": self.out_table.sort, "saving": self.saving, "save_summary": self.save_summary,
            "save_paths": list(self.save_paths), "split": self.split_var.get(), "opened": self.opened,
            "warnings": list(r["warnings"]) if r else [],
            "files": [{k: f[k] for k in ("name", "rows", "dies", "tem_dies", "lo", "hi", "rmse", "rmse_dies",
                                         "unseen_rows", "tem_rows", "notes")} for f in (r["files"] if r else [])],
            "file_notes": [pj.file_note(f) for f in (r["files"] if r else [])],
            "files_shown": [r["files"][i]["name"] for i in getattr(self, "files_order", [])] if r else [],
            "map_title": getattr(self, "map_title", ""),
            # W7: the chart of the Wafers page and the Radius chart's points (O(1): counts, no point list)
            "view": self.view, "radius_title": self.radius_title, "picked_die": self.picked_die,
            "radius": dict(self.radius_pts["counts"], groups=len(set(self.radius_pts["groups"])),
                           no_radius=self.radius_pts["no_radius"], n_dies=self.radius_pts["n_dies"],
                           what=self.rchart.shown.what, left_out=list(self.rchart.shown.left_out),
                           selected=self.radius_pts["keys"].index(self.picked_die)
                           if self.picked_die in self.radius_pts["keys"] else None)
            if self.radius_pts is not None else None,
            "map_selected": self.wmap._selected if r else None,
            # the selected row's whole note under each table ("" and no room taken without one)
            "wafer_note": str(self.wafer_note.cget("text")) if self.wafer_note.winfo_manager() else "",
            "files_note": str(self.files_note.cget("text")) if self.files_note.winfo_manager() else "",
            "bar_two_lines": bool(self.bar_narrow and self.bar_narrow[0] and not self.bar_narrow[1]),
            "area_shown": str(self.area_label.cget("text")), "output_two_lines": bool(self.out_narrow),
            "shown_csv": self.shown_csv, "shown_rows": self.shown["n"] if self.shown else 0,
            "held_rows": self.shown["n"] if self.shown else 0, "whole": bool(r.get("whole")) if r else False,
            "save_written": list(self.save_written), "keep": r.get("keep") if r else None,
        }

    def output_frame(self) -> Any:
        """Every csv's inference output stacked, read back from the keep folder (tests compare a saved
        file with it; the page itself never holds more than the csv shown)."""
        return pj.whole_output(self.result["files"]) if self.result else None

    def destroy(self) -> None:
        for k in (".run", ".save", ".rows"):
            try:
                self.app.jobs.cancel_key(self.job_key + k)
            except Exception:  # noqa: BLE001 - closing
                pass
        root, self._keep_root = self._keep_root, None
        pj.drop_keep(root)
        super(PredictPage, self).destroy()


def _drop_job(ctx: Any, paths: Sequence[str]) -> int:
    """Thread job: remove earlier predictions' keep folders."""
    for p in paths:
        pj.drop_keep(p)
    return len(paths)
