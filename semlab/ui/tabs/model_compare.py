"""The Model tab's page "Compare with image features" (W11-ui-recipe D, D-58, requirement R4; wireframe
docs/wireframes/recipe/round-1, page "Model > Compare with image features").

Left: the comparison's setup (the validation, LODO or LOWO, chosen here and not defaulted; the csv features A; "Also run both
(C)"; whether the ROIs were chosen on this TEM; Compare and Cancel, with what is missing said) and the pairs (a csv feature and
the image feature that replaces it in B, each image feature with its screen r; the default pairs the check feature with the
image feature of the highest screen r). Right: the variants (A, B, C: features, RMSE and R2 each with its interval; the rows
every variant ran on said once above it), B minus A per fold as a bar chart (blue: the lower RMSE, orange: the higher) with how
many folds improved of how many, and the sentence of semlab.ml.compare (with the TEM warning when it applies).

The three runs are one background job (thread; `compare_with_images` runs them one after another, A, B, C) and are kept as three
experiments of one comparison group (`semlab.ui.compare_jobs.save_group`: a tag and `data["comparison"]`; A and B also linked
as a pair). Each variant uses exactly the features listed: no selection (the user chose them).

Nothing changes size when a result arrives, a run starts or the context changes: every part has its room from the start.

page_state() keys: scheme, features_a (ticked csv features), csv_features, image_features [(feature, r)], pairs [(csv,
image)], add, roi_on_tem, running, progress, missing (the words of what Compare lacks), buttons {name: (enabled, why)},
rows [(variant, features, RMSE, R2)], rows_said (the n sentence), chart {"labels", "values"}, chart_note, sentence,
warning, exp_ids, group, message, screen (the screen r read: bool).
test_action names (act_<name>): set_scheme(value), set_features(names), set_pair(csv, image), clear_pairs, set_add(on),
set_roi_on_tem(on), compare, cancel, open_experiments.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import compare_jobs as cj
from semlab.ui import theme
from semlab.ui.widgets.card import Card, card_gap
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.searchlist import SearchList
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.tooltip import Tooltip
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable

LEFT_WIDTH = 270
SHORT_HEIGHT = 560      # the page's height below which the chart keeps the legend's room: 525 real px at 1280x775, 830 at 1920x1080
LEGEND_WORDS = "Blue: the variant's RMSE is lower than A's. Orange: higher."
NONE_CHOICE = "(none)"
BETTER = "#0072B2"
WORSE = "#D55E00"


def _short(name: str) -> str:
    from semlab.ui.tabs.posfeat_page import short_name
    return short_name(name)


class ComparePage(object):
    def __init__(self, tab: Any, parent: Any) -> None:
        self.tab = tab
        self.app = tab.app
        self.frame = parent
        self.scheme = None              # type: Optional[str]
        self.add = True
        self.roi_on_tem = True
        self.pairs = []                 # type: List[Tuple[str, str]]
        self.r_of = {}                  # type: Dict[str, float]
        self.screen_key = None          # type: Any
        self.screen_busy = False
        self.running = False
        self.handle = None              # type: Any
        self.progress_words = "No comparison yet."
        self._fold_words = ""
        self.fraction = 0.0
        self.result = None              # type: Optional[Dict[str, Any]]
        self.result_key = None          # type: Any
        self.message = ""
        self.shown = False
        self.which = "B"                # the chart: B minus A, or C minus A
        self._why = {}                  # type: Dict[str, str]
        self._img_labels = {}           # type: Dict[str, str]
        self.csv_features = []          # type: List[str]
        self.image_features = []        # type: List[str]
        self._build()

    # ===================================================================================== layout
    def _build(self) -> None:
        P = theme.px
        f = self.frame
        f.columnconfigure(0, weight=0, minsize=P(LEFT_WIDTH))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        gap = card_gap()
        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, gap))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=0)
        left.rowconfigure(1, weight=1)
        # --- the setup
        c = self.setup_card = Card(left, title="Comparison setup")
        c.grid(row=0, column=0, sticky="nsew")
        b = c.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(2, weight=1)
        row = ttk.Frame(b)
        row.grid(row=0, column=0, sticky="ew")
        ttk.Label(row, text="Validation").pack(side="left")
        self.scheme_seg = Segmented(row, [("LODO", "LODO"), ("LOWO", "LOWO")], value=None,
                                    on_change=lambda v: self.act_set_scheme(v))
        self.scheme_seg.pack(side="left", padx=(P(6), 0))
        ttk.Label(b, text="csv features (A)").grid(row=1, column=0, sticky="w", pady=(P(4), 0))
        self.feature_list = SearchList(b, checkable=True, height=3, on_checked=lambda keys: self._features_changed())
        self.feature_list.grid(row=2, column=0, sticky="nsew")
        self.add_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(b, text="Also run both (C)", variable=self.add_var,
                        command=lambda: self.act_set_add(self.add_var.get())).grid(row=3, column=0, sticky="w",
                                                                                    pady=(P(3), 0))
        self.roi_var = tk.BooleanVar(value=True)
        self.roi_cb = ttk.Checkbutton(b, text="The ROIs were chosen on this TEM", variable=self.roi_var,
                                      command=lambda: self.act_set_roi_on_tem(self.roi_var.get()))
        self.roi_cb.grid(row=3, column=0, sticky="e", pady=(P(3), 0))     # beside "Also run both": one row
        Tooltip(self.roi_cb, lambda e=None: "Tick it when the ROI set came from a screen of the image features against this "
                                            "TEM over the wafers validated on: the same TEM then chose the features and "
                                            "scores them, and the sentence says so.")
        bar = ttk.Frame(b)
        bar.grid(row=5, column=0, sticky="ew", pady=(P(4), 0))
        self.compare_btn = ttk.Button(bar, text="Compare", style="Accent.TButton", width=-4,
                                      command=lambda: self.act_compare())
        self.compare_btn.pack(side="left")
        self.cancel_btn = ttk.Button(bar, text="Cancel", width=-4, command=lambda: self.act_cancel())
        self.cancel_btn.pack(side="left", padx=(P(4), 0))
        self.progress = ttk.Progressbar(bar, mode="determinate", maximum=1.0)
        self.progress.pack(side="left", fill="x", expand=True, padx=(P(8), 0))
        self.compare_tip = Tooltip(self.compare_btn, lambda e=None: self._why.get("compare") or None)
        self.missing_label = CutLabel(b, text=self.progress_words, lines=1, style="Muted.TLabel")
        self.progress_label = self.missing_label     # one room: what is missing, else the progress words
        self.missing_label.grid(row=6, column=0, sticky="ew", pady=(P(3), 0))
        # --- the pairs
        p = self.pairs_card = Card(left, title="Pairs: csv feature to image feature")
        p.grid(row=1, column=0, sticky="nsew", pady=(gap, 0))
        pb = p.body
        pb.columnconfigure(1, weight=1)
        pb.rowconfigure(3, weight=1)
        ttk.Label(pb, text="csv feature").grid(row=0, column=0, sticky="w")
        self.csv_var = tk.StringVar(value="")
        self.csv_cb = ttk.Combobox(pb, textvariable=self.csv_var, state="readonly", width=14)
        self.csv_cb.grid(row=0, column=1, sticky="ew", padx=(P(4), 0))
        ttk.Label(pb, text="image feature").grid(row=1, column=0, sticky="w", pady=(P(3), 0))
        self.img_var = tk.StringVar(value="")
        self.img_cb = ttk.Combobox(pb, textvariable=self.img_var, state="readonly", width=14)
        self.img_cb.grid(row=1, column=1, sticky="ew", padx=(P(4), 0), pady=(P(3), 0))
        pr = ttk.Frame(pb)
        pr.grid(row=0, column=2, rowspan=2, sticky="n", padx=(P(6), 0))
        self.pair_btn = ttk.Button(pr, text="Pair", width=-4, command=lambda: self._pair_clicked())
        self.pair_btn.pack(side="top", fill="x")
        self.unpair_btn = ttk.Button(pr, text="Remove", width=-4, command=lambda: self._unpair_clicked())
        self.unpair_btn.pack(side="top", fill="x", pady=(P(3), 0))
        pcols = [Column("csv", "csv feature", width=P(110)), Column("img", "image feature", width=P(110)),
                 Column("r", "screen r", width=P(56), anchor="e")]
        self.pair_table = VirtualTable(pb, pcols, jobs=self.app.jobs, selectmode="browse", show_filter=False,
                                       job_name="Pairs", empty_text="No pair yet. The default pairs the check feature with "
                                       "the image feature of highest screen r.")
        self.pair_table.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(P(3), 0))
        self.pair_table.fit_headers()
        self.pair_table.keep_filled("csv")
        # --- the right: variants, folds, sentence
        right = ttk.Frame(f)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        v = self.var_card = Card(right, title="Variants")
        v.grid(row=0, column=0, sticky="ew")
        self.open_btn = v.add_action("Open experiments", self.act_open_experiments)
        self.open_btn.configure(width=-4)
        vb = v.body
        vb.columnconfigure(0, weight=1)
        self.rows_label = CutLabel(vb, text="", lines=2, style="Muted.TLabel")
        self.rows_label.grid(row=0, column=0, sticky="ew")
        vcols = [Column("variant", "Variant", width=P(54)), Column("features", "Features", width=P(420), cut="middle"),
                 Column("rmse", "RMSE [95 %]", width=P(230), anchor="e"), Column("r2", "R2 [95 %]", width=P(240), anchor="e")]
        self.table = VirtualTable(vb, vcols, jobs=self.app.jobs, selectmode="browse", show_filter=False, job_name="Variants",
                                  empty_text="No comparison yet: A, B and C come here.")
        self.table.grid(row=1, column=0, sticky="ew", pady=(P(3), 0))
        self.table.fit_headers()
        self.table.keep_filled("features")
        self.table.configure(height=P(3 * 30 + 30))
        self.table.grid_propagate(False)
        # under the variants: the per-fold chart and the sentence side by side (the page has the tab's whole width)
        low = ttk.Frame(right)
        low.grid(row=1, column=0, sticky="nsew", pady=(gap, 0))
        low.columnconfigure(0, weight=1, uniform="lowcards")
        low.columnconfigure(1, weight=1, uniform="lowcards")
        low.rowconfigure(0, weight=1)
        fc = self.fold_card = Card(low, title="Per fold")
        fc.grid(row=0, column=0, sticky="nsew", padx=(0, gap))
        fb = fc.body
        fb.columnconfigure(0, weight=1)
        fb.rowconfigure(1, weight=1)
        # the choice of B or C in the card's title line: the note under it has the card's whole width ("x of y folds improved."
        # was cut beside the choice at 1280)
        self.which_seg = Segmented(fc.actions, [("B", "B minus A"), ("C", "C minus A")], value="B",
                                   on_change=lambda w: self.act_set_which(w))
        self.which_seg.pack(side="left")
        self.fold_note = CutLabel(fb, text="", style="Muted.TLabel")
        self.fold_note.grid(row=0, column=0, sticky="ew")
        from semlab.plot import BarChart
        self.chart = BarChart(fb, width=P(300), height=P(150))
        self.chart.grid(row=1, column=0, sticky="nsew", pady=(P(3), 0))
        self.chart.set_empty_message("No folds yet")
        Tooltip(self.chart, lambda e=None: LEGEND_WORDS)
        self.legend = CutLabel(fb, text=LEGEND_WORDS, lines=1,
                               style="Muted.TLabel")
        self.legend.grid(row=2, column=0, sticky="ew", pady=(P(2), 0))
        sc = self.sentence_card = Card(low, title="What it says")
        sc.grid(row=0, column=1, sticky="nsew")
        sc.body.columnconfigure(0, weight=1)
        self.sentence_label = CutLabel(sc.body, text="Nothing to say before a comparison is run.", lines=12)
        self.sentence_label.grid(row=0, column=0, sticky="new")
        self.warning_label = CutLabel(sc.body, text="", lines=6, style="CardError.TLabel")
        self.warning_label.grid(row=1, column=0, sticky="new", pady=(P(6), 0))
        self.frame.bind("<Configure>", lambda e=None: self._fit_short(), add="+")
        self._enable()

    def _fit_short(self) -> None:
        """A short tab (client 1280x775: the page is about 525 px high) gives the chart the legend's line and the rows words'
        second line, or it says "Too small" (R-74); the legend is then the chart's tooltip. Decided by the page's height only."""
        try:
            short = self.frame.winfo_height() < theme.px(SHORT_HEIGHT)
        except tk.TclError:
            return
        if short == getattr(self, "_short", None):
            return
        self._short = short
        P = theme.px
        if short:
            self.legend.grid_remove()
            self.rows_label.set_lines(1)
            self.table.configure(height=P(3 * 26 + 34))
        else:
            self.legend.grid()
            self.rows_label.set_lines(2)
            self.table.configure(height=P(3 * 30 + 30))

    # ===================================================================================== context
    def on_show(self) -> None:
        self.shown = True
        self.refresh()

    def on_hide(self) -> None:
        self.shown = False

    def context_changed(self) -> None:
        """The data at hand changed: the screen is read again and a result of another context goes."""
        self._drop_foreign()
        if self.shown:
            self.refresh()

    def _ctx_key(self) -> Any:
        st = self.app.state
        return (st.sem_dataset, st.tem_dataset, st.carearea, id(self.tab.prep))

    def _drop_foreign(self) -> None:
        """A result of another context is not shown (the panes never show another context's numbers, D11)."""
        if self.result is not None and not self.running and self._ctx_key() != self.result_key:
            self._clear_result()

    def _candidates(self) -> Tuple[List[str], List[str]]:
        cands = [f for f, _g in self.tab._candidates()]
        try:
            img = cj.image_position_features(cands)
        except Exception:  # noqa: BLE001 - semlab.data not loaded yet
            img = []
        return [f for f in cands if f not in img and not str(f).startswith("IMG_")], img

    def refresh(self) -> None:
        """The lists from the Model tab's candidates; the screen r of the image features read once for the context."""
        self._drop_foreign()
        csv, img = self._candidates()
        keep = [f for f in self.feature_list.checked() if f in csv]
        main = self.tab._main()
        self.feature_list.set_items([(f, f + ("   TEM" if f == main else ""), "") for f in csv], keep_state=True)
        if not self.feature_list.checked() and main in csv and not getattr(self, "_seeded", False):
            self._seeded = True
            self.feature_list.set_checked([main])
        elif keep:
            self.feature_list.set_checked(keep)
        self.csv_features = csv
        self.image_features = img
        self._fill_pair_choices()
        key = self._context_key(img)
        if img and key != self.screen_key and not self.screen_busy and self.tab.prep is not None:
            self._read_screen(key, img, csv)
        self._enable()

    def _context_key(self, img: Sequence[str]) -> Any:
        st = self.app.state
        return (st.sem_dataset, st.tem_dataset, st.carearea, tuple(sorted(img)), id(self.tab.prep))

    def _read_screen(self, key: Any, img: Sequence[str], csv: Sequence[str]) -> None:
        st = self.app.state
        if st.tem_dataset is None or self.tab.prep is None:
            return
        self.screen_busy = True
        main = self.tab._main()
        self.tab.submit(cj.screen_job, self.app.ws, self.app.tem_cache, self.tab.prep, st.sem_dataset, st.tem_dataset,
                        self.tab.setup["site_scope"], self.tab._excluded(), self.tab.img_set, list(img),
                        [main] if main else [], name="Reading the screen r of the image features", view="compare_screen",
                        on_done=lambda r, k=key: self._screen_done(k, r),
                        on_error=lambda e, t: self._screen_failed(e))

    def _screen_done(self, key: Any, r: Dict[str, Any]) -> None:
        self.screen_busy = False
        self.screen_key = key
        self.r_of = dict(r.get("r") or {})
        self._fill_pair_choices()
        self._default_pair()
        self._enable()

    def _screen_failed(self, exc: BaseException) -> None:
        self.screen_busy = False
        self.screen_key = None
        self._say("The screen r cannot be read: %s. Pairs can still be made by hand." % exc)

    # ===================================================================================== the pairs
    def _label_of(self, f: str) -> str:
        r = self.r_of.get(f)
        return "%s  (r %.2f)" % (_short(f), r) if r is not None else _short(f)

    def _fill_pair_choices(self) -> None:
        a = self.feature_list.checked()
        img = sorted(self.image_features, key=lambda f: -self.r_of.get(f, -1.0))
        self._img_labels = {self._label_of(f): f for f in img}
        self.img_cb.configure(values=list(self._img_labels))
        self.csv_cb.configure(values=a)
        if self.csv_var.get() not in a:
            self.csv_var.set(a[0] if a else "")
        if self.img_var.get() not in self._img_labels:
            self.img_var.set(next(iter(self._img_labels), ""))
        self.pairs = [(c, i) for c, i in self.pairs if c in a and i in self.image_features]
        self._fill_pairs()

    def _default_pair(self) -> None:
        """The check feature with the image feature of the highest screen r, when no pair is made yet."""
        main = self.tab._main()
        a = self.feature_list.checked()
        if self.pairs or not main or main not in a or not self.r_of:
            return
        best = [f for f in sorted(self.image_features, key=lambda f: -self.r_of.get(f, -1.0)) if f in self.r_of]
        if best:
            self.pairs = [(main, best[0])]
            self._fill_pairs()

    def _fill_pairs(self) -> None:
        self.pair_table.set_rows(ColumnSource([[c for c, _i in self.pairs], [_short(i) for _c, i in self.pairs],
                                               [("%.2f" % self.r_of[i]) if i in self.r_of else "" for _c, i in self.pairs]]))

    def _features_changed(self) -> None:
        self._fill_pair_choices()
        self._default_pair()
        self._enable()

    def _pair_clicked(self) -> None:
        self.act_set_pair(self.csv_var.get(), self._img_labels.get(self.img_var.get(), self.img_var.get()))

    def _unpair_clicked(self) -> None:
        sel = self.pair_table.selection()
        if sel and sel[0] < len(self.pairs):
            self.pairs.pop(sel[0])
            self._fill_pairs()
            self._enable()

    def act_set_pair(self, csv: str, image: str) -> bool:
        if csv not in self.feature_list.checked() or image not in self.image_features:
            return False
        self.pairs = [(c, i) for c, i in self.pairs if c != csv] + [(csv, image)]
        self._fill_pairs()
        self._enable()
        return True

    def act_clear_pairs(self) -> None:
        self.pairs = []
        self._fill_pairs()
        self._enable()

    # ===================================================================================== setup actions
    def act_set_scheme(self, value: str) -> bool:
        if value not in ("LODO", "LOWO"):
            return False
        self.scheme = value
        self.scheme_seg.set(value)
        self._enable()
        return True

    def act_set_features(self, names: Sequence[str]) -> bool:
        self.feature_list.set_checked([n for n in names if n in self.csv_features])
        self._features_changed()
        return True

    def act_set_add(self, on: bool) -> None:
        self.add = bool(on)
        self.add_var.set(bool(on))
        self._enable()

    def act_set_roi_on_tem(self, on: bool) -> None:
        self.roi_on_tem = bool(on)
        self.roi_var.set(bool(on))

    def act_set_which(self, which: str) -> None:
        self.which = which if which in ("B", "C") else "B"
        self.which_seg.set(self.which)
        self._draw_chart()

    def missing(self) -> str:
        if self.tab.prep is None or self.app.state.tem_dataset is None:
            return "Choose the SEM data, care area and TEM dataset."
        if not self.image_features_known():
            return "No image feature at the positions: compute them first."
        if self.scheme is None:
            return "Choose the validation: LODO or LOWO."
        if not self.feature_list.checked():
            return "Tick at least one csv feature (A)."
        if not self.pairs:
            return "Pair a csv feature with an image feature."
        return ""

    def image_features_known(self) -> bool:
        return bool(getattr(self, "image_features", []))

    def _enable(self) -> None:
        miss = self.missing() if self.tab.built else "Open the Model tab first."
        self._why["compare"] = miss
        ok = not miss and not self.running
        self.compare_btn.state(["!disabled"] if ok else ["disabled"])
        self.cancel_btn.state(["!disabled"] if self.running else ["disabled"])
        self.pair_btn.state(["!disabled"] if self.csv_var.get() and self.img_var.get() and not self.running else ["disabled"])
        self.unpair_btn.state(["!disabled"] if self.pairs and not self.running else ["disabled"])
        self.missing_label.configure(text=miss if (miss and not self.running) else self.progress_words)
        has = self.result is not None and bool(self.result.get("exp_ids"))
        self.open_btn.state(["!disabled"] if has else ["disabled"])

    # ===================================================================================== the run
    def act_compare(self) -> bool:
        if self.running or self.missing():
            return False
        st = self.app.state
        tab = self.tab
        cfg = tab._setup_dict(self.scheme, "STR")
        cfg["selection"] = {"method": "none", "n_features": None, "keep": [], "prune": False, "nested_rank": True}
        cfg["main_feature"] = None
        a = list(self.feature_list.checked())
        pairs = list(self.pairs)
        self._clear_result()
        self.result_key = self._ctx_key()
        self.running = True
        self.fraction = 0.0
        self._progress(0.0, "Building the modelling table")
        name = tab.name_var.get().strip() or tab.facts["next_name"]
        self.handle = tab.submit(
            cj.compare_job, self.app.ws, self.app.store, self.app.tem_cache, tab.prep, st.sem_dataset, st.tem_dataset,
            st.carearea, self.scheme, cfg, a, pairs, self.add, self.roi_on_tem, tab.setup["site_scope"], tab._excluded(),
            tab.img_set, name, "Comparison with image features: %s" % ", ".join(_short(i) for _c, i in pairs),
            (tab.facts or {}).get("tem_name", ""), int((tab.facts or {}).get("n_tem_values", 0)),
            str(getattr(tab.prep, "wafer_by", "ids") or "ids"), name="Comparing with image features", view="compare",
            on_done=self._done, on_error=self._failed, on_progress=lambda f, m: self._progress(f, m),
            on_cancel=self._cancelled)
        self._enable()
        return True

    def act_cancel(self) -> bool:
        if not self.running:
            return False
        h = self.handle
        if h is not None:
            h.cancel()
        return True

    def _progress(self, fraction: Optional[float], text: str) -> None:
        self.progress_words = text
        self.progress_label.configure(text=text)
        if fraction is not None:
            self.fraction = float(fraction)
            self.progress.configure(value=self.fraction)

    def _done(self, r: Dict[str, Any]) -> None:
        self.running = False
        self.handle = None
        self.result = r
        self.message = ""
        self._progress(1.0, "Done: %d rows, %d folds (%s)." % (r["n"], r["n_folds"], r["scheme"]))
        self._draw_result()
        self._enable()
        for v, eid in r["exp_ids"].items():
            if v != "group":
                self.app.bus.publish("experiments", kind="saved", exp_id=int(eid))
        self.tab.status("Comparison kept as experiments %s" % ", ".join(
            "#%d %s" % (e, v) for v, e in r["exp_ids"].items() if v != "group"), "ok")

    def _failed(self, exc: BaseException, text: str) -> None:
        self.running = False
        self.handle = None
        self.message = str(exc)
        self._progress(0.0, "The comparison failed.")
        self.sentence_label.configure(text="The comparison failed: %s" % exc)
        self._enable()

    def _cancelled(self) -> None:
        self.running = False
        self.handle = None
        self._progress(0.0, "Cancelled: nothing was kept.")
        self._enable()

    def _clear_result(self) -> None:
        self.result = None
        self.message = ""
        self.table.set_rows(ColumnSource([[], [], [], []]))
        self.rows_label.configure(text="")
        self.chart.clear()
        self.chart.set_empty_message("No folds yet")
        self._fold_words = ""
        self.fold_note.configure(text="")
        self.sentence_label.configure(text="Nothing to say before a comparison is run.")
        self.warning_label.configure(text="")
        self.fold_card.set_title("B minus A per fold")

    # ===================================================================================== the result
    def _draw_result(self) -> None:
        r = self.result
        if r is None:
            return
        rows = cj.variant_rows(r["table"])
        self.table.set_rows(ColumnSource([[x[i] for x in rows] for i in range(4)]))
        self.rows_label.configure(text=" ".join(r["words"][:1]) + (" %d rows were lost to it." % r["n_dropped"]
                                                                   if r["n_dropped"] and "lack one" not in r["words"][0] else ""))
        self.which_seg.set(self.which if ("diff_%s" % self.which) in r["fold_columns"] else "B")
        self.which = self.which_seg.value or "B"
        self._draw_chart()
        self.sentence_label.configure(text=r["sentence"])
        self.warning_label.configure(text=self._warning_text(r))

    @staticmethod
    def _warning_text(r: Dict[str, Any]) -> str:
        """The TEM warning, then the table's own warnings (the csv a mixed-unit collection multiplied by 1000 ...), in the
        one fixed room of the card (six lines, cut after a whole word, the whole in the tooltip)."""
        return "\n".join([x for x in [r["tem_warning"]] + ["- " + w for w in r.get("table_warnings") or []] if x])

    def _draw_chart(self) -> None:
        r = self.result
        if r is None:
            return
        col = "diff_%s" % self.which
        if col not in r["fold_columns"]:
            self.chart.show_message("The variant %s was not run." % self.which)
            return
        j = r["fold_columns"].index(col)
        from semlab.ui.tabs.model_jobs import group_label
        labels = [group_label(f[0]) for f in r["folds"]]
        values = [float(f[j]) for f in r["folds"]]
        colors = [BETTER if v < 0 else WORSE for v in values]
        improved = sum(1 for v in values if v < 0)
        self.chart.set_data(labels, values, colors=colors, horizontal=True, value_format="{:+.3f}")
        self.chart.set_title("")          # the card says it: its room goes to the bars
        self.fold_card.set_title("%s minus A per fold" % self.which)
        self._fold_words = "%d of %d folds improved." % (improved, len(values))
        self.fold_note.configure(text=self._fold_words)
        self.chart.set_axis_labels("RMSE difference", "")

    def act_open_experiments(self) -> bool:
        if self.result is None:
            return False
        self.app.select_tab("experiments")
        return True

    def _say(self, text: str) -> None:
        self.message = text
        self.tab.status(text, "warn")

    # ===================================================================================== test hook
    def chart_shown(self) -> Tuple[int, int]:
        """(bars shown, bars in all) of the fold chart: a chart that scrolls shows fewer than it holds."""
        tr = getattr(self.chart, "_tr", None)
        n = int(getattr(self.chart, "_n_cat", 0))
        if tr is None or n <= 0:
            return (0, n)
        first, last = self.chart._first_visible(tr)
        return (last - first + 1, n)

    def page_state(self) -> Dict[str, Any]:
        r = self.result
        rows = cj.variant_rows(r["table"]) if r else []
        j = None
        vals = []
        if r and ("diff_%s" % self.which) in r["fold_columns"]:
            j = r["fold_columns"].index("diff_%s" % self.which)
            vals = [float(f[j]) for f in r["folds"]]
        return {
            "scheme": self.scheme, "features_a": list(self.feature_list.checked()),
            "csv_features": list(getattr(self, "csv_features", [])),
            "image_features": [(f, self.r_of.get(f)) for f in getattr(self, "image_features", [])],
            "pairs": list(self.pairs), "add": self.add, "roi_on_tem": self.roi_on_tem, "running": self.running,
            "progress": self.progress_words, "missing": self.missing() if self.tab.built else "", "screen": bool(self.r_of),
            "buttons": {"compare": (not self.compare_btn.instate(["disabled"]), self._why.get("compare", "")),
                        "cancel": (not self.cancel_btn.instate(["disabled"]), "")},
            "rows": rows, "rows_said": str(self.rows_label.cget("text")), "n": r["n"] if r else None,
            "table": [list(x) for x in r["table"]] if r else [],
            "chart": {"labels": [str(f[0]) for f in r["folds"]] if r else [], "values": vals, "which": self.which},
            "chart_note": getattr(self, "_fold_words", ""),
            "cut": [n for n, w in (("fold_note", self.fold_note), ("sentence", self.sentence_label),
                                   ("warning", self.warning_label), ("rows", self.rows_label)) if w.is_cut()],
            "chart_shown": self.chart_shown(), "sentence": r["sentence"] if r else "",
            "warning": r["tem_warning"] if r else "", "table_warnings": list(r.get("table_warnings") or []) if r else [],
            "warning_shown": self._warning_text(r) if r else "", "exp_ids": dict(r["exp_ids"]) if r else {},
            "message": self.message,
        }
