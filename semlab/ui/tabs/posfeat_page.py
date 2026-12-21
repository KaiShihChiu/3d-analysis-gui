"""The Images tab's page "Position features" (W8-ui-position-features part C; D-50 part C, D-51, D-53, D-55).

One csv (the selected folder's) and one care area at a time:

- the mean structure of the care area at its stored refined points, large, the best point marked at its middle; the
  user draws named ROI boxes on it (a drag in Draw mode), names a reference ROI, asks for the differences and ratios of
  every two; "Keep ROI set" keeps them for the care area (`set_roi_set`, in nm against the best point along the csv's
  axes: `roi_from_pixels`, the unit from the stored placement's `unit_nm`);
- "Compute features" runs `position_features` over the csv's sites and the channels ticked (the images read in a
  thread job with progress, the features in the process pool; Cancel stops both) and keeps the table
  (`set_position_features`); refused with the proof's words while no placement proof is accepted
  (`placement_accepted`, D-51); a kept table that no longer holds says what changed (the placement, the ROI set, the
  refinement, an image);
- the correlation table of the image features against the csv's own features (`correlation_table`, a process job)
  and the jump table (`jump_table`: a feature that follows the image and not the structure), each a VirtualTable with
  fixed columns, one shown at a time.

Every region has its room from the start and keeps it (D-55); nothing lies over the picture but the ROI boxes and the
best point's mark.
"""
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence

from semlab.ui import posfeat_jobs as fj
from semlab.ui import theme
from semlab.ui.widgets import hscroll
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.tooltip import Tooltip

ROI_COLOURS = ("#e8590c", "#2f9e44", "#1971c2", "#ae3ec9", "#f08c00", "#0c8599", "#c2255c", "#5c940d")
BEST = (232, 89, 12)


def short_name(value: Any) -> str:
    """An image feature as its table shows it: without "IMG_" (the column is named "Image feature")."""
    text = str(value)
    if not text.startswith("IMG_"):
        return text
    channel, sep, rest = text[4:].partition("_")
    if not sep:
        return text[4:]
    from semlab.ui.images_jobs import channel_label     # the one shown channel name (D-59)
    return "%s_%s" % (channel_label(channel), rest)


def short_text(text: Any) -> str:
    """`short_name` for every image feature named inside a text (a list of features, a words line): the Model tab's lists
    show the channel as the Images tab does (SumEx, BSE, SE N); the stored names stay as they are (W11-ui-recipe E)."""
    import re
    return re.sub(r"IMG_[A-Za-z0-9]+_[A-Za-z0-9_]+", lambda m: short_name(m.group(0)), str(text))


def cell_tip(table: Any, e: Any) -> Optional[str]:
    """The whole name of the cell under the mouse when the table shows it cut, else no tip."""
    if e is None:
        return None
    at = table.cell_at(e.x, e.y)
    if at is None:
        # an empty table's text, cut to its width: whole here (W14-ui-small-fixes)
        whole = table.empty_whole() if getattr(table, "cut_empty", False) else ""
        return whole if whole and table.body.itemcget(table._msg_id, "text") != whole else None
    row, j = at
    col = table.columns[j]
    value = table._rows[row][j]
    return str(value) if table.cell_text(row, col.key) != col.fmt(value) else None


