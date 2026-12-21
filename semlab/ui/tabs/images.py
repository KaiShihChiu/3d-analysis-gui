"""Images (ui.md 7; contracts 1.7, 2.4, 3.3; acceptance F1 to F4): see the SEM images by site and turn
them into features.

Left: **Folders** (tabs/folderpane.py `FolderPane`, shared with the Image features tab, W11-ui-split / D-59: the image
folders with lot, wafer and count; a guessed wafer in italics; the folder's **csv** by its display name, the path's
guess said as a guess, "none" offered, and the coverage line whose click lists what is missing (W8, D-50); the context's
wafer selected when it has a folder) and **Extract** (statistics and texture, PCA with its component count, channels,
crop bottom, name; Extract and Cancel: here and only here). Right: one card with the pages **Images** (the channel
filter built from the registered channels, D-15; the thumbnail size; the virtualised thumbnail grid beside the viewer;
the viewer's Positions: the csv's positions as markers on the image coloured by the feature, the site's die map and
colour bar in the grid's room, sumExternal among the channels) and **Feature sets** (the result line with Show failed,
PC1 against PC2 whose hover shows the thumbnail and whose click opens the image, the saved sets with Delete). Place,
Refine, Proof and Position features are the tab "Image features" (tabs/imgfeat.py); a stored placement or a proof there
reaches this viewer's markers through the bus event "placement".

Every read is a job: the store in thread jobs, thumbnails in a process map of
semlab.data.make_thumbnail (the visible cells first; a request for cells that left the screen is
superseded), the viewer's image in a thread job (a newer selection replaces a pending load), the
contrast stretch in a thread job, Extract as a process map then the assembly and save in thread jobs.
PhotoImages are made on the Tk thread a few per `after` slice; references are kept for the cells on
screen and a bounded recent set (PHOTO_RECENT).

test_state() keys:
    folders        [(label, n, lot, wafer, guessed)] ;  selected_folders  [folder path]
    empty          the empty-state text ("" when images exist) ; channels [(channel, label)] ; channel  the filter
    n_cells        cells in the grid ;  visible  (first, last) ;  photos  PhotoImages held ;  thumbs_made  (path, size) known
    failed         {path: reason} ;  size  the thumbnail size ;  canvas_items  canvas items alive
    viewer         {"path", "site", "channel", "title", "info", "contrast", "zoom_title", "loaded", "channels"}
    page           "images" | "sets" ;  extract  {"running", "progress", "result", "name", "settings"}
    sets           [{"id", "name", "n_images", "n_columns", "n_failed", "settings", "created_at"}]
    pc             {"set_id", "n", "has_pc"} ;  preview  the hover preview's text ;  question  the last question asked
    csv            {"shown", "choices", "linked", "enabled"} (W8: the first selected folder's csv)
    coverage       {"line", "notes", ...} or None ;  coverage_line  the line's whole text
    positions      {"on", "n", "px", "feature", "carearea", "words", "marks", "layers", "bar", "map_marked",
                   "view_marked"} or None ;  positions_on
test_action(...) names (W8 too: set_csv(choice), positions(on), coverage_notes()):
    reload() / select_folders(folders) / set_wafer(lot, wafer) / set_channel(channel or None) / set_size(px)
    scroll_to(index) / pick(index) / open_path(path) / step(+1 or -1) / fit() / actual_size()
    set_contrast(lo, hi) / view_channel(channel) / set_page(page)
    set_extract(stats=, pca=, components=, channels=, crop=, name=) / extract(answer=None) / cancel_extract()
    show_failed() / select_set(set_id) / delete_set(set_id, confirm=None) / pc_hover(index) / pc_click(index)
    image_names()
"""
import collections
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import images_jobs as ij
from semlab.ui import placing_jobs as pj
from semlab.ui import theme
from semlab.ui.tabs.base import TabBase
from semlab.ui.tabs.folderpane import FolderPane
from semlab.ui.widgets import hscroll
from semlab.ui.widgets.card import Card, card_gap, chart_busy
from semlab.ui.widgets.rangeslider import RangeSlider
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.thumbgrid import ThumbGrid
from semlab.ui.widgets.tooltip import Tooltip

SIZES = (64, 96, 128, 160, 192, 256)     # the Size slider's steps (px at 100 %)
PHOTO_RECENT = 160          # PhotoImages kept beyond the cells on screen
PHOTOS_PER_SLICE = 6        # PhotoImages made per `after` slice (the stall budget)
SLICE_MS = 6                # and at most this long
PREFETCH_ROWS = 2           # rows under the screen asked for with the visible ones
THUMBS_EVERY_MS = 150       # during a long scroll the cells on screen are asked for at least this often
MAX_CHANNEL_BUTTONS = 7     # more channels than this become a drop-down (D-15)
EXTRACT_DEFAULTS = {"stats": True, "pca": True, "components": 8, "crop": 0, "channels": None}


