"""PredictPage: a trained model applied to SEM data of the project (ui.md 8 "Predict", D-12, D-25, D-28).

One reusable page: Experiments opens it for a run, the Models tab will open it for a registered
version. It takes the model's description (`semlab.ui.predict_jobs.model_info`: the FinalModel as a
dict, its level, name, care area and TEM dataset) and shows

    Target [SEM data v]  care area (the model's)  [Predict]  progress
    the refusal or the notes (with "Open Alignment" when an alignment is missing)
    the score line split by SEEN ("unseen wafers with TEM: RMSE ..; training dies: .. (not validation)")
    [Wafers | Output]
      Wafers: the wafer list (wafer, trained (3 of 50 dies) | unseen, dies, outside the trained range,
              RMSE) left of the map of the selected wafer (training dies ringed)
      Output: the inference output in a VirtualTable (the file's own columns, then the added ones,
              tinted), "only dies with TEM", "only unseen wafers", Save output... (one file per csv |
              one file), a progress bar per file and Cancel, the summary line

Every computation is a thread job (semlab.ui.predict_jobs) keyed by the page; the table reads its rows
from the frame's column arrays (`FrameRows`), so 240,000 rows scroll without strings made in advance.
"""
import os
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui import predict_jobs as pj
from semlab.ui.project import carearea_text, wafer_label, xy_label
from semlab.ui.words import count
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.virtualtable import Column, VirtualTable