class PosFeatPage(object):
    """Built into the Images tab's main card (its page "posfeat"); the tab forwards `act_posfeat(<name>)` and its
    `test_state()["posfeat"]` is `page_state()`."""

    def __init__(self, tab: Any, parent: Any) -> None:
        self.tab = tab
        self.app = tab.app
        self.frame = parent
        self.did = None             # type: Optional[int]
        self.csv_name = ""
        self.book = None            # type: Optional[Dict[str, Any]]
        self.ca = None              # type: Optional[str]
        self.mean = None            # type: Optional[Dict[str, Any]]
        self.mean_error = ""
        self.rois = []              # type: List[tuple]     [(name, (c0, r0, c1, r1))] on the mean's picture
        self.reference = ""
        self.channels = []          # type: List[str]       ticked
        self.pf = None              # type: Any             the PositionFeatures computed here
        self.corr = None            # type: Any
        self.running = {}           # type: Dict[str, str]
        self.timing = {}            # type: Dict[str, float]
        self.shown = False
        self.dirty = False
        self.table_page = "corr"
        self.tem_meta = None        # type: Optional[Dict[str, Any]]   what the TEM table was made of (W9)
        self._tem_asked = (None, None)   # (the TEM, the Rows condition) the last table was asked for
        self.tem_res = None         # type: Optional[Dict[str, Any]]   its rows, text and numbers
        self.tem_dirty = False
        self.page_words = {"corr": "", "tem": "", "jump": ""}   # type: Dict[str, str]
        self._build()

    # ===================================================================================== layout
    def _build(self) -> None:
        P = theme.px
        f = self.frame
        # D-55 / E-532 at 1280 x 775 (125 %): the page is a band of the mean structure and the ROIs over the two tables
        # at the page's whole width (the tables beside the ROIs had 472 px: the first column read "int...e_mean")
        f.columnconfigure(0, weight=0, minsize=P(230))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(2, weight=1)
        bar = self.bar = ttk.Frame(f)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, P(3)))
        ttk.Label(bar, text="Care area").pack(side="left")
        self.ca_var = tk.StringVar()
        self.ca_cb = ttk.Combobox(bar, textvariable=self.ca_var, state="readonly", width=7)
        self.ca_cb.pack(side="left", padx=(P(3), P(6)))
        self.ca_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_carearea(self.ca_var.get()))
        self.ch_btn = ttk.Menubutton(bar, text="Channels", width=14)
        self.ch_menu = tk.Menu(self.ch_btn, tearoff=False)
        self.ch_btn.configure(menu=self.ch_menu)
        self.ch_btn.pack(side="left", padx=(0, P(6)))
        self._ch_vars = {}          # type: Dict[str, Any]
        ttk.Label(bar, text="Gray levels").pack(side="left")
        self.norm_var = tk.StringVar(value=fj.NORMS[0][1])
        self.norm_cb = ttk.Combobox(bar, textvariable=self.norm_var, state="readonly", width=22,
                                    values=[t for _k, t in fj.NORMS])
        self.norm_cb.pack(side="left", padx=(P(3), P(6)))
        self.contrast = fj.MEAN_CONTRAST_DEFAULT
        self.csv_label = CutLabel(bar, text="No csv: pick a folder linked to a csv", chars=14)
        self.csv_label.pack(side="left", fill="x", expand=True)
        # left: the mean structure and the ROIs
        left = self.left = ttk.Frame(f, width=P(230))
        left.grid(row=1, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        from semlab.ui.widgets.placeview import marked_image_class
        self.mean_view = marked_image_class()(left, width=P(230), height=P(120))
        self.mean_view.grid(row=0, column=0, sticky="nsew")
        self.mean_view.set_empty_message("The mean structure: refine the positions first (Place)")
        self.mean_view.set_title("Mean structure")
        self.mean_view.on_roi(self._roi_drawn)
        # beside it: the ROIs (their own column, as high as its controls)
        rois = self.roi_panel = ttk.Frame(f)
        rois.grid(row=1, column=1, sticky="nsew", padx=(P(8), 0))
        rois.columnconfigure(0, weight=1)
        r1 = ttk.Frame(rois)
        r1.grid(row=0, column=0, sticky="ew")
        ttk.Label(r1, text="ROI").pack(side="left")
        self.name_var = tk.StringVar(value="")
        self.name_entry = ttk.Entry(r1, textvariable=self.name_var, width=10)
        self.name_entry.pack(side="left", padx=(P(3), P(3)))
        self.draw_btn = ttk.Button(r1, text="Draw", width=-4, command=lambda: self.act_draw())
        self.draw_btn.pack(side="left")
        self.remove_btn = ttk.Button(r1, text="Remove", width=-4, command=lambda: self.act_remove())
        self.remove_btn.pack(side="left", padx=(P(3), 0))
        self.ref_btn = ttk.Button(r1, text="Reference", width=-4, command=lambda: self.act_reference())
        self.ref_btn.pack(side="left", padx=(P(3), 0))
        self.keep_btn = ttk.Button(r1, text="Keep ROI set", width=-4, command=lambda: self.act_keep_rois())
        self.keep_btn.pack(side="right")
        cols = ("x", "y", "size", "ref")
        self.roi_host = hscroll.host(rois)      # W15 L: the bar under the list; the host keeps the list's size
        self.roi_tree = ttk.Treeview(self.roi_host, columns=cols, show="tree headings", selectmode="browse", height=3)
        self.roi_tree.heading("#0", text="ROI")
        self.roi_tree.column("#0", width=P(70), stretch=False)
        # the widths hold the bold headings at 125 % ("Ref" needs 27 px and a 12 px margin: 45 px, E-532 H3)
        for k, t, wd in (("x", "x nm", 80), ("y", "y nm", 80), ("size", "w x h nm", 76), ("ref", "Ref", 38)):
            self.roi_tree.heading(k, text=t, anchor="w" if k == "ref" else "center")
            self.roi_tree.column(k, width=P(wd), stretch=False, anchor="e" if k != "ref" else "w")
        for i, c in enumerate(ROI_COLOURS):
            self.roi_tree.tag_configure("c%d" % i, foreground=c)
        hscroll.seal(self.roi_host, self.roi_tree)
        self.roi_host.grid(row=1, column=0, sticky="w", pady=(P(3), 0))
        self.roi_tree.bind("<<TreeviewSelect>>", lambda e=None: self._roi_selected())
        r2 = ttk.Frame(rois)
        r2.grid(row=2, column=0, sticky="ew", pady=(P(3), 0))
        self.pairs_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(r2, text="Differences and ratios of every two", variable=self.pairs_var).pack(side="left")
        # W15 C: the mean picture's contrast range at the right end of this row (the row there is; the words give way);
        # a double click: 0 - 100 %, the picture's own range
        from semlab.ui.widgets.rangeslider import RangeSlider
        self.contrast_label = ttk.Label(r2, text="0 - 100 %", style="Muted.TLabel", width=9, anchor="e")
        self.contrast_label.pack(side="right")
        self.contrast_slider = RangeSlider(r2, 0.0, 100.0, self.contrast[0], self.contrast[1],
                                           on_change=self._contrast_moved, width=P(90))
        self.contrast_slider.pack(side="right", padx=(P(8), P(2)))
        self.contrast_slider.bind("<Double-Button-1>", lambda e=None: self.act_reset_contrast(), add="+")
        Tooltip(self.contrast_slider, lambda e=None: ("The mean structure picture's contrast: grey levels between these "
                                                      "percentiles of its pixels (double click: 0 - 100 %, its own "
                                                      "range). Only the picture changes."))
        self.roi_words = CutLabel(r2, text="", style="Muted.TLabel", lines=1)
        self.roi_words.pack(side="left", fill="x", expand=True, padx=(P(8), 0))
        # below: the correlation table and the jump table, one shown at a time, the page's whole width; the words on
        # what they hold stand beside the page bar (one line, the whole in its tip)
        right = self.right = ttk.Frame(f)
        right.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(P(3), 0))
        right.columnconfigure(1, weight=1)
        right.rowconfigure(1, weight=1)
        self.table_seg = Segmented(right, [("corr", "Correlations"), ("tem", "Against TEM"),
                                           ("jump", "Jumps between images")],
                                   value="corr", on_change=lambda v: self.act_table(v))
        self.table_seg.grid(row=0, column=0, sticky="w", pady=(0, P(2)))
        from semlab.ui.widgets.virtualtable import Column, VirtualTable
        # 1280x775: the image feature takes the room left, shown without its "IMG_" (the column says so) and cut
        # in its middle ("sumEx...core_mean"); the partner is "GLR_FSW_L0" or "TEM <feature>"; the sites a cell
        # pooled are in the table's words
        self.corr_table = VirtualTable(right, [
            Column("image_feature", "Image feature", width=P(230), cut="middle", fmt=short_name),
            Column("feature", "Against", width=P(90), cut="middle"), Column("r", "r", width=P(60), anchor="e"),
            Column("n", "n", width=P(36), anchor="e"), Column("chance", "Chance", width=P(50), anchor="e"),
            Column("above", "Above", width=P(44))],
            jobs=self.app.jobs, show_filter=True, selectmode="browse",
            empty_text="Compute the features: their correlations come here", job_name="Correlations")
        self.jump_table = VirtualTable(right, [
            Column("feature", "Image feature", width=P(230), cut="middle", fmt=short_name),
            Column("share", "Between images", width=P(96), anchor="e"),
            Column("expected", "By chance", width=P(68), anchor="e"), Column("n", "n", width=P(42), anchor="e"),
            Column("jumps", "Jumps", width=P(50))],
            jobs=self.app.jobs, show_filter=True, selectmode="browse",
            empty_text="Compute the features: which follow the image comes here", job_name="Jumps")
        # W9: the csv's own features (reference rows) and the image features against TEM, r, n and chance on the same
        # rows; "Read at" says which point an image feature is read at
        self.tem_table = VirtualTable(right, [
            Column("feature", "Feature", width=P(230), cut="middle", fmt=short_name),
            Column("read", "Read at", width=P(170), cut="middle"), Column("r", "r with TEM", width=P(84), anchor="e"),
            Column("n", "n", width=P(36), anchor="e"), Column("chance", "Chance", width=P(50), anchor="e"),
            Column("above", "Above", width=P(64))],
            jobs=self.app.jobs, show_filter=False, selectmode="browse",
            empty_text=fj.EMPTY_NO_TEM, job_name="TEM")
        self.tem_table.cut_empty = True        # W14-ui-small-fixes: what is the case, in the table's own width
        for t in (self.corr_table, self.tem_table, self.jump_table):
            # D-59 point 3: the columns are as wide as their content needs (fixed from the font and the longest
            # name, never from the rows: D-55), side by side, and the table is no wider than they are: the
            # numbers stand next to the names with no empty half at the right
            t.grid(row=1, column=0, columnspan=2, sticky="nsw")
            t.fit_headers()
            t.body.configure(width=sum(c.width for c in t.columns) + P(2))
        for t in (self.corr_table, self.tem_table, self.jump_table):
            # D-55: a cut name is whole in its tip
            Tooltip(t.body, lambda e=None, t=t: cell_tip(t, e))
        self.tem_table.grid_remove()
        self.jump_table.grid_remove()
        self.table_words = CutLabel(right, text="", style="Muted.TLabel", lines=1)
        self.table_words.grid(row=0, column=1, sticky="ew", padx=(P(8), 0), pady=(0, P(2)))
        # under the table: the screen's sentence (always its line; it says something on the TEM page only)
        self.tem_sentence = CutLabel(right, text="", style="Muted.TLabel", lines=1)
        self.tem_sentence.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(P(2), 0))
        # the actions and what is kept
        act = self.act_row = ttk.Frame(f)
        act.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(P(3), 0))
        self.compute_btn = ttk.Button(act, text="Compute features", style="Accent.TButton", width=-4,
                                      command=lambda: self.act_compute())
        self.compute_btn.pack(side="left")
        self.compute_tip = Tooltip(self.compute_btn, lambda e=None: self._compute_why() or
                                   "Image features at every position of the care area's sites")
        self.cancel_btn = ttk.Button(act, text="Cancel", width=-4, command=lambda: self.act_cancel(),
                                     state="disabled")
        self.cancel_btn.pack(side="left", padx=(P(3), 0))
        self.bar_busy = ttk.Progressbar(act, mode="determinate", maximum=1.0, length=P(70))
        self.bar_busy.pack(side="left", padx=(P(6), 0))
        self.kept_label = CutLabel(act, text="", style="Muted.TLabel", lines=2)
        self.kept_label.pack(side="left", fill="x", expand=True, padx=(P(6), 0))
        self._enable()

    # ===================================================================================== entry
    def on_show(self) -> None:
        self.shown = True
        did = self.tab.linked_csv()
        if did != self.did or self.book is None or self.dirty:
            self.open_csv(did)
        else:
            self._ask_tem()

    def on_hide(self) -> None:
        self.shown = False

    def context_changed(self) -> None:
        """The Place page stored, refined or accepted: what is offered is read again when shown."""
        self.dirty = True
        if self.shown:
            self.open_csv(self.did)

    def open_csv(self, did: Optional[int]) -> None:
        self.dirty = False
        if did != self.did:
            self.mean = None
            self.rois = []
            self.reference = ""
            self.pf = self.corr = None
            self.corr_table.set_rows([])
            self.jump_table.set_rows([])
            self.tem_table.set_rows([])
            self.tem_meta = self.tem_res = None
            self.page_words = {"corr": "", "tem": "", "jump": ""}
            self.table_words.configure(text="")
        self.did = did
        if did is None:
            self.book = None
            self.csv_label.configure(text="No csv: link the folder to a csv (Folders)")
            self.mean_view.clear()
            self.kept_label.configure(text="")
            self._enable()
            return
        from semlab.ui.project import csv_label
        self.csv_name = csv_label(did)
        self.csv_label.configure(text="csv %s" % self.csv_name)
        self._busy("book", "Reading")
        self._submit(fj.book_job, self.app.ws, int(did), name="What the csv offers for features", view="book",
                     on_done=self._book_done, on_error=lambda e, t: self._failed("book", e))

    def relabel(self) -> None:
        if self.did is not None:
            from semlab.ui.project import csv_label
            self.csv_name = csv_label(self.did)
            self.csv_label.configure(text="csv %s" % self.csv_name)

    def _book_done(self, book: Dict[str, Any]) -> None:
        self._idle("book")
        if book["dataset_id"] != self.did:
            return
        self.book = book
        areas = book["careareas"]
        self.ca_cb.configure(values=[a or "(none)" for a in areas])
        chans = list(book["channels"])
        from semlab.ui.images_jobs import channel_labels
        self.ch_menu.delete(0, "end")
        keep = set(self.channels) & set(chans)
        self._ch_vars = {}
        for c, lab in zip(chans, channel_labels(chans)):
            v = tk.BooleanVar(value=(c in keep) if keep else True)
            self._ch_vars[c] = v
            self.ch_menu.add_checkbutton(label=lab, variable=v, command=lambda: self._channels_changed())
        self._channels_changed()
        place = self.tab.place
        if self.ca not in areas:
            self.ca = place.ca if place.did == self.did and place.ca in areas else (areas[0] if areas else None)
        self._carearea_changed()

    def _channels_changed(self) -> None:
        self.channels = [c for c, v in self._ch_vars.items() if v.get()]
        self.ch_btn.configure(text="Channels %d of %d" % (len(self.channels), len(self._ch_vars)))
        self._enable()

    def act_set_channels(self, channels: Sequence[str]) -> None:
        for c, v in self._ch_vars.items():
            v.set(c in set(channels))
        self._channels_changed()

    def act_set_norm(self, norm: str) -> None:
        lab = dict(fj.NORMS).get(norm, norm)
        if lab in dict((t, k) for k, t in fj.NORMS):
            self.norm_var.set(lab)

    def norm(self) -> str:
        return dict((t, k) for k, t in fj.NORMS).get(self.norm_var.get(), "raw")

    def act_set_carearea(self, ca: str) -> None:
        if self.book is None:
            return
        ca = "" if ca == "(none)" else str(ca)
        if ca in self.book["careareas"] and ca != self.ca:
            self.ca = ca
            self._carearea_changed()

    def _area(self) -> Dict[str, Any]:
        return (self.book or {}).get("areas", {}).get(self.ca, {}) if self.book else {}

    def _carearea_changed(self) -> None:
        self.ca_var.set(self.ca or "(none)" if self.ca is not None else "")
        a = self._area()
        self.mean = None
        self.mean_error = ""
        self.rois = []
        self.reference = ""
        self.mean_view.clear()
        self.mean_view.set_boxes([])
        self.mean_view.set_layers([])
        self._fill_rois()
        self._say_kept()
        self._ask_tem()
        if self.ca is None:
            return
        if a.get("refined") is None:
            self.mean_error = ("No refined points kept for care area %s: refine them first (Place, Refine)."
                               % (self.ca or "(none)"))
            self.mean_view.set_empty_message(self.mean_error)
            self.roi_words.configure(text=self.mean_error)
            self._enable()
            return
        self._busy("mean", "The mean structure")
        self._t_mean = time.perf_counter()
        self._submit(fj.mean_job, self.app.ws, int(self.did), self.ca, int(self.tab.place.crop or 0),
                     name="The mean structure of the care area", view="mean", on_done=self._mean_done,
                     on_error=lambda e, t: self._failed("mean", e), on_progress=lambda f, m: self._progress(f))

    # ------------------------------------------------------------------ the picture's contrast (W15 C)
    def _contrast_moved(self, lo: float, hi: float) -> None:
        """The slider moved: the mean structure's picture is stretched again off the Tk thread after a pause; only the
        picture (the ROIs, the features and the tables read the mean's numbers)."""
        self.contrast = (float(lo), float(hi))
        self.contrast_label.configure(text="%g - %g %%" % self.contrast)
        self.app.settings.set("images.posfeat.contrast", [self.contrast[0], self.contrast[1]])
        self.tab.debounce("posfeat_contrast", 60, self._restretch)

    def act_set_contrast(self, lo: float, hi: float) -> bool:
        lo, hi = float(lo), float(hi)
        if not (0.0 <= lo < hi <= 100.0):
            return False
        self.contrast_slider.set(lo, hi)
        self._contrast_moved(lo, hi)
        return True

    def act_reset_contrast(self) -> bool:
        return self.act_set_contrast(*fj.MEAN_CONTRAST_DEFAULT)

    def _contrast_from_settings(self) -> None:
        if getattr(self, "_contrast_read", False):
            return
        self._contrast_read = True
        v = self.app.settings.get("images.posfeat.contrast", None)
        try:
            lo, hi = float(v[0]), float(v[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return
        if 0.0 <= lo < hi <= 100.0:
            self.contrast = (lo, hi)
            self.contrast_slider.set(lo, hi)
            self.contrast_label.configure(text="%g - %g %%" % self.contrast)

    def _restretch(self) -> None:
        m = self.mean
        if m is None or tuple(m.get("contrast", fj.MEAN_CONTRAST_DEFAULT)) == tuple(self.contrast):
            return
        self._submit(fj.restretch_mean_job, m["mean"], self.contrast[0], self.contrast[1], None,
                     name="Stretching the contrast", view="contrast", on_done=lambda r, m=m: self._restretched(m, r))

    def _restretched(self, m: Dict[str, Any], r: Dict[str, Any]) -> None:
        if m is not self.mean or (r["lo"], r["hi"]) != tuple(self.contrast):
            return
        m["picture"], m["contrast"] = r["image"], (r["lo"], r["hi"])
        keep = self.mean_view._view
        self.mean_view.set_image(r["image"])
        if keep is not None:
            self.mean_view._view = keep
            self.mean_view.redraw()

    def _mean_done(self, m: Dict[str, Any]) -> None:
        from semlab.ui.images_jobs import channel_label
        self._idle("mean")
        if m["dataset_id"] != self.did or m["carearea"] != self.ca:
            return
        self.timing["mean_s"] = time.perf_counter() - self._t_mean
        self.mean = m
        self._contrast_from_settings()
        m["contrast"] = fj.MEAN_CONTRAST_DEFAULT
        self.mean_view.set_image(m["picture"])
        if tuple(self.contrast) != tuple(fj.MEAN_CONTRAST_DEFAULT):
            self.tab.debounce("posfeat_contrast", 1, self._restretch)      # the user's range is kept across care areas
        self.mean_view.set_title("Mean structure: %s, %d patches" % (channel_label(m["channel"]), m["n_used"]))
        self.mean_view.set_layers([{"name": "best point", "px": [m["origin"]], "rgb": BEST, "style": "cross",
                                    "r": 6.0, "hit": False}])
        kept = self._area().get("roiset")
        self.rois = list(fj.boxes_px(m, kept)) if kept else []
        self.reference = str((kept or {}).get("reference", "") or "")
        if kept:
            self.pairs_var.set(bool(kept.get("pairs")))
        self._fill_rois()
        words = "Drag on the picture in Draw mode to add a ROI (its name above); the best point is the cross."
        if not m.get("unit_nm"):
            words = "The csv's unit is not known (um or mm): store the placement with its unit (Place) to keep ROIs."
        elif kept:
            words = "ROI set of care area %s kept: %s." % (self.ca, ", ".join(n for n, _b in self.rois))
        self.roi_words.configure(text=words)
        self._enable()

    # ===================================================================================== the ROIs
    def act_draw(self) -> None:
        if self.mean is None:
            return
        self.mean_view.set_mode("roi")
        self.roi_words.configure(text="Drag a box on the mean structure: ROI %s." % (self._next_name()))

    def _next_name(self) -> str:
        n = self.name_var.get().strip()
        if n:
            return n
        names = set(x for x, _b in self.rois)
        k = 1
        while "roi%d" % k in names:
            k += 1
        return "roi%d" % k

    def _roi_drawn(self, box: tuple) -> None:
        self.mean_view.set_mode("pan")
        self.mean_view.set_roi_box(None)
        self.act_add_roi(self._next_name(), box)

    def act_add_roi(self, name: str, box: Sequence[float]) -> bool:
        """A ROI `name` of box (c0, r0, c1, r1) on the mean's picture (pixel edges, as a drag gives it); a name given
        again replaces its box. Checked as a set at once (a bad name or a box outside the patch is said)."""
        if self.mean is None:
            return False
        b = tuple(float(v) for v in box)
        rois = [(n, bx) for n, bx in self.rois if n != name] + [(str(name), b)]
        try:
            fj.roiset_of(self.mean, rois, self.reference, False)
        except Exception as e:  # noqa: BLE001 - MlError / Refused: said under the list, the ROI not added
            self.roi_words.configure(text="Not added: %s" % e)
            return False
        self.rois = rois
        self.name_var.set("")
        self._fill_rois()
        self.roi_words.configure(text="%d ROIs drawn; Keep ROI set keeps them for care area %s." % (
            len(self.rois), self.ca or "(none)"))
        return True

    def act_remove(self, name: Optional[str] = None) -> bool:
        name = name or self._selected()
        if not name:
            return False
        self.rois = [(n, b) for n, b in self.rois if n != name]
        if self.reference == name:
            self.reference = ""
        self._fill_rois()
        return True

    def act_reference(self, name: Optional[str] = None) -> bool:
        """The reference ROI (the background the 'Less the reference' gray levels are taken against); again: none."""
        name = name or self._selected()
        if not name:
            return False
        self.reference = "" if self.reference == name else str(name)
        self._fill_rois()
        return True

    def _selected(self) -> Optional[str]:
        sel = self.roi_tree.selection()
        return sel[0] if sel else None

    def _roi_selected(self) -> None:
        self._enable()

    def _fill_rois(self) -> None:
        t = self.roi_tree
        t.delete(*t.get_children())
        boxes = []
        shown = []
        nm = None
        if self.mean is not None and self.rois and self.mean.get("unit_nm"):
            try:
                nm = fj.roiset_of(self.mean, self.rois, self.reference, False)
            except Exception:  # noqa: BLE001 - the list shows the pixels then
                nm = None
        for i, (n, b) in enumerate(self.rois):
            col = ROI_COLOURS[i % len(ROI_COLOURS)]
            boxes.append((n, b, col))
            if nm is not None:
                r = nm.rois[i]
                vals = ("%+.1f..%+.1f" % (r.x0, r.x1), "%+.1f..%+.1f" % (r.y0, r.y1),
                        "%.1f x %.1f" % (r.width, r.height), "yes" if n == self.reference else "")
            else:
                vals = ("-", "-", "%g x %g px" % (b[2] - b[0], b[3] - b[1]), "yes" if n == self.reference else "")
            t.insert("", "end", iid=n, text=n, values=vals, tags=("c%d" % (i % len(ROI_COLOURS)),))
            shown.append((n, vals))
        hscroll.reset(t)
        hscroll.fit_items(t, shown)
        self.mean_view.set_boxes(boxes)
        self._enable()

    def act_keep_rois(self) -> bool:
        """Keep the ROIs drawn as the care area's ROI set (`set_roi_set`)."""
        if self.mean is None or not self.rois or self.ca is None:
            self.roi_words.configure(text="Draw at least one ROI on the mean structure first.")
            return False
        try:
            rs = fj.roiset_of(self.mean, self.rois, self.reference, bool(self.pairs_var.get()))
        except Exception as e:  # noqa: BLE001 - said
            self.roi_words.configure(text="Not kept: %s" % e)
            return False
        self._submit(fj.keep_roiset_job, self.app.ws, self.ca, rs, name="Keeping the ROI set", view="keep",
                     on_done=self._rois_kept, on_error=lambda e, t: self._failed("keep", e))
        return True

    def _rois_kept(self, r: Dict[str, Any]) -> None:
        if self.book is not None and r["carearea"] in self.book.get("areas", {}):
            self.book["areas"][r["carearea"]]["roiset"] = r["roiset"]
        self.roi_words.configure(text="ROI set of care area %s kept: %s (%s); features made with another set are "
                                      "stale now." % (r["carearea"], ", ".join(x["name"] for x in r["roiset"]["rois"]),
                                                     r["digest"]))
        self._ask_kept()

    # ===================================================================================== the features
    def _compute_why(self) -> str:
        """Why Compute is refused now ('' when it can run)."""
        a = self._area()
        if self.did is None:
            return "Pick a folder linked to a csv."
        if not a:
            return "The csv's folders hold no image of a site the csv has."
        if not a.get("accepted"):
            return str(a.get("proof_words") or "No placement proof accepted.")
        if not a.get("roiset"):
            return "No ROI set kept for care area %s: draw ROIs on the mean structure and keep them." % self.ca
        if not self.channels:
            return "Tick at least one channel."
        return ""

    def act_compute(self) -> bool:
        why = self._compute_why()
        if why:
            self.kept_label.configure(text="Not computed: %s" % why)
            return False
        self._busy("features", "Reading the images")
        self._t_feat = time.perf_counter()
        did, ca = int(self.did), self.ca

        def built(req: Dict[str, Any]) -> None:
            from semlab.ml.posfeat import position_features
            self.bar_busy.configure(mode="indeterminate")
            self._submit_process(position_features, req["job"], name="Image features at the positions",
                                 view="features", on_done=lambda pf: self._features_done(pf, did, ca, req["refined"]),
                                 on_error=lambda e, t: self._failed("features", e))
        self._submit(fj.feature_build_job, self.app.ws, did, ca, list(self.channels), self.norm(),
                     int(self.tab.place.crop or 0), self.csv_name, name="Reading the sites for the features",
                     view="features_build", on_done=built, on_error=lambda e, t: self._failed("features", e),
                     on_progress=lambda f, m: self._progress(f))
        return True

    def _features_done(self, pf: Any, did: int, ca: str, refined: str) -> None:
        if did != self.did or ca != self.ca:
            self._idle("features")
            return
        self.pf = pf
        self.timing["features_s"] = time.perf_counter() - self._t_feat
        self._submit(fj.rows_job, "jump", pf.jump, name="The jump table", view="jump_rows",
                     on_done=lambda rows: self._rows("jump", rows))
        self._submit(fj.store_features_job, self.app.ws, did, ca, pf, refined, name="Keeping the features",
                     view="store", on_done=lambda r: self._stored(r, did, ca),
                     on_error=lambda e, t: self._failed("features", e))

    def _stored(self, r: Dict[str, Any], did: int, ca: str) -> None:
        a = self._area()
        if a and did == self.did and ca == self.ca:
            a["kept"] = r["kept"]
        self._say_kept()
        self.tab.placement_changed()
        self._ask_tem()
        from semlab.ml.posfeat import correlation_table
        self._submit_process(correlation_table, r["corr"], name="The correlation table", view="corr",
                             on_done=lambda ct: self._correlated(ct, did, ca),
                             on_error=lambda e, t: self._failed("features", e))

    def _correlated(self, ct: Any, did: int, ca: str) -> None:
        self._idle("features")
        if did != self.did or ca != self.ca:
            return
        self.corr = ct
        self.timing["features_corr_s"] = time.perf_counter() - self._t_feat
        self._submit(fj.rows_job, "corr", ct.table, name="The correlation table", view="corr_rows",
                     on_done=lambda rows: self._rows("corr", rows))
        pf = self.pf
        words = list(pf.words[:1]) + list(ct.words[:1]) if pf is not None else list(ct.words[:2])
        self.page_words["corr"] = "\n".join(words)
        self._show_words()

    def _rows(self, what: str, rows: List[tuple]) -> None:
        (self.corr_table if what == "corr" else self.jump_table).set_rows(rows)

    def act_table(self, page: str) -> None:
        if page not in ("corr", "tem", "jump"):
            return
        self.table_page = page
        self.table_seg.set(page)
        tables = {"corr": self.corr_table, "tem": self.tem_table, "jump": self.jump_table}
        for k, t in tables.items():
            if k != page:
                t.grid_remove()
        tables[page].grid()
        self._show_words()
        if page == "tem" and self.tem_dirty:
            self._ask_tem()

    def _show_words(self) -> None:
        """One slot beside the page bar for the words of the table shown, and the TEM screen's sentence under it."""
        self.table_words.configure(text=self.page_words.get(self.table_page, ""))
        self.tem_sentence.configure(text=fj.TEM_SENTENCE if self.table_page == "tem" else "")

    # ===================================================================================== against TEM (W9)
    def tem_changed(self) -> None:
        """The TEM chosen in the data scope changed."""
        self.tem_dirty = True
        if self.shown:
            self._ask_tem()

    def _ask_tem(self) -> None:
        """The TEM table in a thread job (then the correlations of the common rows in the pool): the csv's features and
        the kept image features against TEM under the alignment in use, on the rows where all have a value."""
        if not self.shown or self.did is None or self.ca is None or self.book is None:
            self.tem_dirty = True
            return
        self.tem_dirty = False
        did, ca = int(self.did), self.ca
        tem = self.app.state.tem_dataset
        from semlab.ui.scope import rows as scope_rows
        where = scope_rows(self.app)            # D-48: the scope's Rows condition, as every other tab reads it
        self._tem_asked = (tem, where)
        self._submit(fj.tem_build_job, self.app.ws, did, ca, tem, where, name="The features against TEM", view="tem_build",
                     on_done=lambda r: self._tem_built(r, did, ca), on_error=lambda e, t: self._tem_failed(e))

    def _tem_failed(self, exc: Any) -> None:
        self.tem_meta = None
        self.tem_res = None
        self.tem_table.set_rows([])
        from semlab.data import DataError, WorkspaceError
        # the data layer's sentence (a condition that keeps no row, a column the csv lacks) stands as it is
        self.page_words["tem"] = str(exc) if isinstance(exc, (DataError, WorkspaceError)) else "Not read: %s" % exc
        tem, where = self._tem_asked
        self.tem_table.set_empty_text(fj.tem_empty_text(tem, exc=exc, where=where))
        self._show_words()

    def _tem_built(self, r: Dict[str, Any], did: int, ca: str) -> None:
        if did != self.did or ca != self.ca:
            return
        meta = r["meta"]
        self.tem_meta = meta
        self.page_words["tem"] = fj.tem_words(meta)
        self.tem_table.set_empty_text(fj.tem_empty_text(meta["tem_id"], meta=meta))
        self._show_words()
        if r["job"] is None:
            self._submit(fj.tem_rows_job, meta, None, name="The TEM table", view="tem_rows",
                         on_done=lambda x: self._tem_rows(x, meta))
            return
        from semlab.ml.posfeat import correlation_table
        self._submit_process(correlation_table, r["job"], name="The correlations with TEM", view="tem_corr",
                             on_done=lambda ct: self._submit(fj.tem_rows_job, meta, ct.table, name="The TEM table",
                                                             view="tem_rows", on_done=lambda x: self._tem_rows(x, meta)),
                             on_error=lambda e, t: self._tem_failed(e))

    def _tem_rows(self, x: Dict[str, Any], meta: Dict[str, Any]) -> None:
        if meta is not self.tem_meta:
            return
        self.tem_res = x
        self.tem_table.set_rows(x["rows"])

    def _ask_kept(self) -> None:
        if self.did is None or self.ca is None:
            return
        did, ca = int(self.did), self.ca
        self._submit(_kept_job, self.app.ws, did, ca, name="The kept features", view="kept",
                     on_done=lambda k: self._kept(k, did, ca))

    def _kept(self, k: Dict[str, Any], did: int, ca: str) -> None:
        a = self._area()
        if a and did == self.did and ca == self.ca:
            a["kept"] = k
        self._say_kept()
        self._ask_tem()

    def _say_kept(self) -> None:
        a = self._area()
        k = a.get("kept") if a else None
        if not a:
            self.kept_label.configure(text="")
        elif not a.get("accepted"):
            self.kept_label.configure(text="Features are refused: %s" % a.get("proof_words", ""))
        elif k is None:
            self.kept_label.configure(text="")
        elif k.get("stale"):
            self.kept_label.configure(text="The features kept no longer hold: %s" % k["stale"])
        else:
            self.kept_label.configure(text=k.get("words", ""))
        self._enable()
        fn = getattr(self.tab, "steps_refresh", None)
        if fn is not None:
            fn()

    def features_kept(self) -> bool:
        """The csv holds features that still hold (the step bar marks the step finished)."""
        a = self._area()
        k = a.get("kept") if a else None
        return bool(a and a.get("accepted") and k is not None and not k.get("stale"))

    # ===================================================================================== jobs and busy
    def _submit(self, fn: Any, *args: Any, name: str, view: str, **kw: Any) -> Any:
        return self.tab.submit(fn, *args, name=name, view="posfeat_" + view, **kw)

    def _submit_process(self, fn: Any, *args: Any, name: str, view: str, **kw: Any) -> Any:
        return self.tab.submit_process(fn, *args, name=name, view="posfeat_" + view, **kw)

    def _busy(self, what: str, text: str) -> None:
        self.running[what] = text
        self.bar_busy.configure(mode="determinate", value=0.0)
        self._enable()

    def _idle(self, what: str) -> None:
        self.running.pop(what, None)
        if not self.running:
            self.bar_busy.configure(mode="determinate", value=0.0)
        self._enable()

    def _progress(self, f: Any) -> None:
        try:
            self.bar_busy.configure(mode="determinate", value=float(f or 0.0))
        except (TypeError, ValueError):
            pass

    def _failed(self, what: str, exc: Any) -> None:
        self._idle(what)
        text = str(exc)
        if what == "mean":
            self.mean_error = text
            self.mean_view.clear()
            self.mean_view.set_empty_message(text)
            self.roi_words.configure(text=text)
        elif what == "keep":
            self.roi_words.configure(text="Not kept: %s" % text)
        else:
            self.kept_label.configure(text="%s: %s" % ("Not computed" if what == "features" else "Not read", text))

    def act_cancel(self) -> None:
        for v in ("features_build", "features", "store", "corr", "mean"):
            self.app.jobs.cancel_key(self.tab.key("posfeat_" + v))
        self.running.clear()
        self.bar_busy.configure(mode="determinate", value=0.0)
        self.kept_label.configure(text="Cancelled: nothing new kept.")
        self._enable()

    def _enable(self) -> None:
        st = lambda on: ["!disabled"] if on else ["disabled"]  # noqa: E731
        busy = bool(self.running)
        try:
            self.cancel_btn.state(st(busy))
            self.compute_btn.state(st(not busy and not self._compute_why()))
            self.draw_btn.state(st(self.mean is not None and bool(self.mean.get("unit_nm"))))
            self.keep_btn.state(st(self.mean is not None and bool(self.rois)))
            self.remove_btn.state(st(bool(self.roi_tree.selection())))
            self.ref_btn.state(st(bool(self.roi_tree.selection())))
        except tk.TclError:
            pass

    # ===================================================================================== the test hook
    def page_state(self) -> Dict[str, Any]:
        a = self._area()
        m = self.mean
        return {
            "dataset_id": self.did, "csv": self.csv_name, "carearea": self.ca,
            "careareas": list((self.book or {}).get("careareas", [])),
            "accepted": bool(a.get("accepted")) if a else False, "proof_words": a.get("proof_words", "") if a else "",
            "refined": a.get("refined") if a else None,
            "mean": None if m is None else {"size": m["size"], "origin": m["origin"], "n_used": m["n_used"],
                                             "channel": m["channel"], "unit_nm": m["unit_nm"],
                                             "px_per_nm": m["px_per_nm"]},
            "contrast": {"range": tuple(self.contrast), "label": self.contrast_label.cget("text"),
                         "slider": tuple(self.contrast_slider.values()),
                         "picture": None if m is None else tuple(m.get("contrast", ()))},
            "mean_error": self.mean_error, "rois": [(n, tuple(b)) for n, b in self.rois],
            "reference": self.reference, "roiset_kept": a.get("roiset") if a else None,
            "roi_words": self.roi_words.whole_text, "channels": list(self.channels), "norm": self.norm(),
            "why_not": self._compute_why(), "kept": a.get("kept") if a else None,
            "kept_words": self.kept_label.whole_text,
            "computed": None if self.pf is None else {"columns": len(self.pf.columns), "n_rows": int(len(self.pf.table)),
                                                       "words": list(self.pf.words)},
            "corr_rows": len(self.corr_table._rows), "jump_rows": len(self.jump_table._rows),
            "table_words": self.table_words.whole_text, "table_page": self.table_page,
            "tem": None if self.tem_meta is None else {
                "n": self.tem_meta["n"], "reason": self.tem_meta["reason"], "note": self.tem_meta["note"],
                "point": self.tem_meta["point"], "refs": list(self.tem_meta["refs"]),
                "check": self.tem_meta.get("check", ""), "img": list(self.tem_meta["img"]),
                "alignment": list(self.tem_meta["alignment"]), "words": self.page_words["tem"],
                "rows": [] if self.tem_res is None else list(self.tem_res["rows"]),
                "numbers": [] if self.tem_res is None else list(self.tem_res["numbers"]),
                "sentence": self.tem_sentence.whole_text, "shown": self.tem_table.winfo_ismapped(),
                "where": dict(self.tem_meta.get("where") or {}), "head": fj.rows_head(self.tem_meta)},
            "tem_words": self.page_words["tem"], "tem_words_shown": self.table_words.shown_text(),
            "tem_words_cut": self.table_words.is_cut(),
            "tem_empty": self.tem_table.empty_whole(), "tem_empty_shown": self.tem_table.body.itemcget(
                self.tem_table._msg_id, "text"),
            "tem_chosen": self.app.state.tem_dataset,
            "running": dict(self.running), "timing": dict(self.timing),
            "buttons": dict((k, not getattr(self, k).instate(["disabled"])) for k in (
                "compute_btn", "cancel_btn", "draw_btn", "keep_btn")),
        }


def _kept_job(ctx: Any, ws: Any, did: int, ca: str) -> Dict[str, Any]:
    return fj._stale_words(ws, did, ca)