class Tab(TabBase):
    name = "images"
    title = "Images"

    def __init__(self, app: Any, frame: Any) -> None:
        TabBase.__init__(self, app, frame)
        self.folders = None             # type: Optional[FolderPane]    the Folders card (built with the tab)
        self.items = {"n": 0, "path": [], "site": [], "channel": [], "lot": [], "wafer": [], "name": [],
                      "folder": []}     # type: Dict[str, Any]
        self.channel = None             # type: Optional[str]
        self.size = 128
        self.png = {}                   # type: Dict[Tuple[str, int], str]
        self.failed = {}                # type: Dict[str, str]
        self.photos = collections.OrderedDict()   # type: collections.OrderedDict
        self._photo_q = collections.deque()       # type: collections.deque
        self._pump_id = None            # type: Any
        self.view_path = None           # type: Optional[str]
        self.view_meta = {}             # type: Dict[str, Any]
        self.loaded = None              # type: Optional[Dict[str, Any]]
        self.contrast = (1.0, 99.0)
        self.view_channels = []         # type: List[Tuple[str, str]]
        self.info_text = ""
        self.page = "images"
        self.extract_handle = None      # type: Any
        self.extract_state = {"running": False, "progress": 0.0, "result": None, "name": "", "settings": ""}
        self.last_result = None         # type: Optional[Dict[str, Any]]
        self.sets = []                  # type: List[Dict[str, Any]]
        self.pc = None                  # type: Optional[Dict[str, Any]]
        self.preview_text = ""
        self.preview_photo = None       # type: Any
        self.question = ""
        self._map_ids = 0
        self.timing = {}                # type: Dict[str, float]
        self._shown_at = None           # type: Optional[float]
        self.refreshes = 0

    @property
    def overview(self) -> Optional[Dict[str, Any]]:
        return self.folders.overview if self.folders is not None else None

    @property
    def sel_folders(self) -> List[str]:
        return self.folders.sel_folders if self.folders is not None else []

    # ================================================================================== layout
    def build_content(self) -> None:
        P = theme.px
        f = self.frame
        f.columnconfigure(0, weight=0, minsize=P(250))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        self.folders = FolderPane(self, left)
        self.folders.card.grid(row=0, column=0, sticky="nsew")
        self._build_extract(left)
        self.main = Card(f, title="Images")
        self.main.grid(row=0, column=1, sticky="nsew", padx=(card_gap(), 0))
        self._build_main(self.main)
        st = self.app.settings
        self.channel = st.get("images.channel", None)
        sz = int(st.get("images.size", 128) or 128)
        self.size = sz if sz in SIZES else 128
        self.size_var.set(SIZES.index(self.size))
        # the grid was built at the default size: a remembered size must reach its cells too (walk 1280:
        # 96 px thumbnails sat in 128 px cells after a reopen)
        self.grid_w.set_cell_px(theme.px(self.size))
        ex = dict(EXTRACT_DEFAULTS)
        ex.update(st.get("images.extract", {}) or {})
        self.ex_stats.set(bool(ex["stats"]))
        self.ex_pca.set(bool(ex["pca"]))
        self.ex_comps.set(str(int(ex["components"])))
        self.ex_crop.set(str(int(ex["crop"])))
        self._ex_channels_saved = ex.get("channels")
        self.subscribe("images", lambda **kw: self.act_reload())
        self.subscribe("datasets", lambda **kw: self.act_reload())
        self.subscribe("project", lambda **kw: self.act_reload())
        # the Image features tab stored a placement or a proof: the viewer's markers are read again
        self.subscribe("placement", lambda **kw: self._ask_positions())
        self.app.when_ready(self.act_reload)

    def _build_extract(self, left: Any) -> None:
        P = theme.px
        c = self.ex_card = Card(left, title="Extract features")
        c.grid(row=1, column=0, sticky="nsew", pady=(card_gap(), 0))
        b = c.body
        b.columnconfigure(1, weight=1)
        self.ex_stats = tk.BooleanVar(value=True)
        self.ex_pca = tk.BooleanVar(value=True)
        self.ex_comps = tk.StringVar(value="8")
        self.ex_crop = tk.StringVar(value="0")
        self.ex_name = tk.StringVar(value="")
        ttk.Checkbutton(b, text="Statistics and texture", variable=self.ex_stats,
                        command=self._save_extract).grid(row=0, column=0, columnspan=2, sticky="w")
        r = ttk.Frame(b)
        r.grid(row=1, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(r, text="PCA, components", variable=self.ex_pca, command=self._save_extract).pack(side="left")
        ttk.Spinbox(r, from_=1, to=64, width=3, textvariable=self.ex_comps, command=self._save_extract).pack(
            side="left", padx=(P(4), 0))
        ttk.Label(b, text="Channels").grid(row=2, column=0, sticky="nw", pady=(P(4), 0))
        self.ex_ch_frame = ttk.Frame(b)
        self.ex_ch_frame.grid(row=2, column=1, sticky="nsew", pady=(P(4), 0))
        # D-55 (W8): two lines of channels have their room before the folders are read (the tree above kept moving
        # when the channels came in)
        probe = ttk.Checkbutton(b, text="SE 1")
        b.rowconfigure(2, minsize=2 * probe.winfo_reqheight() + P(4))
        probe.destroy()
        self.ex_ch_vars = {}            # type: Dict[str, tk.BooleanVar]
        r = ttk.Frame(b)
        r.grid(row=3, column=0, columnspan=2, sticky="w", pady=(P(4), 0))
        ttk.Label(r, text="Crop bottom").pack(side="left")
        ttk.Spinbox(r, from_=0, to=4000, width=5, textvariable=self.ex_crop, command=self._save_extract).pack(
            side="left", padx=(P(4), P(2)))
        ttk.Label(r, text="px").pack(side="left")
        r = ttk.Frame(b)
        r.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(P(4), 0))
        ttk.Label(r, text="Name").pack(side="left")
        ttk.Entry(r, textvariable=self.ex_name, width=16).pack(side="left", padx=(P(4), 0), fill="x", expand=True)
        r = ttk.Frame(b)
        r.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(P(6), 0))
        self.ex_btn = ttk.Button(r, text="Extract", style="Accent.TButton", command=lambda: self.act_extract(),
                                 width=-4)
        self.ex_btn.pack(side="left")
        self.ex_cancel = ttk.Button(r, text="Cancel", command=self.act_cancel_extract, width=-4, state="disabled")
        self.ex_cancel.pack(side="left", padx=(P(4), 0))
        self.ex_bar = ttk.Progressbar(b, mode="determinate", maximum=1.0)
        self.ex_bar.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(P(4), 0))
        # D-55 (item 23): two lines of its own from the start, cut after them (the whole in the tooltip)
        from semlab.ui.widgets.cutlabel import CutLabel
        self.ex_msg = CutLabel(b, text="", style="Muted.TLabel", lines=2)
        self.ex_msg.grid(row=7, column=0, columnspan=2, sticky="ew")

    def _build_main(self, card: Card) -> None:
        P = theme.px
        self.page_bar = Segmented(card.actions, [("images", "Images"), ("sets", "Feature sets")],
                                  value="images", on_change=self.act_set_page)
        self.page_bar.pack(side="right")
        b = card.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(0, weight=1)
        self.pages = {"images": ttk.Frame(b), "sets": ttk.Frame(b)}
        for pg in self.pages.values():
            pg.grid(row=0, column=0, sticky="nsew")
        self.pages["sets"].grid_remove()
        pg = self.pages["images"]
        pg.columnconfigure(0, weight=1, uniform="img")
        pg.columnconfigure(1, weight=1, uniform="img")
        pg.rowconfigure(1, weight=1)
        bar = ttk.Frame(pg)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, P(4)))
        self.ch_host = ttk.Frame(bar)
        self.ch_host.pack(side="left")
        self.ch_widget = None           # type: Any
        ttk.Label(bar, text="Size").pack(side="left", padx=(P(10), P(3)))
        self.size_var = tk.IntVar(value=2)
        self.size_scale = ttk.Scale(bar, from_=0, to=len(SIZES) - 1, orient="horizontal", length=P(90),
                                    command=self._size_moved)
        self.size_scale.pack(side="left")
        self.count_label = ttk.Label(bar, text="", style="Muted.TLabel")
        self.count_label.pack(side="left", padx=(P(8), 0))
        self.grid_w = ThumbGrid(pg, photo_of=self._photo_of, failed_of=self._failed_of, label_of=self._label_of,
                                tip_of=self._tip_of, on_range=self._range_changed, on_pick=self._picked,
                                on_open=self._picked, cell_px=P(self.size))
        self.grid_w.grid(row=1, column=0, sticky="nsew", padx=(0, P(6)))
        # W8 (D-50 answer 3): with Positions on, the grid's cell holds the die map of the site and the colour bar
        # (the same room: nothing moves); the thumbnails come back when Positions is off
        from semlab.ui.widgets.cutlabel import CutLabel
        from semlab.ui.widgets.placeview import ColorBar, marked_diemap_class
        ps = self.pos_side = ttk.Frame(pg)
        ps.grid(row=1, column=0, sticky="nsew", padx=(0, P(6)))
        ps.columnconfigure(0, weight=1)
        ps.rowconfigure(0, weight=1)
        self.pos_map = marked_diemap_class()(ps, width=P(240), height=P(200))
        self.pos_map.own_scale = False      # one colour scale, the bar under it, named once (B 2)
        self.pos_map.grid(row=0, column=0, sticky="nsew")
        self.pos_map.set_empty_message("The positions of the site in its csv")
        self.pos_map.set_title("Die map")
        self.pos_map.on_hover(self._pos_map_hover)
        self.pos_map.on_select(self._pos_map_hover)
        self.pos_bar = ColorBar(ps, height=P(34))
        self.pos_bar.grid(row=1, column=0, sticky="ew", pady=(P(2), 0))
        self.pos_words = CutLabel(ps, text="", style="Muted.TLabel", lines=2)
        self.pos_words.grid(row=2, column=0, sticky="ew")
        ps.grid_remove()
        self.positions = None           # type: Optional[Dict[str, Any]]
        self._build_viewer(pg)
        self._build_sets(self.pages["sets"])

    def _build_viewer(self, pg: Any) -> None:
        P = theme.px
        v = self.viewer = ttk.Frame(pg)
        v.grid(row=1, column=1, sticky="nsew")
        v.columnconfigure(0, weight=1)
        v.rowconfigure(3, weight=1)
        h = ttk.Frame(v)
        h.grid(row=0, column=0, sticky="ew")
        for text, cmd in (("Right", lambda: self.act_step(1)), ("Left", lambda: self.act_step(-1)),
                          ("1:1", self.act_actual_size), ("Fit", self.act_fit)):
            ttk.Button(h, text=text if text not in ("Left", "Right") else ("<" if text == "Left" else ">"),
                       command=cmd, width=-4, style="Small.TButton").pack(side="right", padx=(P(3), 0))
        self.pos_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(h, text="Positions", variable=self.pos_var,
                        command=lambda: self.act_positions(self.pos_var.get())).pack(side="right", padx=(P(3), 0))
        from semlab.ui.widgets.cutlabel import CutLabel
        self.view_title = CutLabel(h, text="Viewer", font="TkHeadingFont")
        self.view_title.pack(side="left", fill="x", expand=True)
        self.vch_host = ttk.Frame(v)
        self.vch_host.grid(row=1, column=0, sticky="ew", pady=(P(2), 0))
        self.vch_widget = None          # type: Any
        self._vch_need = 0              # the channel buttons' width on one line (the last time they were made)
        # the choice buttons / drop-down follows the viewer's width when the window is resized (a line made at
        # 2048 px kept its buttons past the edge at 1280)
        v.bind("<Configure>", lambda e=None: self._refit_channels(), add="+")
        # D-55 (W8): the channel buttons' line has its room before an image is open (the image moved down when
        # they came); buttons that do not fit the viewer's width become a drop-down (_site_channels)
        probe = ttk.Button(v, text="SE 1", style="Seg.TButton")
        v.rowconfigure(1, minsize=probe.winfo_reqheight() + P(2))
        probe.destroy()
        r = ttk.Frame(v)
        r.grid(row=2, column=0, sticky="ew", pady=(P(2), P(2)))
        ttk.Label(r, text="Contrast").pack(side="left")
        self.contrast_slider = RangeSlider(r, 0.0, 100.0, 1.0, 99.0, on_change=self._contrast_moved, width=P(150))
        self.contrast_slider.pack(side="left", padx=(P(4), P(4)))
        self.contrast_label = ttk.Label(r, text="1 - 99 %", style="Muted.TLabel")
        self.contrast_label.pack(side="left")
        self.contrast_tip = Tooltip(self.contrast_label, lambda e: ij.contrast_words(self.loaded) or None)
        from semlab.ui.widgets.placeview import marked_image_class
        self.view = marked_image_class()(v, width=P(320), height=P(240))
        self.view.grid(row=3, column=0, sticky="nsew")
        self.view.on_hover(self._view_hover)
        self.view.on_pick(lambda li, i: self.pos_map.mark(i))
        self.view.on_mark_tip(self._view_mark_tip)
        self.view.set_empty_message("Pick a thumbnail to see its image")
        self.view.bind("<Left>", lambda e: self.act_step(-1))
        self.view.bind("<Right>", lambda e: self.act_step(1))
        # D-55 (W8): two lines of their own, cut after them with the whole in the tip (the image shrank when the
        # site's words grew with a feature's value)
        self.info_label = CutLabel(v, text="", lines=2)
        self.info_label.grid(row=4, column=0, sticky="ew", pady=(P(2), 0))

    def _build_sets(self, pg: Any) -> None:
        P = theme.px
        from semlab.plot import ScatterChart
        pg.columnconfigure(0, weight=1)
        pg.rowconfigure(1, weight=1)
        r = ttk.Frame(pg)
        r.grid(row=0, column=0, sticky="ew", pady=(0, P(4)))
        self.result_label = ttk.Label(r, text="No feature set extracted in this session yet.", justify="left")
        self.result_label.pack(side="left")
        # D-55 (item 23): the button keeps its place (a button is taller than the line: packed in and out it moved
        # the chart below); it is enabled only when a set has failed images
        self.failed_btn = ttk.Button(r, text="Show failed", command=self.act_show_failed, width=-4, state="disabled")
        self.failed_btn.pack(side="left", padx=(P(6), 0))
        mid = ttk.Frame(pg)
        mid.grid(row=1, column=0, sticky="nsew")
        mid.columnconfigure(0, weight=1)
        mid.rowconfigure(0, weight=1)
        self.pc_chart = ScatterChart(mid, width=P(320), height=P(220))
        self.pc_chart.grid(row=0, column=0, sticky="nsew")
        self.pc_chart.set_empty_message("Pick a saved set to see PC1 against PC2")
        self.pc_chart.on_hover(lambda i: self.act_pc_hover(i))
        self.pc_chart.on_select(lambda i: self.act_pc_click(i))
        side = ttk.Frame(mid, width=P(150))
        side.grid(row=0, column=1, sticky="ns", padx=(P(6), 0))
        self.preview = ttk.Label(side, text="Hover a point to see its image", wraplength=P(140), justify="center",
                                 compound="top")
        self.preview.pack(side="top", anchor="n")
        self.pc_hint = ttk.Label(mid, text="", style="Muted.TLabel")
        self.pc_hint.grid(row=1, column=0, sticky="w", pady=(P(2), 0))
        low = ttk.Frame(pg)
        low.grid(row=2, column=0, sticky="ew", pady=(P(6), 0))
        low.columnconfigure(0, weight=1)
        ttk.Label(low, text="Saved feature sets (tick them in the Model tab)", style="Muted.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Button(low, text="Delete...", command=lambda: self.act_delete_set(), width=-4).grid(row=0, column=1,
                                                                                            sticky="e")
        cols = ("date", "images", "columns", "failed", "settings")
        self.set_host = hscroll.host(low)       # W15 L: the bar under the list; the host keeps the list's size
        self.set_tree = ttk.Treeview(self.set_host, columns=cols, show="tree headings", selectmode="browse", height=4)
        self.set_tree.heading("#0", text="Name")
        self.set_tree.column("#0", width=P(120), stretch=False)
        for k, t, w in (("date", "Date", 120), ("images", "Images", 60), ("columns", "Columns", 72),
                        ("failed", "Failed", 50), ("settings", "Settings", 240)):
            self.set_tree.heading(k, text=t)
            self.set_tree.column(k, width=P(w), anchor="e" if k in ("images", "columns", "failed") else "w",
                                 stretch=k == "settings")
        hscroll.seal(self.set_host, self.set_tree)
        self.set_host.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(P(2), 0))
        self.set_tree.bind("<<TreeviewSelect>>", lambda e: self._set_picked())

    # ================================================================================== loading
    def on_show(self) -> None:
        if self._shown_at is None:
            self._shown_at = time.perf_counter()

    def relabel(self) -> None:
        """D-49: the image folders' wafers named by their csv's display name: the folder list read again from the
        workspace (no image and no csv row is read)."""
        if self.built and self.app.ws is not None:
            self.submit(ij.overview_job, self.app.ws, name="Reading the image folders", view="overview",
                        on_done=self.folders.overview_done)

    def act_reload(self) -> None:
        if not self.built or self.app.ws is None:
            return
        self.submit(ij.overview_job, self.app.ws, name="Reading the image folders", view="overview",
                    on_done=self.folders.overview_done)
        self._reload_sets()

    # ----------------------------------------------------------------------------- the folders (FolderPane)
    def on_overview(self, ov: Dict[str, Any]) -> None:
        """The folder list was read (FolderPane): what depends on the channels, and the sites of the selection."""
        self._build_channel_filter(ov["channels"])
        self._build_extract_channels(ov["channels"])
        self._load_sites()

    def on_folders(self) -> None:
        """The selection changed (a pick here or on the Image features tab, or the context's wafer)."""
        self._load_sites()

    def linked_csv(self) -> Optional[int]:
        return self.folders.linked_csv()

    def act_set_csv(self, choice: Any) -> bool:
        return self.folders.act_set_csv(choice)

    def act_coverage_notes(self) -> Any:
        return self.folders.act_coverage_notes()

    def act_select_folders(self, folders: Sequence[str]) -> None:
        self.folders.act_select_folders(folders)

    def act_set_wafer(self, lot: Optional[str] = None, wafer: Optional[str] = None) -> bool:
        return self.folders.act_set_wafer(lot, wafer)

    def act_image_names(self, answer: Any = None) -> Any:
        return self.folders.act_image_names(answer)

    # ----------------------------------------------------------------------------- channel filter
    def _build_channel_filter(self, channels: Sequence[Tuple[str, str, int]]) -> None:
        names = [c for c, _l, _n in channels]
        if self.channel is not None and self.channel not in names:
            # D-37 (E-205): a stored "TOPO1" is the workspace's "topo1" now
            from semlab.data import fold_channel
            folded = fold_channel(self.channel, names)
            self.channel = folded if folded in names else None
            if self.channel is not None:
                self.app.settings.set("images.channel", self.channel)
        sig = tuple(names)
        if getattr(self, "_ch_sig", None) == sig and self.ch_widget is not None:
            return
        self._ch_sig = sig
        if self.ch_widget is not None:
            self.ch_widget.destroy()
        opts = [("", "All")] + [(c, lab) for c, lab, _n in channels]
        if len(channels) > MAX_CHANNEL_BUTTONS:
            var = tk.StringVar(value=dict(opts).get(self.channel or "", "All"))
            w = ttk.Combobox(self.ch_host, values=[lab for _c, lab in opts], textvariable=var, state="readonly",
                             width=12)
            w.bind("<<ComboboxSelected>>", lambda e: self.act_set_channel(
                next((c for c, lab in opts if lab == var.get()), "") or None))
        else:
            w = Segmented(self.ch_host, opts, value=self.channel or "",
                          on_change=lambda v: self.act_set_channel(v or None))
            for (c, _lab), btn in zip(opts, getattr(w, "_buttons", {}).values()):
                if c:
                    Tooltip(btn, lambda e, c=c: ij.channel_tip(c))
        w.pack(side="left")
        self.ch_widget = w

    def act_set_channel(self, channel: Optional[str]) -> None:
        self.channel = channel or None
        self.app.settings.set("images.channel", self.channel)
        if isinstance(self.ch_widget, Segmented):
            self.ch_widget.set(self.channel or "")
        self._load_sites()

    def _build_extract_channels(self, channels: Sequence[Tuple[str, str, int]]) -> None:
        for w in self.ex_ch_frame.winfo_children():
            w.destroy()
        saved = self._ex_channels_saved
        old = {c: v.get() for c, v in self.ex_ch_vars.items()}
        self.ex_ch_vars = {}
        for k, (c, lab, n) in enumerate(channels):
            on = old.get(c, (c in saved) if saved is not None else c.lower() == "internal" or k == 0)
            var = tk.BooleanVar(value=bool(on))
            self.ex_ch_vars[c] = var
            cb = ttk.Checkbutton(self.ex_ch_frame, text=lab, variable=var, command=self._save_extract)
            cb.grid(row=k // 3, column=k % 3, sticky="w", padx=(0, theme.px(4)))
            Tooltip(cb, lambda e, c=c, n=n: "%s; %d images" % (ij.channel_tip(c), n))
        self.ex_card.paint(self.ex_ch_frame)

    # ----------------------------------------------------------------------------- the grid
    def _load_sites(self) -> None:
        if self.app.ws is None:
            return
        self.submit(ij.sites_job, self.app.ws, list(self.sel_folders), self.channel, name="Listing the images",
                    view="sites", on_done=self._sites_done)

    def _sites_done(self, items: Dict[str, Any]) -> None:
        self.items = items
        self._photo_q.clear()
        empty = ij.empty_text(self.overview["n_images"], self.overview["unmatched"]) if self.overview else ""
        self.grid_w.set_count(items["n"], empty_text=empty or "No images in the selected folders for this channel.")
        self.count_label.configure(text="%s image%s" % ("{:,}".format(items["n"]), "" if items["n"] == 1 else "s"))

    def _key(self, i: int) -> Tuple[str, int]:
        return self.items["path"][i], self.size

    def _photo_of(self, i: int) -> Any:
        return self.photos.get(self._key(i))

    def _failed_of(self, i: int) -> Optional[str]:
        return self.failed.get(self.items["path"][i])

    def _label_of(self, i: int) -> str:
        it = self.items
        if self.channel is None:
            return "Site %d %s" % (it["site"][i], ij.channel_label(it["channel"][i]))
        return "Site %d" % it["site"][i]

    def _tip_of(self, i: int) -> str:
        it = self.items
        return "Site %d, %s, %s\n%s" % (it["site"][i], ij.channel_label(it["channel"][i]),
                                       ij.folder_label(it["lot"][i], it["wafer"][i], it["folder"][i]), it["name"][i])

    def _range_changed(self, first: int, last: int) -> None:
        """Debounced while the grid moves, but a long scroll still asks every THUMBS_EVERY_MS for the
        cells on screen then (the request before it is superseded: cells that left are passed over)."""
        now = time.perf_counter()
        if now - getattr(self, "_thumbs_asked", 0.0) >= THUMBS_EVERY_MS / 1000.0:
            self._thumbs_asked = now
            self.debounce("thumbs", 1, self._request_thumbs)
        else:
            self.debounce("thumbs", 40, self._request_thumbs)

    def _request_thumbs(self) -> None:
        """Ask the pool for the cells on screen (then PREFETCH_ROWS more): the latest request wins, so
        cells that left the screen are passed over."""
        if self.app.ws is None or not self.items["n"]:
            return
        first, last = self.grid_w.visible_range()
        if last < first:
            return
        last = min(self.items["n"] - 1, last + PREFETCH_ROWS * self.grid_w.ncols)
        need, queue = [], []
        for i in range(first, last + 1):
            key = self._key(i)
            if key in self.photos or key[0] in self.failed:
                continue
            if key in self.png:
                queue.append(i)
            else:
                need.append(i)
        for i in queue:
            self._photo_q.append((i, self._key(i)))
        self._pump_photos()
        if not need:
            return
        from functools import partial
        from semlab.data import make_thumbnail
        size = self.size
        paths = [self.items["path"][i] for i in need]
        fn = partial(make_thumbnail, size=theme.px(size), cache_dir=self.app.ws.thumbs_dir)
        self._map_ids += 1
        items_id = id(self.items)

        def item(k: int, png: str) -> None:
            if id(self.items) != items_id:
                return
            key = (paths[k], size)
            self.png[key] = png
            if size == self.size:
                self._photo_q.append((need[k], key))
                self._pump_photos()

        def failed(k: int, why: str) -> None:
            self.failed[paths[k]] = why
            if id(self.items) == items_id:
                self.grid_w.refresh([need[k]])

        self.submit_map(fn, paths, name="Making thumbnails", view="thumbs", on_item=item, on_item_error=failed,
                        tolerate_errors=True, on_done=lambda r: self._thumbs_done())

    def _thumbs_done(self) -> None:
        if self._shown_at is not None and "first_thumbs_s" not in self.timing:
            self.timing["first_thumbs_s"] = time.perf_counter() - self._shown_at

    def _pump_photos(self) -> None:
        if self._pump_id is None and self._photo_q:
            self._pump_id = self.frame.after(1, self._make_photos)
            self.app.hold(self.key("photos"), self._pump_id)

    def _make_photos(self) -> None:
        self._pump_id = None
        self.app.release(self.key("photos"))
        t0 = time.perf_counter()
        done = []
        first, last = self.grid_w.visible_range()
        margin = PREFETCH_ROWS * self.grid_w.ncols
        n = 0
        while self._photo_q and n < PHOTOS_PER_SLICE and (time.perf_counter() - t0) * 1000.0 < SLICE_MS:
            i, key = self._photo_q.popleft()
            if key in self.photos or key[1] != self.size or not (first - margin <= i <= last + margin):
                continue
            if i >= self.items["n"] or self._key(i) != key:
                continue
            png = self.png.get(key)
            if png is None:
                continue
            try:
                self.photos[key] = tk.PhotoImage(file=png, master=self.grid_w.canvas)
            except tk.TclError as exc:
                self.failed[key[0]] = "the thumbnail could not be shown (%s)" % exc
            n += 1
            done.append(i)
        self._evict(first, last)
        if done:
            self.grid_w.refresh(done)
        if self._photo_q:
            self._pump_photos()

    def _evict(self, first: int, last: int) -> None:
        """Keep the photos of the cells on screen and at most PHOTO_RECENT others."""
        cap = max(0, last - first + 1) + PHOTO_RECENT
        if len(self.photos) <= cap:
            return
        on_screen = {self._key(i) for i in range(max(0, first), min(self.items["n"], last + 1))}
        for key in list(self.photos.keys()):
            if len(self.photos) <= cap:
                break
            if key not in on_screen:
                del self.photos[key]

    def _size_moved(self, value: Any) -> None:
        k = int(round(float(value)))
        self.size_var.set(k)
        size = SIZES[max(0, min(len(SIZES) - 1, k))]
        if size != self.size:
            self.act_set_size(size)

    def act_set_size(self, px: int) -> None:
        px = min(SIZES, key=lambda s: abs(s - int(px)))
        self.size = px
        self.app.settings.set("images.size", px)
        self.size_scale.set(SIZES.index(px))
        self._photo_q.clear()
        self.grid_w.set_cell_px(theme.px(px))
        self.grid_w.refresh_all()
        self._request_thumbs()

    def act_scroll_to(self, index: int) -> None:
        self.grid_w.show(int(index), top=True)

    # ================================================================================== the viewer
    def _picked(self, i: int) -> None:
        it = self.items
        if not (0 <= i < it["n"]):
            return
        self.grid_w.select(i)
        self._open(it["path"][i], {"site": it["site"][i], "channel": it["channel"][i], "lot": it["lot"][i],
                                   "wafer": it["wafer"][i], "folder": it["folder"][i]})

    def act_pick(self, index: int) -> None:
        self._picked(int(index))

    def act_open_path(self, path: str) -> None:
        it = self.items
        if path in it["path"]:
            self._picked(it["path"].index(path))
            return
        self.submit(_meta_of_path, self.app.ws, path, name="Finding the image", view="open_path",
                    on_done=lambda m: self._open(path, m) if m else self.status("The image is not registered.", "warn"))

    def _open(self, path: str, meta: Dict[str, Any]) -> None:
        self.view_path = path
        self.view_meta = dict(meta)
        self.loaded = None
        self.view_title.configure(text="Site %d  %s  %s" % (int(meta["site"]), ij.channel_label(meta["channel"]),
                                                            ij.folder_label(meta["lot"], meta["wafer"], meta["folder"])))
        chart_busy(self.view, True)       # D-47: no busy words of the window's over the image
        t0 = time.perf_counter()

        def loaded(d: Dict[str, Any]) -> None:
            if d["path"] != self.view_path:
                return
            self.timing["view_load_s"] = time.perf_counter() - t0
            self.loaded = d
            self._restretch()

        def failed(exc: Any, text: str) -> None:
            if path == self.view_path:
                chart_busy(self.view, False)
                self.view.show_message("This image cannot be read: %s" % exc, "error")

        # a newer selection supersedes a pending load (one key): no queue of stale images
        if meta.get("derived"):
            # SumEx (D-50 answer 4) with no file yet: the mean of the four Topography images
            self.submit(pj.channel_load_job, self.app.ws, meta["folder"], int(meta["site"]), meta["channel"], "",
                        name="Reading %s" % ij.channel_label(meta["channel"]), view="viewer", on_done=loaded, on_error=failed)
        else:
            self.submit(ij.view_load_job, path, name="Loading the image", view="viewer", on_done=loaded,
                        on_error=failed)
        self.submit(pj.site_channels_job, self.app.ws, meta["folder"], int(meta["site"]), name="The site's channels",
                    view="viewer_channels", on_done=self._site_channels)
        self._ask_info()
        self._ask_positions()

    # ----------------------------------------------------------------------------- positions on the image (W8)
    def act_positions(self, on: bool = True) -> None:
        """Positions on: the csv's positions of the site as markers on the image (coloured by the current feature,
        the colour bar outside the image) and the die map of the site in the grid's room; off: the thumbnails."""
        self.pos_var.set(bool(on))
        if on:
            self.grid_w.grid_remove()
            self.pos_side.grid()
        else:
            self.pos_side.grid_remove()
            self.grid_w.grid()
            self.view.set_layers([])
            self.view.mark(None)
        self._ask_positions()

    def _ask_positions(self) -> None:
        m = self.view_meta
        if not self.pos_var.get() or not m or self.app.ws is None:
            return
        s = self.app.state
        self._t_pos = time.perf_counter()
        self.submit(pj.positions_job, self.app.ws, m["folder"], int(m["site"]), s.feature, s.carearea,
                    name="The site's positions", view="positions", on_done=self._positions_done,
                    on_error=lambda e, t: self._positions_done({"px": None, "words": "Positions: %s" % e,
                                                               "site": m.get("site"), "folder": m.get("folder")}))

    def _positions_done(self, d: Dict[str, Any]) -> None:
        m = self.view_meta
        if not m or d.get("site") != int(m["site"]) or d.get("folder") != m["folder"]:
            return
        self.timing["positions_s"] = time.perf_counter() - getattr(self, "_t_pos", time.perf_counter())
        self.positions = d
        self.pos_words.configure(text=d.get("words", ""))
        px = d.get("px")
        if px is None or not len(px) or not self.pos_var.get():
            self.view.set_layers([])
            self.pos_map.clear()
            # the title names the site shown, never the last one drawn; the words are said once, under the bar
            self.pos_map.set_title("Die map: site %d, no positions" % int(m["site"]))
            self.pos_bar.set_range("", None, None, "No positions to colour")
            return
        at = d.get("refined")
        layers = [{"name": "position", "px": px, "rgb": d.get("rgb"), "style": "ring" if at is not None else "dot",
                   "r": 4.5 if at is not None else 3.5}]
        if at is not None:
            layers.append({"name": "refined", "px": at, "rgb": (64, 192, 255), "style": "dot", "r": 2.5, "to": px,
                           "line": "#ffd43b", "hit": False})
        self.view.set_layers(layers)
        self.pos_map.set_points(d["xlocal"], d["ylocal"], row=d["rows"], col=d["cols"], values=d.get("values"))
        self.pos_map.set_title("Die map: site %d, care area %s" % (int(m["site"]), d.get("carearea") or "(none)"))
        if d.get("feature"):
            self.pos_bar.set_range(d["feature"], d.get("lo"), d.get("hi"))
        else:
            self.pos_bar.set_range("", None, None, "One colour: pick a feature of the csv to colour the positions")

    def _view_hover(self, payload: Any) -> None:
        if isinstance(payload, tuple) and len(payload) == 3 and payload[0] == "mark":
            self.pos_map.mark(payload[2])
        elif payload is None:
            self.pos_map.mark(None)

    def _pos_map_hover(self, i: Any) -> None:
        if i is None:
            self.view.mark(None)
        elif self.view.layers():
            self.view.mark(0, int(i))

    def _view_mark_tip(self, layer: int, i: int) -> str:
        d = self.positions
        if not d or d.get("px") is None or i >= len(d["px"]):
            return ""
        q = d["px"][i]
        lines = ["Row %d, Col %d" % (int(d["rows"][i]), int(d["cols"][i])), "x %.1f, y %.1f px" % (q[0], q[1])]
        if d.get("feature") and d.get("values") is not None:
            lines.append("%s %s" % (d["feature"], "%.4g" % d["values"][i]))
        return "\n".join(lines)

    def extract_crop(self) -> int:
        try:
            return max(0, int(float(self.ex_crop.get())))
        except (TypeError, ValueError, tk.TclError):
            return 0

    def _restretch(self) -> None:
        if self.loaded is None:
            return
        lo, hi = self.contrast
        path = self.loaded["path"]

        def done(r: Dict[str, Any]) -> None:
            if r["path"] != self.view_path:
                return
            first = self.view._img is None or getattr(self, "_shown_path", None) != path
            chart_busy(self.view, False)
            self.view.set_values(self.loaded["arr"] if self.loaded is not None and self.loaded["path"] == path else None)
            if first:
                self.view.set_image(r["image"])
                self._shown_path = path
            else:
                keep = self.view._view
                self.view.set_image(r["image"])
                if keep is not None:
                    self.view._view = keep
                    self.view.redraw()
            # a title line carries the zoom ("Zoom   138%"): without one ImageView puts the percentage in the
            # plot's corner, where a fitted image covers its first digit (walk 1280, 2026-12-15)
            self.view.set_title("Zoom")

        self.submit(ij.stretch_job, self.loaded, lo, hi, name="Stretching the contrast", view="stretch",
                    on_done=done)

    def _contrast_moved(self, lo: float, hi: float) -> None:
        self.contrast = (lo, hi)
        self.contrast_label.configure(text="%g - %g %%" % (lo, hi))
        self.debounce("contrast", 60, self._restretch)

    def act_set_contrast(self, lo: float, hi: float) -> None:
        self.contrast_slider.set(lo, hi)
        self._contrast_moved(float(lo), float(hi))

    def act_fit(self) -> None:
        self.view.fit()

    def act_actual_size(self) -> None:
        self.view.actual_size()

    def act_step(self, step: int) -> None:
        """Left / Right: the previous or next site (another channel of the same site is skipped)."""
        it = self.items
        if not it["n"]:
            return
        cur = it["path"].index(self.view_path) if self.view_path in it["path"] else (self.grid_w.chosen or 0)
        here = (it["folder"][cur], it["site"][cur])
        j = cur
        while 0 <= j + step < it["n"]:
            j += step
            if (it["folder"][j], it["site"][j]) != here:
                if self.channel is None and self.view_meta.get("channel"):
                    k = j
                    site = (it["folder"][j], it["site"][j])
                    while 0 <= k < it["n"] and (it["folder"][k], it["site"][k]) == site:
                        if it["channel"][k] == self.view_meta["channel"]:
                            j = k
                            break
                        k += 1 if step > 0 else -1
                self._picked(j)
                return

    def _site_channels(self, pairs: List[Tuple[str, str]]) -> None:
        self.view_channels = pairs
        if self.vch_widget is not None:
            self.vch_widget.destroy()
            self.vch_widget = None
        if len(pairs) < 2:
            return
        opts = list(zip([c for c, _p in pairs], ij.channel_labels([c for c, _p in pairs])))
        # the buttons when they fit the viewer's width on one line (D-55: the line's room is fixed), else a drop-down
        wide = False
        if len(opts) <= MAX_CHANNEL_BUTTONS:
            seg = Segmented(self.vch_host, opts, value=self.view_meta.get("channel"),
                            on_change=lambda c: self.act_view_channel(c))
            need = sum(b.winfo_reqwidth() + 1 for b in seg._buttons.values())
            self._vch_need = need
            wide = need > max(self.viewer.winfo_width(), theme.px(200))
            if wide:
                seg.destroy()
            else:
                for c, pth in pairs:       # the file's name where the words say what a channel is (E-569)
                    btn = seg._buttons.get(c)
                    if btn is not None:
                        Tooltip(btn, lambda e, c=c, pth=pth: ij.channel_tip(c, pth))
                seg.pack(side="left")
                self.vch_widget = seg
                return
        var = tk.StringVar(value=dict(opts).get(self.view_meta.get("channel", ""), ""))
        w = ttk.Combobox(self.vch_host, values=[lab for _c, lab in opts], textvariable=var, state="readonly",
                         width=12)
        w.bind("<<ComboboxSelected>>", lambda e: self.act_view_channel(
            next((c for c, lab in opts if lab == var.get()), "")))
        w.pack(side="left")
        self.vch_widget = w

    def _refit_channels(self) -> None:
        """The viewer was resized: buttons that no longer fit become the drop-down, a drop-down whose buttons fit now
        becomes the buttons (the line's room stays: D-55)."""
        w = self.vch_widget
        pairs = getattr(self, "view_channels", None)
        if w is None or not pairs or not self._vch_need:
            return
        try:
            room = max(self.viewer.winfo_width(), theme.px(200))
        except tk.TclError:
            return
        is_seg = isinstance(w, Segmented)
        if (is_seg and self._vch_need > room) or (not is_seg and self._vch_need <= room):
            self._site_channels(pairs)

    def act_view_channel(self, channel: str) -> None:
        path = dict(self.view_channels).get(channel)
        if path is None:
            return
        meta = dict(self.view_meta, channel=channel, derived=not path)
        if not path:
            path = pj.derived_path(meta["folder"], int(meta["site"]), channel)
        elif path in self.items["path"]:
            self.grid_w.select(self.items["path"].index(path))
        self._open(path, meta)

    def _ask_info(self) -> None:
        m = self.view_meta
        if not m:
            return
        s = self.app.state
        self.submit(ij.site_info_job, self.app.ws, self.app.tables, self.app.tem_cache, s.sem_dataset, s.carearea,
                    s.tem_dataset, s.feature, m["lot"], m["wafer"], int(m["site"]), m.get("folder"),
                    name="What the csv knows",
                    view="info", on_done=self._info_done,
                    on_error=lambda exc, text: self._info_done("Site %d: %s" % (int(m["site"]), exc)))

    def _info_done(self, text: str) -> None:
        self.info_text = text
        self.info_label.configure(text=text)

    def refresh(self, changed: Any) -> None:
        self.refreshes += 1          # tests/ui/test_app.py TabsTest counts them (as on the placeholders)
        if {"sem_dataset", "carearea", "tem_dataset", "feature", "*"} & set(changed):
            self._ask_info()
        if {"carearea", "feature", "*"} & set(changed):
            self._ask_positions()
        if "wafer" in changed or "*" in changed:
            self.folders.follow_wafer()

    # ================================================================================== Extract
    def _save_extract(self) -> None:
        self.app.settings.set("images.extract", self._extract_settings())

    def _extract_settings(self) -> Dict[str, Any]:
        def num(var: Any, default: int) -> int:
            try:
                return int(float(var.get()))
            except (TypeError, ValueError, tk.TclError):
                return default
        chans = [c for c, v in self.ex_ch_vars.items() if v.get()]
        return {"stats": bool(self.ex_stats.get()), "pca": bool(self.ex_pca.get()),
                "components": max(1, num(self.ex_comps, 8)), "crop": max(0, num(self.ex_crop, 0)),
                "channels": chans}

    def act_set_extract(self, stats: Optional[bool] = None, pca: Optional[bool] = None,
                        components: Optional[int] = None, channels: Optional[Sequence[str]] = None,
                        crop: Optional[int] = None, name: Optional[str] = None) -> None:
        if stats is not None:
            self.ex_stats.set(bool(stats))
        if pca is not None:
            self.ex_pca.set(bool(pca))
        if components is not None:
            self.ex_comps.set(str(int(components)))
        if crop is not None:
            self.ex_crop.set(str(int(crop)))
        if channels is not None:
            for c, v in self.ex_ch_vars.items():
                v.set(c in set(channels))
        if name is not None:
            self.ex_name.set(str(name))
        self._save_extract()

    def act_extract(self, answer: Optional[bool] = None) -> bool:
        """Extract over the selected folders and ticked channels: a process map with progress and
        Cancel, then the assembly (PCA) and the save as a named set. A name in use asks: replace it
        (yes) or keep both (no: the new one gets "name (2)")."""
        if self.app.ws is None or self.app.store is None or self.extract_state["running"]:
            return False
        ex = self._extract_settings()
        if not ex["channels"]:
            self.status("Tick at least one channel to extract.", "warn")
            return False
        if not ex["stats"] and not ex["pca"]:
            self.status("Tick statistics and texture, PCA, or both.", "warn")
            return False
        names = [s["name"] for s in self.sets]
        name = self.ex_name.get().strip() or ij.next_set_name(names)
        replace_id = None
        if name in names:
            self.question = ("A feature set named %s exists. Replace it? (No keeps both: the new one is named %s.)"
                             % (name, ij.unique_name(names, name)))
            if self.app.confirm("Feature set name in use", self.question, answer):
                replace_id = next(s["id"] for s in self.sets if s["name"] == name)
            else:
                name = ij.unique_name(names, name)
        cfg = {"stats": ex["stats"], "pca_components": int(ex["components"]) if ex["pca"] else 0,
               "crop_bottom": int(ex["crop"])}
        folders = list(self.sel_folders) or [r["folder"] for r in (self.overview or {}).get("folders", [])]
        self.extract_state.update(running=True, progress=0.0, name=name, result=None,
                                  settings=ij.settings_words(cfg, ex["channels"]))
        self._extract_ui(True, "Listing the images...")
        self._ex_t0 = time.perf_counter()

        def listed(items: Dict[str, Any]) -> None:
            if not self.extract_state["running"]:
                return
            chans = set(ex["channels"])
            paths = [p for p, c in zip(items["path"], items["channel"]) if c in chans]
            if not paths:
                self._extract_end("No image of the ticked channels in the selected folders.", "warn")
                return
            fn = ij.extract_items(paths, cfg)
            self.extract_handle = self.submit_map(
                fn, paths, name="Extracting image features (%d images)" % len(paths), view="extract",
                on_progress=lambda f, m: self._extract_progress(f, len(paths)),
                on_done=lambda results: self._extracted(paths, results, cfg, name, replace_id, ex, folders),
                on_error=lambda exc, text: self._extract_end("Extract failed: %s" % exc, "error"),
                on_cancel=lambda: None)

        self.submit(ij.sites_job, self.app.ws, folders, None, name="Listing the images to extract", view="extract_list",
                    on_done=listed, on_error=lambda exc, text: self._extract_end("Extract failed: %s" % exc, "error"))
        return True

    def _extract_progress(self, fraction: Optional[float], n: int) -> None:
        f = float(fraction or 0.0)
        self.extract_state["progress"] = f
        self.ex_bar.configure(value=f)
        self.ex_msg.configure(text="%d of %d images" % (int(round(f * n)), n))

    def _extracted(self, paths: List[str], results: List[Any], cfg: Dict[str, Any], name: str,
                   replace_id: Optional[int], ex: Dict[str, Any], folders: List[str]) -> None:
        if not self.extract_state["running"]:
            return
        self.ex_msg.configure(text="Fitting the PCA and saving %s..." % name)

        def assembled(res: Any) -> None:
            if not self.extract_state["running"]:
                return
            failed = dict(res.failed)

            def saved(set_id: int) -> None:
                meta = dict(self.app.settings.get("images.set_meta", {}) or {})
                meta[str(set_id)] = {"channels": list(ex["channels"]), "folders": folders}
                self.app.settings.set("images.set_meta", meta)
                self.last_result = {"set_id": set_id, "name": name, "n_images": int(len(res.features)),
                                    "n_columns": len(res.columns), "failed": failed}
                self.extract_state["result"] = dict(self.last_result)
                self.timing["extract_s"] = time.perf_counter() - self._ex_t0
                self._show_result()
                self._extract_end("Saved %s: %d images, %d columns, %d failed." % (
                    name, len(res.features), len(res.columns), len(failed)), "ok")
                self._reload_sets(select=set_id)
                self.act_set_page("sets")

            self.submit(ij.save_set_job, self.app.store, name, res, cfg, replace_id, name="Saving %s" % name,
                        view="extract_save", on_done=saved,
                        on_error=lambda exc, text: self._extract_end("Saving failed: %s" % exc, "error"))

        self.submit(ij.assemble_job, paths, results, cfg, name="Fitting the image PCA", view="extract_assemble",
                    on_done=assembled, on_error=lambda exc, text: self._extract_end("Extract failed: %s" % exc, "error"))

    def act_cancel_extract(self) -> None:
        """Returns at once: the map, the assembly and the save are cancelled; nothing is saved."""
        if not self.extract_state["running"]:
            return
        for v in ("extract_list", "extract", "extract_assemble", "extract_save"):
            self.app.jobs.cancel_key(self.key(v))
        self._extract_end("Extract cancelled: no feature set was saved.", "info")

    def _extract_ui(self, running: bool, text: str) -> None:
        self.ex_btn.configure(state="disabled" if running else "normal")
        self.ex_cancel.configure(state="normal" if running else "disabled")
        self.ex_msg.configure(text=text)
        if not running:
            self.ex_bar.configure(value=0.0)

    def _extract_end(self, text: str, kind: str) -> None:
        self.extract_state["running"] = False
        self.extract_handle = None
        self._extract_ui(False, text)
        self.status(text, kind)

    def _show_result(self) -> None:
        r = self.last_result
        if not r:
            return
        self.result_label.configure(text="Feature set %s: %d images, %d columns, %d failed" % (
            r["name"], r["n_images"], r["n_columns"], len(r["failed"])))
        self.failed_btn.configure(state="normal" if r["failed"] else "disabled")

    def act_show_failed(self) -> Any:
        r = self.last_result
        if not r or not r["failed"]:
            return None
        import os
        lines = ["%s: %s" % (os.path.basename(p), why) for p, why in sorted(r["failed"].items())]
        return self.app.show_notes("%s: %d images failed" % (r["name"], len(lines)), lines)

    # ================================================================================== feature sets
    def act_set_page(self, page: str) -> None:
        if page not in self.pages:
            return
        self.page = page
        self.page_bar.set(page)
        for k, pg in self.pages.items():
            if k == page:
                pg.grid()
            else:
                pg.grid_remove()

    def _reload_sets(self, select: Optional[int] = None) -> None:
        if self.app.store is None:
            return
        meta = dict(self.app.settings.get("images.set_meta", {}) or {})
        self.submit(ij.sets_job, self.app.store, meta, name="Reading the feature sets", view="sets",
                    on_done=lambda s: self._sets_done(s, select))

    def _sets_done(self, sets: List[Dict[str, Any]], select: Optional[int]) -> None:
        self.sets = sets
        self.set_tree.delete(*self.set_tree.get_children())
        shown = []
        for s in sets:
            vals = (s["created_at"][:16].replace("T", " "), s["n_images"], s["n_columns"], s["n_failed"], s["settings"])
            self.set_tree.insert("", "end", iid=str(s["id"]), text=s["name"], values=vals)
            shown.append((s["name"], vals))
        hscroll.reset(self.set_tree)
        hscroll.fit_items(self.set_tree, shown, grow="settings")
        if select is not None and self.set_tree.exists(str(select)):
            self.set_tree.selection_set(str(select))
            self.act_select_set(select)
        if not self.ex_name.get().strip() or self.ex_name.get().strip() in [s["name"] for s in sets]:
            self.ex_name.set(ij.next_set_name([s["name"] for s in sets]))

    def _set_picked(self) -> None:
        sel = self.set_tree.selection()
        if sel:
            self.act_select_set(int(sel[0]))

    def act_select_set(self, set_id: int) -> None:
        if self.pc is not None and self.pc.get("set_id") == int(set_id):
            return
        self.submit(ij.pc_job, self.app.store, self.app.ws, int(set_id), name="Reading the feature set",
                    view="pc", on_done=self._pc_done)

    def _pc_done(self, pc: Dict[str, Any]) -> None:
        self.pc = pc
        s = next((x for x in self.sets if x["id"] == pc["set_id"]), None)
        if not pc["has_pc"] or len(pc["x"]) < 2:
            self.pc_chart.show_message("This set has no PCA columns (PCA was off or under 3 images)")
            return
        self.pc_chart.set_data(pc["x"], pc["y"], groups=pc["groups"], labels=pc["labels"],
                               annotation="n = %d" % len(pc["x"]))
        self.pc_chart.set_axis_labels("PC1", "PC2")
        # the title is the set and the axes; the hint is a caption under the plot, so a short window that
        # cuts the title keeps it (walk 1280, W3-ui-tabs-d)
        self.pc_chart.set_title("%s: PC1 against PC2" % (s["name"] if s else ""))
        self.pc_hint.configure(text="Hover a point: its image on the right. Click it: open it in the viewer.")

    def act_pc_hover(self, index: Any) -> None:
        if index is None or self.pc is None or not (0 <= int(index) < len(self.pc["paths"])):
            return
        i = int(index)
        path = self.pc["paths"][i]
        self.preview_text = self.pc["labels"][i]
        key = (path, 96)
        ph = self.photos.get(key)
        if ph is not None:
            self.preview.configure(image=ph, text=self.preview_text)
            return
        self.preview.configure(text=self.preview_text + "\n(loading...)", image="")
        from semlab.data import make_thumbnail

        def made(png: str) -> None:
            if self.preview_text != self.pc["labels"][i]:
                return
            try:
                self.preview_photo = tk.PhotoImage(file=png, master=self.preview)
            except tk.TclError:
                return
            self.preview.configure(image=self.preview_photo, text=self.preview_text)

        self.submit_process(make_thumbnail, path, theme.px(96), self.app.ws.thumbs_dir, name="Thumbnail",
                            view="pc_preview", on_done=made,
                            on_error=lambda exc, text: self.preview.configure(
                                text="%s\nNo thumbnail: %s" % (self.preview_text, exc), image=""))

    def act_pc_click(self, index: Any) -> None:
        if index is None or self.pc is None or not (0 <= int(index) < len(self.pc["paths"])):
            return
        self.act_set_page("images")
        self.act_open_path(self.pc["paths"][int(index)])

    def act_delete_set(self, set_id: Optional[int] = None, confirm: Optional[bool] = None) -> bool:
        """Asks once, naming the experiments that used the set (they keep their record)."""
        if set_id is None:
            sel = self.set_tree.selection()
            if not sel:
                self.status("Pick a saved set to delete.", "warn")
                return False
            set_id = int(sel[0])
        s = next((x for x in self.sets if x["id"] == int(set_id)), None)
        if s is None:
            return False

        def users(names: List[str]) -> None:
            used = (" It was used by %s; those runs keep their record." % ", ".join(names)) if names else \
                " No experiment used it."
            self.question = "Delete the feature set %s (%d images, %d columns)?%s" % (
                s["name"], s["n_images"], s["n_columns"], used)
            if not self.app.confirm("Delete feature set", self.question, confirm):
                return
            self.submit(ij.delete_set_job, self.app.store, int(set_id), name="Deleting %s" % s["name"],
                        view="delete_set", on_done=lambda r: (self.status("Deleted %s." % s["name"], "ok"),
                                                              self._forget_set(int(set_id))))

        self.submit(ij.users_job, self.app.store, int(set_id), name="Who used the set", view="set_users",
                    on_done=users)
        return True

    def _forget_set(self, set_id: int) -> None:
        if self.pc is not None and self.pc.get("set_id") == set_id:
            self.pc = None
            self.pc_chart.clear()
        meta = dict(self.app.settings.get("images.set_meta", {}) or {})
        meta.pop(str(set_id), None)
        self.app.settings.set("images.set_meta", meta)
        self._reload_sets()
        self.app.bus.publish("images", folder=None)

    # ================================================================================== test hook
    def test_state(self) -> Dict[str, Any]:
        st = TabBase.test_state(self)
        ov = self.overview or {"folders": [], "channels": [], "n_images": 0, "unmatched": 0}
        st.update(self.folders.page_state())
        st.update({
            "channels": [(c, lab) for c, lab, _n in ov["channels"]], "channel": self.channel,
            "n_cells": self.items["n"], "visible": self.grid_w.visible_range(), "photos": len(self.photos),
            "thumbs_made": len(self.png), "failed": dict(self.failed), "size": self.size, "cell_px": self.grid_w.cell_px,
            "canvas_items": self.grid_w.items_count(),
            "positions": None if self.positions is None else {
                "on": bool(self.pos_var.get()), "n": 0 if self.positions.get("px") is None else len(self.positions["px"]),
                "px": None if self.positions.get("px") is None else [tuple(map(float, q)) for q in self.positions["px"]],
                "feature": self.positions.get("feature"), "carearea": self.positions.get("carearea"),
                "words": self.positions.get("words", ""), "marks": self.view.drawn_marks,
                "layers": [(L.get("name"), len(L["px"])) for L in self.view.layers()],
                "bar": self.pos_bar.page_state(), "map_marked": self.pos_map.marked(),
                "map_scale": bool(self.pos_map.own_scale),
                "view_marked": self.view.marked()},
            "positions_on": bool(self.pos_var.get()),
            "viewer": {"path": self.view_path, "site": self.view_meta.get("site"),
                       "channel": self.view_meta.get("channel"), "title": self.view_title.whole_text,
                       "info": self.info_text, "contrast": self.contrast,
                       "contrast_words": ij.contrast_words(self.loaded), "loaded": self.loaded is not None,
                       "shape": self.loaded["shape"] if self.loaded else None,
                       "channels": [c for c, _p in self.view_channels],
                       "zoom": getattr(getattr(self.view, "_tr", None), "sx", None)},
            "page": self.page, "extract": dict(self.extract_state),
            "sets": [{k: s[k] for k in ("id", "name", "n_images", "n_columns", "n_failed", "settings", "created_at")}
                     for s in self.sets],
            "pc": {"set_id": self.pc["set_id"], "n": len(self.pc["x"]), "has_pc": self.pc["has_pc"]} if self.pc else None,
            "preview": self.preview_text, "question": self.question, "timing": dict(self.timing),
            "result_line": self.result_label.cget("text"), "pc_hint": self.pc_hint.cget("text"),
            "grid_margins": self.grid_w.margins(),
        })
        return st


def _meta_of_path(ctx: Any, ws: Any, path: str) -> Optional[Dict[str, Any]]:
    imgs = ws.images()
    hit = imgs.loc[imgs["path"] == path]
    if not len(hit):
        return None
    r = hit.iloc[0]
    return {"site": int(r["site"]), "channel": str(r["channel"]), "lot": str(r["LOTID"]), "wafer": str(r["WAFERID"]),
            "folder": str(r["folder"])}