ADDED_TINT = "#1d4ed8"       # the text of the columns the program added (D-28: told from the file's own)
AMBER = "#b54708"
PAGES = [("wafers", "Wafers"), ("output", "Output")]
SPLITS = [("source", "one file per csv"), ("one", "one file")]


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
        self._build()

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        P = theme.px
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, sticky="ew")
        ttk.Label(bar, text="Target").pack(side="left")
        self.target_var = tk.StringVar(value="")
        self.target_cb = ttk.Combobox(bar, textvariable=self.target_var, state="readonly", width=28)
        self.target_cb.pack(side="left", padx=(P(4), P(10)))
        self.target_cb.bind("<<ComboboxSelected>>", lambda e: self._target_picked())
        self.area_label = ttk.Label(bar, text="", style="Muted.TLabel")
        self.area_label.pack(side="left")
        self.predict_btn = ttk.Button(bar, text="Predict", style="Accent.TButton", width=-4,
                                      command=lambda: self.act_predict())
        self.predict_btn.pack(side="left", padx=(P(10), 0))
        self.bar = ttk.Progressbar(bar, mode="determinate", maximum=1.0, length=P(110))
        self.bar.pack(side="left", padx=(P(8), 0))
        self.progress_label = ttk.Label(bar, text="", style="Muted.TLabel")
        self.progress_label.pack(side="left", padx=(P(6), 0))
        msg = ttk.Frame(self)
        msg.grid(row=1, column=0, sticky="ew")
        msg.columnconfigure(0, weight=1)
        self.msg_frame = msg
        self.msg_label = ttk.Label(msg, text="", style="Muted.TLabel", justify="left")
        self.msg_label.grid(row=0, column=0, sticky="ew", pady=(P(4), 0))
        self._wrap(self.msg_label)
        self.align_btn = ttk.Button(msg, text="Open Alignment", width=-4, command=lambda: self.act_open_alignment())
        self.align_btn.grid(row=0, column=1, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        # the notes fold to the first one (at 1280x775 five notes took three lines and left the map
        # "Too small"; walk1 of W3-ui-tabs-c)
        self.notes = []                       # type: List[str]
        self.notes_open = False
        self.notes_btn = ttk.Button(msg, text="", style="Small.TButton", width=-4,
                                    command=lambda: self.act_show_notes(not self.notes_open))
        self.notes_btn.grid(row=0, column=2, sticky="ne", padx=(P(6), 0), pady=(P(4), 0))
        self.notes_btn.grid_remove()
        msg.grid_remove()
        self.score_label = ttk.Label(self, text="", justify="left")
        self.score_label.grid(row=2, column=0, sticky="ew", pady=(P(4), 0))
        self._wrap(self.score_label)
        self.score_label.grid_remove()
        sw = ttk.Frame(self)
        sw.grid(row=3, column=0, sticky="ew", pady=(P(4), P(4)))
        self.page_seg = Segmented(sw, PAGES, value=self.page, on_change=lambda v: self.act_set_page(v))
        self.page_seg.pack(side="left")
        self.counts_label = ttk.Label(sw, text="", style="Muted.TLabel")
        self.counts_label.pack(side="left", padx=(P(10), 0))
        host = ttk.Frame(self)
        host.grid(row=4, column=0, sticky="nsew")
        host.columnconfigure(0, weight=1)
        host.rowconfigure(0, weight=1)
        self.pages = {k: ttk.Frame(host) for k, _ in PAGES}
        self._build_wafers(self.pages["wafers"])
        self._build_output(self.pages["output"])
        self._show_page()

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
        pg.columnconfigure(0, weight=0, minsize=P(450))
        pg.columnconfigure(1, weight=1)
        pg.rowconfigure(0, weight=1)
        cols = [Column("wafer", "Wafer", width=P(100)), Column("seen", "Seen", width=P(160)),
                Column("dies", "Dies", width=P(40), anchor="e"),
                Column("outside", "Outside", width=P(66), anchor="e", fmt=_pct, color=_amber),
                Column("rmse", "RMSE", width=P(58), anchor="e", fmt=_num)]
        self.wafer_table = VirtualTable(pg, cols, jobs=self.app.jobs, show_filter=False, selectmode="browse",
                                        on_select=self._wafer_clicked, empty_text="Predict to see the wafers",
                                        job_name="Predict wafers")
        self.wafer_table.grid(row=0, column=0, sticky="nsew")
        self.wmap = WaferMap(pg, width=P(320), height=P(220))
        self.wmap.grid(row=0, column=1, sticky="nsew", padx=(P(8), 0))
        self.wmap.set_empty_message("Select a wafer")

    def _build_output(self, pg: Any) -> None:
        P = theme.px
        pg.columnconfigure(0, weight=1)
        pg.rowconfigure(3, weight=1)
        a = ttk.Frame(pg)
        a.grid(row=0, column=0, sticky="ew")
        ttk.Checkbutton(a, text="only dies with TEM", variable=self.only_tem,
                        command=lambda: self._apply_filters()).pack(side="left")
        ttk.Checkbutton(a, text="only unseen wafers", variable=self.only_unseen,
                        command=lambda: self._apply_filters()).pack(side="left", padx=(P(10), 0))
        self.shown_label = ttk.Label(a, text="", style="Muted.TLabel")
        self.shown_label.pack(side="left", padx=(P(10), 0))
        # the saving controls share the filters' line: at 1280x775 a second line left the table no rows
        b = a
        self.save_btn = ttk.Button(b, text="Save output...", width=-4, command=lambda: self.act_save_output())
        self.save_btn.pack(side="left", padx=(P(16), 0))
        for value, text in SPLITS:
            ttk.Radiobutton(b, text=text, value=value, variable=self.split_var).pack(side="left", padx=(P(8), 0))
        self.save_bar = ttk.Progressbar(b, mode="determinate", maximum=1.0, length=P(100))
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
        self.area_label.configure(text="%s (the model's)   %s model, %d feature%s" % (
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
        self.running = True
        self.result = None
        self._clear()
        self._set_message("", "")
        self.bar.configure(value=0.0)
        self.progress_label.configure(text="Predicting...")
        self.app.jobs.submit(pj.predict_job, self.app.ws, self.app.tables, self.app.tem_cache, dict(self.info),
                             self.target, name="Predicting with %s" % self.info["name"], key=self.job_key + ".run",
                             on_done=self._predicted, on_error=self._failed, on_progress=self._progress,
                             on_cancel=lambda: self._stopped())
        return True

    def _progress(self, frac: Optional[float], text: str) -> None:
        if frac is not None:
            self.bar.configure(value=float(frac))
        self.progress_label.configure(text=text or "")

    def _stopped(self) -> None:
        self.running = False
        self.progress_label.configure(text="")

    def _failed(self, exc: BaseException, text: str) -> None:
        self.running = False
        self.bar.configure(value=0.0)
        self.progress_label.configure(text="")
        if isinstance(exc, pj.Refused):
            self._set_message(exc.text, exc.fix)
        else:
            self._set_message("The prediction failed: %s" % exc, "")

    def _set_message(self, text: str, fix: str) -> None:
        self.message = text
        self.fix = fix
        self.msg_label.configure(text=text, style="CardError.TLabel" if fix or (text and self.result is None)
                                 else "CardMuted.TLabel")
        if fix == "alignment":
            self.align_btn.grid()
        else:
            self.align_btn.grid_remove()
        if text:
            self.msg_frame.grid()
        else:
            self.msg_frame.grid_remove()

    def _clear(self) -> None:
        self.wafer_table.set_rows([])
        self.wmap.clear()
        self.wmap.set_empty_message("Select a wafer")
        self.out_table.set_rows([])
        self.score_label.configure(text="")
        self.score_label.grid_remove()
        self.counts_label.configure(text="")
        self.shown_label.configure(text="")
        self.picked_wafer = None
        self.notes = []
        self.notes_btn.grid_remove()

    def _predicted(self, r: Dict[str, Any]) -> None:
        if r["sem_key"] != self.target:
            return
        self.running = False
        self.result = r
        self.bar.configure(value=1.0)
        self.progress_label.configure(text="")
        self.notes = list(r["warnings"])
        self._fill_notes()
        self.score_label.configure(text=r["score_line"])
        self.score_label.grid()
        self.counts_label.configure(text=pj.summary_text(r["counts"]))
        self.wafer_table.set_rows([[wafer_label(*w["wafer"]), w["seen"], w["n_dies"], w["outside"], w["rmse"]]
                                   for w in r["wafers"]])
        self.wafer_table.fit_columns()
        # the output: the file's own columns, then the added ones (tinted)
        added = set(r["added"])
        cols = [Column(str(c), str(c), width=theme.px(90), tint=ADDED_TINT if c in added else None,
                       anchor="e" if c in added and c not in ("STRUCTURE", "SEEN", "SOURCE", "MODEL", "LEVEL") else "w")
                for c in r["columns"]]
        self.out_table.set_columns(cols)
        self._apply_filters()
        self.out_table.fit_columns(sample=200)
        first = next((i for i, w in enumerate(r["wafers"]) if w["kind"] == "unseen"), 0)
        if r["wafers"]:
            self.act_select_wafer(r["wafers"][first]["wafer"])
        if self.on_done_hook is not None:
            self.on_done_hook(r)

    on_done_hook = None   # type: Optional[Callable[[Dict[str, Any]], None]]

    def _fill_notes(self) -> None:
        notes = self.notes
        if not notes:
            self._set_message("", "")
            self.notes_btn.grid_remove()
            return
        if self.notes_open or len(notes) == 1:
            text = "\n".join(notes)
        else:
            text = "%d notes. %s" % (len(notes), notes[0])
        self._set_message(text, "")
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
        d = self.result["dies"].get(self.picked_wafer)
        if d is None or not len(d["x"]):
            self.wmap.clear()
            self.wmap.set_empty_message("No prediction on this wafer")
            return
        labels = []
        for x, y, p, t, s in zip(d["x"], d["y"], d["pred"], d["tem"], d["seen"]):
            lab = "%s %s: predicted %s" % (xy_label(int(x), int(y)), pj.SEEN_WORDS.get(s, s), _num(p))
            if t == t:
                lab += ", TEM %s, residual %s" % (_num(t), _num(t - p))
            labels.append(lab)
        self.wmap.set_dies(d["x"], d["y"], d["pred"], labels=labels, marked=[s == "train" for s in d["seen"]])
        # short: at 1280 "(trained (12 of 25 dies)); ringed: training dies" was cut (walk4); the list says it
        self.wmap.set_title("%s: predicted TEM per die%s" % (
            wafer_label(*w["wafer"]), "; marked: training dies" if w["kind"] == "trained" else " (%s wafer)" % w["kind"]))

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

    def act_set_filters(self, only_tem: Optional[bool] = None, only_unseen: Optional[bool] = None) -> None:
        if only_tem is not None:
            self.only_tem.set(bool(only_tem))
        if only_unseen is not None:
            self.only_unseen.set(bool(only_unseen))
        self._apply_filters()

    def _apply_filters(self) -> None:
        """The two filters on the output: a row mask from the result's arrays, no recomputation."""
        r = self.result
        if r is None:
            return
        import numpy as np
        mask = None
        if self.only_tem.get():
            mask = np.asarray(r["has_tem"], dtype=bool)
        if self.only_unseen.get():
            u = np.asarray(r["unseen"], dtype=bool)
            mask = u if mask is None else (mask & u)
        idx = None if mask is None else np.flatnonzero(mask)
        rows = FrameRows(r["cols"], idx)
        self.out_table.set_rows(rows)
        n = len(rows)
        total = r["counts"]["rows"]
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
        self.save_bar.configure(value=0.0)
        self.cancel_btn.state(["!disabled"])
        self.save_btn.state(["disabled"])
        self._save_text("Writing...")
        self.app.jobs.submit(pj.save_output_job, r["frame"], folder, self.split_var.get(),
                             name="Saving the inference output", key=self.job_key + ".save",
                             on_done=self._saved, on_error=self._save_failed, on_progress=self._save_progress,
                             on_cancel=lambda: self._save_ended("Cancelled: the files written before stay whole; "
                                                                "the others were not written."))
        return True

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
        self.save_bar.configure(value=1.0)
        r = self.result
        text = pj.summary_text(r["counts"], written=len(s["paths"])) if r is not None else ""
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

    # ------------------------------------------------------------------ test hook
    def page_state(self) -> Dict[str, Any]:
        """The test hook's view of the page (never named `state`: a ttk widget method)."""
        r = self.result
        rows = self.out_table.rows
        return {
            "model": self.info["name"] if self.info else None, "target": self.target,
            "target_label": self.target_var.get(), "area_text": self.area_label.cget("text"),
            "running": self.running, "message": self.message, "fix": self.fix,
            "score_line": r["score_line"] if r else "", "score": list(r["score"]) if r else [],
            "wafers": [{"wafer": tuple(w["wafer"]), "seen": w["seen"], "kind": w["kind"], "n_dies": w["n_dies"],
                        "outside": w["outside"], "rmse": w["rmse"]} for w in (r["wafers"] if r else [])],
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
        }

    def output_frame(self) -> Any:
        """The inference output as computed (tests compare a saved file with it)."""
        return self.result["frame"] if self.result else None

    def destroy(self) -> None:
        try:
            self.app.jobs.cancel_key(self.job_key + ".run")
        except Exception:  # noqa: BLE001 - closing
            pass
        super(PredictPage, self).destroy()
