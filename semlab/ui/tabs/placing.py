"""The Place page of the Images tab (W8-ui-image-positions; decisions D-50, D-51, D-52, D-53, D-55).

One screen, no wizard (D-52 point 3): the site's image, its y profile beside it sharing the image's rows, its x profile
under it sharing its columns, and the csv's positions of the site (row / col) beside them. The user picks a peak on
each profile (a click snaps to the nearest peak) and a position in the csv's plot: that position's row and column are
pinned to the two peaks (`semlab.ml.profiles.pin`, a thread job), and the rest of the csv's rows and columns follow by
order (D-53). Arrow keys move the comb one peak (Up / Down the rows, Left / Right the columns). The csv's rows and
columns are ticks on the profiles with the sentence of how they sit; the scale is said from the pitch; bright or dark
starts at the program's guess; the turn of 90 is proposed (by pitch, then counts, then extents) and a flip is never
chosen silently (the pin's words say when the profiles cannot tell; the score's map decides, or the user).

"Adjust by hand" (a row of its own, always there; its controls work while it is ticked) holds drag, scale, turn 90,
flip x, flip y, the numeric fields and two points. "Use for this csv and care area" stores the placement and the
fitted sites' own offsets; Undo takes the last change back; Leave (Esc) goes back to the stored placement.

The right column holds the pages Sites (the other sites fitted in a process job, each with how it sits), Refine (the
refinement as a process job: the mean structure large with its best point, a click names another; the list of
positions with move and match, the badly matched marked and left out unless taken in; the distribution sentence) and
Proof (the placement score with its chance and the offset map with its peak and the flip margin, "Use the map's
peak", "Accept this placement"). On a tall tab the csv's position plot stands above them; on a short one (the
window's height alone, FOLD_HEIGHT) it is the first page among them (D-55: by the window's size, never by the data).

Every read and every number is a job: the store and the profiles in thread jobs, `fit_sites`, `refine_positions`,
`placement_score` and `offset_map` in the process pool (key: the newest wins); a cancel stops them.
"""
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence

from semlab.ui import placing_jobs as pj
from semlab.ui import theme
from semlab.ui.images_jobs import channel_label
from semlab.ui.tabs.placing_choice import ChoiceMixin
from semlab.ui.tabs.placing_found import FoundMixin
from semlab.ui.tabs.placing_lines import LinesMixin
from semlab.ui.tabs.placing_save import SaveMixin
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets import hscroll
from semlab.ui.widgets.hscroll import host, seal
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.tooltip import Tooltip

FOLD_HEIGHT = 700           # a page lower than this (screen px; 1280x775: about 540, 2048x1152: about 880) folds
SIDE_WIDE_AT = 1150         # a tab this wide (theme px; 1920x1080 at 125 %: about 1250) gives the side column ...
SIDE_WIDE_MIN = 415        # ... this least width (W11-ui-split: the image takes the rest; sentences are cut after a whole
#                            word with the whole in a tip); narrower windows keep 300. D-59: the image keeps 1100 px at
#                            1920x1080, so this does not grow: the Refine pane's rows are made to fit it (519 px at 125 %;
#                            W13-ui-save-polish: the Best point row asked 544 and its Strip spinbox was cut)
CSV_RING =(255, 212, 59)   # the csv's own positions (level 1): amber rings
GRID_DOT = (64, 192, 255)   # the image's grid (level 2) and the refined points: blue dots
NOT_FOUND = (240, 62, 62)   # a position whose structure was not found: a red cross
BEST = (232, 89, 12)


class PlacePage(LinesMixin, FoundMixin, ChoiceMixin, SaveMixin, object):
    """Built into the Images tab's main card (its page "place"); the tab forwards `act_place_<name>` and its
    `test_state()["place"]` is `page_state()`."""

    def __init__(self, tab: Any, parent: Any) -> None:
        self.tab = tab
        self.app = tab.app
        self.frame = parent
        self.did = None             # type: Optional[int]
        self.csv_name = ""
        self.book = None            # type: Optional[Dict[str, Any]]
        self._keep_site = None      # type: Optional[int]
        self.ca = None              # type: Optional[str]
        self.site = None            # type: Optional[int]
        self.channel = None         # type: Optional[str]
        self.crop = 0
        self.roi = None             # type: Optional[tuple]
        self.polarity = None        # type: Optional[str]
        self.data = None            # type: Optional[Dict[str, Any]]
        self.picks = {"row": None, "col": None, "index": None}    # type: Dict[str, Any]
        self.pin = None             # type: Any
        self.turn = 0.0             # the turn the pin starts from (proposed, or set by hand)
        self.flip = "none"          # the flip the pin starts from (by hand or the map)
        self.decide_flip = True
        self.turn_by_hand = False   # E-523: the user's Turn 90 (or a stored placement) told the turn
        self._roi_where = None      # type: Optional[tuple]   E-522: the csv, care area and folder of the ROI
        self.work = None            # type: Any       the placement on screen (not stored until Use)
        self.work_by = ""
        self.stored = None          # type: Any
        self.offsets = {}           # type: Dict[int, Any]
        self.undo_stack = []        # type: List[tuple]
        self.fit = None             # type: Any
        self.refined = None         # type: Any
        self.refined_stored = False
        self.best_point = None      # type: Optional[tuple]
        self.taken_in = {}          # type: Dict[int, set]
        self.score = None           # type: Any
        self.omap = None            # type: Any
        self.way = None             # type: Optional[int]
        self.proof_words = ""
        self.accepted = False
        self.two = []               # type: List[tuple]
        self.flip_result = None     # type: Optional[Dict[str, Any]]   the four flips scored at the comb (part B 4)
        self.message = ""
        self.running = {}           # type: Dict[str, str]
        self.timing = {}            # type: Dict[str, float]
        self.side_page = "sites"
        self.large = None           # type: Any    the Large view window while it is open (W15 E)
        self.contrast = pj.CONTRAST_DEFAULT     # type: tuple    the picture's range of grey levels, percentiles (W15 C)
        self.csv_view = False      # a short window: the csv's plot, not the step's controls, is in the cell
        self.sum_shown = {"place": "", "refine": ""}   # type: Dict[str, str]
        self.short = None           # type: Optional[bool]
        self._side_min = None       # type: Optional[int]    the side column's least width now (screen px)
        self.shown = False
        self._marks_key = None
        self._two_on = False
        self._placed = None         # type: Any
        self._ch_pairs = []         # type: List[tuple]
        self._lines_init()
        self._found_init()
        self._choice_init()
        self._save_init()
        self._build()

    # ===================================================================================== layout
    def _build(self) -> None:
        P = theme.px
        f = self.frame
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=0, minsize=P(300))
        f.rowconfigure(2, weight=1)
        # row 0: what is placed (its first line) and how the image is read (its second, with "Adjust by hand"): two
        # lines, so nothing is cut at 1280x775 (D-55)
        top = self.bar = ttk.Frame(f)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, P(3)))
        bar = self.bar1 = ttk.Frame(top)
        bar.pack(side="top", fill="x")
        mid = self.bar2 = ttk.Frame(top)
        mid.pack(side="top", fill="x", pady=(P(3), 0))
        self.csv_label = CutLabel(bar, text="No csv: pick a folder linked to a csv", chars=2)
        ttk.Label(bar, text="Care area").pack(side="left")
        self.ca_var = tk.StringVar()
        self.ca_cb = ttk.Combobox(bar, textvariable=self.ca_var, state="readonly", width=6)
        self.ca_cb.pack(side="left", padx=(P(3), P(6)))
        self.ca_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_carearea(self.ca_var.get()))
        ttk.Label(bar, text="Site").pack(side="left")
        self.site_var = tk.StringVar()
        self.site_cb = ttk.Combobox(bar, textvariable=self.site_var, state="readonly", width=3)
        self.site_cb.pack(side="left", padx=(P(3), 0))
        self.site_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_site(self.site_var.get()))
        ttk.Button(bar, text="<", width=-2, style="Small.TButton", command=lambda: self.act_step(-1)).pack(
            side="left", padx=(P(2), 0))
        ttk.Button(bar, text=">", width=-2, style="Small.TButton", command=lambda: self.act_step(1)).pack(
            side="left", padx=(P(1), P(4)))
        ttk.Label(bar, text="Channel").pack(side="left")
        self.ch_var = tk.StringVar()
        self.ch_cb = ttk.Combobox(bar, textvariable=self.ch_var, state="readonly", width=7)
        self.ch_cb.pack(side="left", padx=(P(3), P(4)))
        self.ch_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_channel(self.ch_var.get()))
        # the pixel size in force and where it comes from (D-56 and the owner's answer: typed by the user it wins;
        # cleared, the automatic choice is back), in its own room from the start (D-55)
        self.pixel_var = tk.StringVar()
        self.pixel_entry = ttk.Entry(bar, textvariable=self.pixel_var, width=3)
        self.pixel_entry.pack(side="left", padx=(P(3), P(2)))
        self.pixel_entry.bind("<Return>", lambda e=None: self.act_set_pixel(self.pixel_var.get()))
        self.pixel_src = CutLabel(bar, text="nm/px", chars=11, anchor="w")
        self.pixel_src.pack(side="left")
        self.pixel_tip = Tooltip(self.pixel_entry, lambda e=None: self._pixel_tip())
        self.pixel_typed = None     # type: Optional[float]
        self._build_structure(bar)
        self.csv_label.pack(side="left", fill="x", expand=True, padx=(P(4), 0))
        # W11-ui-recipe A4 (the main's decision): in the Lines kind "Data bar" and "Adjust by hand" stand in the first row, after
        # the kind switch, and this second row is not there (its height goes to the side column's chart); the three are
        # children of `top` so that either row can hold them (`_grid_rows_shown`)
        self.crop_label = ttk.Label(top, text="Data bar")
        self.crop_label.pack(in_=mid, side="left")
        self.crop_var = tk.StringVar(value="0")
        self.crop_sb = ttk.Spinbox(top, from_=0, to=400, width=4, textvariable=self.crop_var,
                                   command=lambda: self.act_set_crop(self.crop_var.get()))
        self.crop_sb.pack(in_=mid, side="left", padx=(P(3), P(4)))
        self.crop_sb.bind("<Return>", lambda e=None: self.act_set_crop(self.crop_var.get()))
        # W11-ui-split (D-59 point 3): one of each. The Grid kind's controls stand in two frames the Lines kind does not
        # show: the Bright / Dark pair of the grid (the Lines kind has one pair per projection, beside its ROI) and the
        # rest (Draw ROI, Whole, Flip, Turn 0 ok, with the hand row below); "Adjust by hand" brings the second back
        self.grid_row = ttk.Frame(mid)
        self.grid_row.pack(side="left")
        self.pol_seg = Segmented(self.grid_row, [("bright", "Bright"), ("dark", "Dark")], value="bright",
                                 on_change=lambda v: self.act_set_polarity(v))
        self.pol_seg.pack(side="left")
        self.pol_tip = Tooltip(self.pol_seg, lambda e=None: self._polarity_tip())
        self.grid_bits = ttk.Frame(self.grid_row)
        self.grid_bits.pack(side="left")
        self.roi_btn = ttk.Button(self.grid_bits, text="Draw ROI", width=-4, command=lambda: self.act_draw_roi())
        self.roi_btn.pack(side="left", padx=(P(6), 0))
        self.whole_btn = ttk.Button(self.grid_bits, text="Whole", width=-4, command=lambda: self.act_set_roi(None))
        self.whole_btn.pack(side="left", padx=(P(2), 0))
        self.adjust_var = tk.BooleanVar(value=False)
        self.adjust_cb = ttk.Checkbutton(top, text="Adjust by hand", variable=self.adjust_var,
                                         command=lambda: self.act_adjust(self.adjust_var.get()))
        self.adjust_cb.pack(in_=mid, side="right")
        # the flip the profiles cannot tell (part B 4): the four ways scored at the comb, the user picks one
        ttk.Label(self.grid_bits, text="Flip").pack(side="left", padx=(P(4), 0))
        self.flip_var = tk.StringVar(value="")
        self.flip_cb = ttk.Combobox(self.grid_bits, textvariable=self.flip_var, state="readonly", width=11,
                                    values=list(pj.FLIP_WAYS))
        self.flip_cb.pack(side="left", padx=(P(3), 0))
        self.flip_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_pick_flip(
            self.flip_var.get().split(" ")[0]))
        # the turn on screen is right (with the profiles unable to tell 0 from 90 it keeps turn 0 without two Turn 90):
        # always there, only its state changes (D-55)
        self.turn_ok_btn = ttk.Button(self.grid_bits, text="Turn 0 ok", width=-4, command=lambda: self.act_turn_ok())
        self.turn_ok_btn.pack(side="left", padx=(P(3), 0))
        self.turn_ok_tip = Tooltip(self.turn_ok_btn, lambda e=None: self._turn_ok_tip())
        self.turn_ok_btn.state(["disabled"])
        # the sentence of the four flips stands first in the words under the views (1280x775 has no room here)
        # row 1: the other ways by hand (D-52), a row of its own from the start (D-55), enabled by the tick above
        hand = self.hand = ttk.Frame(f)
        hand.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, P(3)))
        self.drag_var = tk.BooleanVar(value=False)
        self.hand_widgets = []      # type: List[Any]
        w = ttk.Checkbutton(hand, text="Drag", variable=self.drag_var, command=lambda: self.act_drag(self.drag_var.get()))
        w.pack(side="left")
        self.hand_widgets.append(w)
        # the scale as a person reads it: pixels per csv unit with the unit named when known, thousands separated,
        # never an exponent (part B 1); the field keeps its width (D-55), the other units in its tip
        self.scale_unit = ttk.Label(hand, text="px/unit", width=7, anchor="e")
        self.scale_unit.pack(side="left", padx=(P(6), P(2)))
        self.scale_var = tk.StringVar()
        w = self.scale_entry = ttk.Entry(hand, textvariable=self.scale_var, width=10)
        w.pack(side="left")
        w.bind("<Return>", lambda e=None: self.act_apply_fields())
        self.scale_tip = Tooltip(w, lambda e=None: self._scale_tip())
        self.hand_widgets.append(w)
        for text, cmd in (("Turn 90", lambda: self.act_turn()), ("Flip x", lambda: self.act_flip("x")),
                          ("Flip y", lambda: self.act_flip("y"))):
            w = ttk.Button(hand, text=text, width=-4, command=cmd)
            w.pack(side="left", padx=(P(3), 0))
            self.hand_widgets.append(w)
        ttk.Label(hand, text="Offset").pack(side="left", padx=(P(6), P(2)))
        self.ox_var, self.oy_var = tk.StringVar(), tk.StringVar()
        for var in (self.ox_var, self.oy_var):
            w = ttk.Entry(hand, textvariable=var, width=6)
            w.pack(side="left", padx=(0, P(2)))
            w.bind("<Return>", lambda e=None: self.act_apply_fields())
            self.hand_widgets.append(w)
        w = ttk.Button(hand, text="Apply", width=-4, command=lambda: self.act_apply_fields())
        w.pack(side="left", padx=(P(2), 0))
        self.hand_widgets.append(w)
        w = self.two_btn = ttk.Button(hand, text="Two points", width=-4, command=lambda: self.act_two_points())
        w.pack(side="left", padx=(P(6), 0))
        self.hand_widgets.append(w)
        self.hand_note = CutLabel(hand, text="", style="Muted.TLabel")
        self.hand_note.pack(side="left", fill="x", expand=True, padx=(P(6), 0))
        # row 2: the views (left) and the right column
        views = self.views = ttk.Frame(f)
        views.grid(row=2, column=0, sticky="nsew")
        views.columnconfigure(0, weight=1)
        views.rowconfigure(0, weight=1)
        from semlab.ui.widgets.placeview import ProfileView, marked_diemap_class, marked_image_class
        self.img = marked_image_class()(views, width=P(320), height=P(240))
        self.img.grid(row=0, column=0, sticky="nsew")
        self.img.set_empty_message("Pick a folder linked to a csv: its sites come here")
        self.img.set_title("Site")
        self.img.on_mark_tip(self._mark_tip)
        self.img.on_click(self._image_clicked)
        self.img.on_pick(self._mark_picked)
        self.img.on_drag(self._dragged)
        self.img.on_roi(self._roi_drawn)
        self.img.on_hover(self._image_hover)
        # W15 J4: the corner below this column holds the contrast slider, at least 110 px wide: so is the column (the views
        # keep their 1100 px together; the image gives the difference)
        self.yprof = ProfileView(views, "y", self.img, on_click=self._row_clicked, thickness=max(P(64), 110))
        self.yprof.grid(row=0, column=1, sticky="ns", padx=(P(2), 0))
        self.xprof = ProfileView(views, "x", self.img, on_click=self._col_clicked, thickness=P(48))
        self.xprof.grid(row=1, column=0, sticky="ew", pady=(P(2), 0))
        # W15 C: the corner (below the y profile, beside the x profile) was empty: the picture's contrast range stands
        # there, its size the corner's own (nothing moves). A double click puts it back to 1 - 99 %.
        self.corner = ttk.Frame(views)
        self.corner.grid(row=1, column=1, sticky="nsew")
        self.corner.grid_propagate(False)
        self.corner.columnconfigure(0, weight=1)
        from semlab.ui.widgets.rangeslider import RangeSlider
        self.contrast_slider = RangeSlider(self.corner, 0.0, 100.0, self.contrast[0], self.contrast[1],
                                           on_change=self._contrast_moved, width=max(P(60), 110))
        self.contrast_slider.grid(row=0, column=0, sticky="ew", pady=(P(2), 0))
        self.contrast_label = ttk.Label(self.corner, text="1 - 99 %", style="Muted.TLabel", anchor="center")
        self.contrast_label.grid(row=1, column=0, sticky="ew")
        self.contrast_slider.bind("<Double-Button-1>", lambda e=None: self.act_reset_contrast(), add="+")
        Tooltip(self.contrast_slider, lambda e=None: self._contrast_tip())
        # W11-ui-recipe A1: one width for every step (a pane's own request moved the image 32 px between Place and
        # Refine): the column is as wide as `_fit_fold` says and a pane takes what it is given (its sentences are CutLabels)
        side = self.side = ttk.Frame(f, width=P(300), height=P(200))
        side.grid_propagate(False)
        side.grid(row=2, column=1, sticky="nsew", padx=(P(6), 0))
        side.columnconfigure(0, weight=1)
        side.rowconfigure(0, weight=1, minsize=P(125))     # the csv positions chart stays readable (not "Too small")
        side.rowconfigure(2, weight=1)
        self.csv_host = ttk.Frame(side)
        self.csv_host.grid(row=0, column=0, sticky="nsew")
        self.csv_host.columnconfigure(0, weight=1)
        self.csv_host.rowconfigure(0, weight=1)
        self.pos_plot = marked_diemap_class()(self.csv_host, width=P(280), height=P(110))
        self.pos_plot.grid(row=0, column=0, sticky="nsew")
        self.pos_plot.set_empty_message("The csv's positions of the site")
        self.pos_plot.set_title("csv positions")
        self.pos_plot.on_select(self._pos_picked)
        self.pos_plot.on_hover(self._pos_hover)
        self._build_choice(self.csv_host)       # W15: "Positions of", the check box and the sentence under the plot
        # W11-ui-split (D-59 point 2): above the step's controls, one line for each finished step before it (what was
        # decided and the number that mattered), a click goes back to it. The two lines are there for every step (no
        # change of size when the step changes); a short window (FOLD_HEIGHT) also gets the switch between the
        # step's controls and the csv's positions plot, which then share one cell
        sm = self.side_sum = ttk.Frame(side)
        sm.grid(row=1, column=0, sticky="ew", pady=(0, 0))
        sm.columnconfigure(0, weight=1)
        self.sum_labels = {}        # type: Dict[str, Any]
        for k, step in enumerate(("place", "refine")):
            lab = CutLabel(sm, text="", lines=1, cursor="hand2")
            lab.grid(row=k, column=0, sticky="ew")
            lab.bind("<Button-1>", lambda e=None, st=step: self.act_goto(st))
            self.sum_labels[step] = lab
        self.view_seg = Segmented(sm, [("step", "Controls"), ("csv", "csv plot")], value="step",
                                  on_change=lambda v: self.act_side("csv" if v == "csv" else self.side_page))
        self.view_seg.grid(row=0, column=1, rowspan=2, sticky="e", padx=(P(4), 0))
        self.view_seg.grid_remove()
        self.pane_host = ttk.Frame(side)
        self.pane_host.grid(row=2, column=0, sticky="nsew")
        self.pane_host.columnconfigure(0, weight=1)
        self.pane_host.rowconfigure(0, weight=1)
        self.panes = {}     # type: Dict[str, Any]
        self._build_sites(self._pane("sites"))
        self._build_lines(self._pane("lines"))
        self._build_refine(self._pane("refine"))
        self._build_proof(self._pane("proof"))
        # row 3: the sentences; row 4: the actions and what is stored
        self.words = CutLabel(f, text="", lines=2)
        self.words.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(P(1), 0))
        act = self.act_row = ttk.Frame(f)
        act.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(P(1), 0))
        self.use_btn = ttk.Button(act, text="Use for this csv and care area", style="Accent.TButton", width=-4,
                                  command=lambda: self.act_use())
        self.use_btn.pack(side="left")
        self.undo_btn = ttk.Button(act, text="Undo", width=-4, command=lambda: self.act_undo())
        self.undo_btn.pack(side="left", padx=(P(3), 0))
        self.leave_btn = ttk.Button(act, text="Leave (Esc)", width=-4, command=lambda: self.act_leave())
        self.leave_btn.pack(side="left", padx=(P(3), 0))
        self.cancel_btn = ttk.Button(act, text="Cancel", width=-4, command=lambda: self.act_cancel(), state="disabled")
        self.cancel_btn.pack(side="left", padx=(P(3), 0))
        self.bar_busy = ttk.Progressbar(act, mode="determinate", maximum=1.0, length=P(70))
        self.bar_busy.pack(side="left", padx=(P(6), 0))
        # W15 E: the Large view (a window with the image and both projections large), in the row that is here
        self.large_btn = ttk.Button(act, text="Large view...", width=-4, command=lambda: self.act_large_view())
        self.large_btn.pack(side="left", padx=(P(6), 0))
        Tooltip(self.large_btn, lambda e=None: "The image and its two projections in a window of their own (it follows this page)")
        # W15 round 6: nothing of the fit is drawn over the image unless this is on (round 4's edge ticks went); it draws the
        # lines across the whole image and across the projections. The marks on the projections stand either way.
        self.lines_var = tk.BooleanVar(value=False)         # round 6: off, nothing over the image
        self.lines_check = ttk.Checkbutton(act, text="Lines", variable=self.lines_var, style="TCheckbutton",
                                           command=lambda: self.act_show_lines(self.lines_var.get()))
        self.lines_check.pack(side="left", padx=(P(6), 0))
        Tooltip(self.lines_check, lambda e=None: "Draw the lines and gaps the fit found across the whole image and its "
                                                 "projections. Off (the default): nothing is drawn over the image, the "
                                                 "marks on the projections stay and a click on one leaves its line out. "
                                                 "Rows and columns the comb places by the grid (no line or gap measured) "
                                                 "are drawn dashed blue, measured ones solid green; a click on a line "
                                                 "drawn over the image works as on the projection.")
        # D-59 point 3: the stored placement's words and the proof's words are two lines of their own, conclusions in the
        # normal text colour
        two = ttk.Frame(act)
        two.pack(side="left", fill="x", expand=True, padx=(P(6), 0))
        self.stored_label = CutLabel(two, text="", lines=1)
        self.stored_label.pack(side="top", fill="x")
        self.proof_line = CutLabel(two, text="", lines=1)
        self.proof_line.pack(side="top", fill="x")
        for wdg in (self.img, self.yprof, self.xprof, self.pos_plot):
            for key, step in (("<Up>", ("row", -1)), ("<Down>", ("row", 1)), ("<Left>", ("col", -1)),
                              ("<Right>", ("col", 1))):
                wdg.bind(key, lambda e=None, s=step: self.act_key(s[0], s[1]), add="+")
            wdg.bind("<Escape>", lambda e=None: self.act_leave(), add="+")
            wdg.bind("<ButtonPress-1>", lambda e=None, w=wdg: self._focus(w), add="+")
        f.bind("<Configure>", lambda e=None: self._fit_fold(), add="+")
        self._set_hand_enabled(False)
        self._show_side()
        self._enable()

    def _pane(self, name: str) -> Any:
        p = ttk.Frame(self.pane_host)
        p.grid(row=0, column=0, sticky="nsew")
        p.grid_remove()
        p.columnconfigure(0, weight=1)
        self.panes[name] = p
        return p

    def _build_sites(self, p: Any) -> None:
        P = theme.px
        p.rowconfigure(1, weight=1)
        r = ttk.Frame(p)
        r.grid(row=0, column=0, sticky="ew")
        self.fit_btn = ttk.Button(r, text="Fit the other sites", width=-4, command=lambda: self.act_fit_sites())
        self.fit_btn.pack(side="left")
        cols = ("offset", "rows", "cols", "rms", "sits")
        self.sites_host = host(p)       # W15 L: the bar under the list; the host keeps the pane's width
        self.sites_tree = ttk.Treeview(self.sites_host, columns=cols, show="tree headings", selectmode="browse", height=4)
        self.sites_tree.heading("#0", text="Site")
        self.sites_tree.column("#0", width=P(46), stretch=False)
        for k, t, wd in (("offset", "Offset px", 86), ("rows", "Rows", 40), ("cols", "Cols", 40),
                         ("rms", "rms", 40), ("sits", "Sits", 50)):
            self.sites_tree.heading(k, text=t)
            self.sites_tree.column(k, width=P(wd), stretch=k == "sits", anchor="e" if k != "sits" else "w")
        self.sites_tree.tag_configure("off", foreground="#c92a2a")
        seal(self.sites_host, self.sites_tree)
        self.sites_host.grid(row=1, column=0, sticky="nsew", pady=(P(3), 0))
        self.sites_tree.column("sits", stretch=False)
        self.sites_tree.bind("<<TreeviewSelect>>", lambda e=None: self._site_row_picked())
        self.sites_tip = Tooltip(self.sites_tree, self._sites_tip)
        self.fit_words = CutLabel(p, text="", lines=2)
        self.fit_words.grid(row=2, column=0, sticky="ew", pady=(P(2), 0))

    def _build_refine(self, p: Any) -> None:
        P = theme.px
        p.rowconfigure(2, weight=3)
        p.rowconfigure(4, weight=2)
        r = ttk.Frame(p)
        r.grid(row=0, column=0, sticky="ew")
        self.refine_btn = ttk.Button(r, text="Refine", width=-4, command=lambda: self.act_refine())
        self.refine_btn.pack(side="left")
        self.take_btn = ttk.Button(r, text="Take in", width=-4, command=lambda: self.act_take_in())
        self.take_btn.pack(side="left", padx=(P(3), 0))
        self._build_save_button(r)          # W13 (D-61): Save profile..., in the row that was there
        self.best_label = CutLabel(r, text="Best point: the centre", style="Muted.TLabel")
        self.best_label.pack(side="left", fill="x", expand=True, padx=(P(6), 0))
        # D-57 (W10-ui-fsw-compare): Best point, Compare and the strip's half width; there in both structures
        self._build_lines_row(p).grid(row=1, column=0, sticky="ew", pady=(P(2), 0))
        from semlab.ui.widgets.placeview import MeanLineView, marked_image_class
        self.mean_view = marked_image_class()(p, width=P(200), height=P(150))
        self.mean_view.grid(row=2, column=0, sticky="nsew", pady=(P(2), 0))
        self.mean_view.set_empty_message("The mean structure: refine to see it")
        # the mean line of each kind takes the mean structure's cell when the structure is Lines between bars
        self.line_view = MeanLineView(p)
        self.line_view.grid(row=2, column=0, sticky="nsew", pady=(P(2), 0))
        self.line_view.grid_remove()
        # no title line (E-532): its 35 px went to the picture; what it says is in the tip
        self._best_tip_text = ""
        self.mean_tip = Tooltip(self.mean_view, lambda e=None: self._best_tip_text or None)
        self.mean_view.on_click(self._best_clicked)
        self.line_tip = Tooltip(self.line_view, lambda e=None: self._line_tip_text or None)
        self.refine_words = CutLabel(p, text="", lines=1)
        self.refine_words.grid(row=3, column=0, sticky="ew")
        cols = ("rc", "kind", "x", "ypk", "yctr", "gap", "match", "found", "dx", "dy")
        self.pos_host = host(p)         # W15 L: the bar under the list
        self.pos_tree = ttk.Treeview(self.pos_host, columns=cols, displaycolumns=self.LIST_GRID, show="tree headings",
                                     selectmode="browse", height=3)
        self.pos_tree.heading("#0", text="Site")
        self.pos_tree.column("#0", width=P(42), stretch=False)
        # the widths hold the bold titles at 125 % ("Row, co", "Matcl" cut at 1280x775 in the W8 captures)
        for k, t, wd in (("rc", "Row, col", 70), ("kind", "Kind", 34), ("x", "x", 46), ("ypk", "y peak", 52),
                         ("yctr", "y centre", 58), ("gap", "Diff", 44), ("dx", "dx px", 54), ("dy", "dy px", 54),
                         ("match", "Match", 56), ("found", "Found", 50)):
            self.pos_tree.heading(k, text=t, command=lambda c=k: self.act_sort_list(c))
            self.pos_tree.column(k, width=P(wd), stretch=k == "found", anchor="e" if k != "found" else "w")
        self.pos_tree.tag_configure("bad", foreground="#c92a2a")
        seal(self.pos_host, self.pos_tree)
        self.pos_host.grid(row=4, column=0, sticky="nsew", pady=(P(2), 0))
        self.pos_tree.bind("<<TreeviewSelect>>", lambda e=None: self._pos_row_picked())

    def _build_proof(self, p: Any) -> None:
        P = theme.px
        p.rowconfigure(2, weight=1)
        r = ttk.Frame(p)
        r.grid(row=0, column=0, sticky="ew")
        ttk.Label(r, text="Check").pack(side="left")
        self.check_var = tk.StringVar(value="(proposed)")
        self.check_cb = ttk.Combobox(r, textvariable=self.check_var, state="readonly", width=12)
        self.check_cb.pack(side="left", padx=(P(3), P(4)))
        self.score_btn = ttk.Button(r, text="Score", width=-4, command=lambda: self.act_score())
        self.score_btn.pack(side="left")
        self.way_var = tk.StringVar()
        self.way_cb = ttk.Combobox(r, textvariable=self.way_var, state="readonly", width=10)
        self.way_cb.pack(side="left", padx=(P(4), 0))
        self.way_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_way(self.way_cb.current()))
        self.score_words = CutLabel(p, text="", lines=2)
        self.score_words.grid(row=1, column=0, sticky="ew", pady=(P(2), 0))
        from semlab.ui.widgets.placeview import marked_image_class
        self.map_view = marked_image_class()(p, width=P(200), height=P(120))
        self.map_view.grid(row=2, column=0, sticky="nsew")
        # no title line: the way shown is the drop-down's above it (a title left the map "Too small" at 1280x775)
        self.map_view.set_empty_message("The offset map: Score to see it")
        self.map_view.on_mark_tip(lambda li, i: self._map_tip())
        self.map_words = CutLabel(p, text="", lines=2)
        self.map_words.grid(row=3, column=0, sticky="ew")
        r2 = ttk.Frame(p)
        r2.grid(row=4, column=0, sticky="ew", pady=(P(2), 0))
        self.use_map_btn = ttk.Button(r2, text="Use the map's peak", width=-4, command=lambda: self.act_use_map())
        self.use_map_btn.pack(side="left")
        self.accept_btn = ttk.Button(r2, text="Accept this placement", style="Accent.TButton", width=-4,
                                     command=lambda: self.act_accept())
        self.accept_btn.pack(side="left", padx=(P(3), 0))
        self.proof_label = CutLabel(p, text="")
        self.proof_label.grid(row=5, column=0, sticky="ew")

    # ---------------------------------------------------------------------------- the fold (D-55)
    def _fit_fold(self) -> None:
        try:
            h = self.frame.winfo_height()
        except tk.TclError:
            return
        if h < 20:
            return
        try:        # a wide tab gives the side column the room for its sentences whole, and the height of the sentences'
            # row under the image too (W10-ui-polish: the chart of the csv positions is not squeezed)
            wide = self.frame.winfo_width() >= theme.px(SIDE_WIDE_AT)
            want = theme.px(SIDE_WIDE_MIN) if wide else theme.px(300)
            self._lines_room(wide)
            self._pick_room(wide)
            if not wide:        # the widest pane's own request: one width for every step, as wide as any needs (not less)
                for pane in self.panes.values():
                    want = max(want, pane.winfo_reqwidth())
            if want != self._side_min:
                self._side_min = want
                self.frame.columnconfigure(1, minsize=want)
                self.side.configure(width=want)
                self.side.grid(row=2, column=1, rowspan=2 if wide else 1, sticky="nsew", padx=(theme.px(6), 0))
                self.words.grid(row=3, column=0, columnspan=1 if wide else 2, sticky="ew", pady=(theme.px(1), 0))
        except tk.TclError:
            pass
        short = h < FOLD_HEIGHT
        if short == self.short:
            return
        self.short = short
        self._show_side()

    def _show_side(self) -> None:
        """Tall: the csv's plot above the step's controls. Short: the plot and the controls share the controls' cell,
        the switch (`view_seg`) between them is in the summaries' row."""
        short = bool(self.short)
        if not short:
            self.csv_view = False
        page = self.side_page
        csv = short and self.csv_view
        self.view_seg.set("csv" if csv else "step")
        if short:
            self.view_seg.grid()
            self.side.rowconfigure(0, weight=0, minsize=0)
            self.side.rowconfigure(2, weight=1)     # the cell the plot or the controls take (a tall window had set 0 for Lines)
            if csv:
                self.pane_host.grid_remove()
                self.csv_host.grid(row=2, column=0, sticky="nsew")
            else:
                self.csv_host.grid_remove()
                self.pane_host.grid()
        else:
            self.view_seg.grid_remove()
            self.side.rowconfigure(0, weight=1, minsize=theme.px(125))
            # the Lines page's sentences ask what they need; what is left goes to the chart (W10-ui-polish), the other
            # pages' lists share it
            self.side.rowconfigure(2, weight=0 if page == "lines" else 1)
            self.csv_host.grid(row=0, column=0, sticky="nsew")
            self.pane_host.grid()
        for k, w in self.panes.items():
            if k == page:
                w.grid()
            else:
                w.grid_remove()
        self._adv_cell()
        self._steps_changed()

    def act_side(self, page: str) -> None:
        """The step's controls: "sites" and "lines" are the Place step (the pane of the structure in force), "refine",
        "proof"; "csv" is the csv's plot where a short window has it in the controls' cell."""
        if page not in ("csv", "sites", "lines", "refine", "proof"):
            return
        if page == "csv":
            self.csv_view = True
        else:
            self.csv_view = False
            self.side_page = ("lines" if self.structure == "lines" else "sites") if page in ("sites", "lines") else page
        self._show_side()

    # ----------------------------------------------------------------------------- the steps (D-59)
    def step(self) -> str:
        """The step bar's step the controls are of: place | refine | proof."""
        return self.side_page if self.side_page in ("refine", "proof") else "place"

    def act_goto(self, step: str) -> None:
        """A summary line's click: back to that step."""
        self.tab.act_step(step)

    def step_states(self) -> Dict[str, Any]:
        """{step: (enabled, reason)} of the steps after Place: Refine and Proof stand on a stored placement, the
        Position features on an accepted proof."""
        ok = self.stored is not None
        need = "Store a placement first: Use for this csv and care area (Place)."
        return {"refine": (ok, need), "proof": (ok, need),
                "posfeat": (bool(self.accepted), "Accept a placement proof first: Score, then Accept this placement (Proof).")}

    def summaries(self) -> Dict[str, str]:
        """One line of each finished step: what was decided, by what, and the number that mattered ("" = not finished)."""
        out = {"place": "", "refine": "", "proof": ""}
        if self.stored is not None:
            if self.structure == "lines" and self.lines_count_words:
                how = ""
                if self.direction is not None:
                    how = "; " + pj.direction_line(self.direction) + " (%s)" % {
                        "score": "by the score", "spacings": "by the spacings", "user": "by you"}.get(
                            str(self.direction.by), str(self.direction.by))
                out["place"] = "Place: Lines between bars, %s%s" % (self.lines_count_words.strip().rstrip("."), how)
            else:
                out["place"] = "Place: %s" % pj.placement_words(self.stored)
        if self.refined_stored and self.refined is not None:
            out["refine"] = "Refine: %s" % self.refined.summary
        elif self.refined_stored and self.lines_set is not None:
            out["refine"] = "Refine: %s" % self.lines_set.get("sentence", "")
        if self.accepted:
            out["proof"] = "Proof: %s" % self.proof_words
        return out

    def _steps_changed(self) -> None:
        """What the step bar and the summary lines say, after any change that can alter them (cheap: Tk is touched only
        when a text or a state changed)."""
        step = self.step()
        sums = self.summaries()
        shown = {"place": sums["place"] if step in ("refine", "proof") else "",
                 "refine": sums["refine"] if step == "proof" else ""}
        for k, lab in self.sum_labels.items():
            if getattr(lab, "_shown_sum", None) != shown[k]:
                lab._shown_sum = shown[k]
                lab.configure(text=shown[k])
        self.sum_shown = shown
        fn = getattr(self.tab, "steps_refresh", None)
        if fn is not None:
            fn()

    # ===================================================================================== entry
    def on_show(self) -> None:
        self.shown = True
        did = self.tab.linked_csv()
        if did != self.did or self.book is None or not self.unsaved():
            # the stored placements read again (a cheap job): another csv, or nothing on screen to lose. The care area and
            # the site stay (W15 B); a step of the Place page (Place, Refine, Proof) never comes here (`act_step`)
            same = did == self.did
            keep_ca = self.ca if same else None
            self._keep_site = self.site if same else None
            self.open_csv(did)
            self._keep_ca = keep_ca

    def on_hide(self) -> None:
        self.shown = False

    def open_csv(self, did: Optional[int]) -> None:
        self.did = did
        self.book = None
        self._reset_site()
        self._roi_in_force()
        if did != getattr(self, "_pixel_did", did):
            self.pixel_typed = None     # a typed pixel size is of the csv's images: another csv starts automatic
        self._pixel_did = did
        if did is None:
            self.csv_label.configure(text="No csv (Folders: link one)")
            self.img.clear()
            self.img.set_empty_message("Pick a folder linked to a csv: its sites come here")
            self._enable()
            return
        from semlab.ui.project import csv_label
        self.csv_name = csv_label(did)
        self.csv_label.configure(text="csv %s" % self.csv_name)
        self._submit(pj.book_job, self.app.ws, int(did), name="The csv's sites and placements", view="book",
                     on_done=self._book_done)

    def relabel(self) -> None:
        if self.did is not None:
            from semlab.ui.project import csv_label
            self.csv_name = csv_label(self.did)
            self.csv_label.configure(text="csv %s" % self.csv_name)

    def _book_done(self, book: Dict[str, Any]) -> None:
        if book["dataset_id"] != self.did:
            return
        self.book = book
        areas = book["careareas"]
        self.ca_cb.configure(values=[a or "(none)" for a in areas])
        chans = book["channels"]
        from semlab.ui.images_jobs import channel_labels
        self._ch_pairs = list(zip(chans, channel_labels(chans)))
        self.ch_cb.configure(values=[lab for _c, lab in self._ch_pairs])
        if self.channel not in chans:
            # sumExternal first (the owner's mean of the four Topography images: no data bar), else the first
            self.channel = "sumExternal" if "sumExternal" in chans else (chans[0] if chans else None)
        self.ch_var.set(dict(self._ch_pairs).get(self.channel, ""))
        if not areas:
            self.message = "The csv's folders hold no image of a site the csv has."
            self._say()
            return
        keep = getattr(self, "_keep_ca", None)
        self._keep_ca = None
        if keep in areas:
            self.ca = keep
        elif self.ca not in areas:
            self.ca = areas[0]
        self._contrast_from_settings()
        self.crop = int(self.app.settings.get("images.place.crop", self.tab.extract_crop()) or 0)
        self.crop_var.set(str(self.crop))
        self._carearea_changed()

    def _carearea_changed(self, read_choice: bool = True) -> None:
        book = self.book
        ca = self.ca
        self.ca_var.set(ca or "(none)")
        sites = book["sites"].get(ca, [])
        self.site_cb.configure(values=[str(s) for s in sites])
        self.stored = book["placements"].get(ca)
        self.offsets = dict(book["offsets"].get(ca, {}))
        self.work = self.stored
        self.work_by = "stored" if self.stored is not None else ""
        self.undo_stack = []
        self.fit = None
        self.refined = None
        self.refined_stored = False
        self.score = self.omap = None
        self.turn = float(self.stored.rotation) if self.stored is not None else 0.0
        self.flip = str(self.stored.flip) if self.stored is not None else "none"
        self.decide_flip = True
        self.turn_by_hand = self.stored is not None
        self._clear_results()
        self._lines_reset()
        keep_site = getattr(self, "_keep_site", None)
        self._keep_site = None
        self.site = keep_site if keep_site in sites else (sites[0] if sites else None)
        self.site_var.set(str(self.site) if self.site is not None else "")
        self._ask_proof()
        self.lone_note = ""
        self.lone_n = 0
        if read_choice:
            self.choice, self.choice_stale = None, ""
            self._choice_shown()
            self._choice_open()
        self._lines_open()
        self.load_site()

    # ===================================================================================== the site
    def _reset_site(self) -> None:
        self.data = None
        self.picks = {"row": None, "col": None, "index": None}
        self.pin = None
        self.two = []
        self.yprof.clear_profile()
        self.xprof.clear_profile()

    def load_site(self) -> None:
        if self.did is None or self.site is None or self.channel is None:
            return
        self._reset_site()
        self._roi_in_force()
        self.img.set_title("Site %d  %s  care area %s" % (self.site, channel_label(self.channel), self.ca or "(none)"))
        self._busy("site", "Reading site %d" % self.site)
        self._t_site = time.perf_counter()
        self._submit(pj.site_job, self.app.ws, int(self.did), int(self.site), self.ca, self.channel, self.crop,
                     self.roi, self.polarity, self.pixel_typed, self._lines_args(), self.contrast,
                     name="Site %d: image and profiles" % self.site, view="site",
                     on_done=self._site_done, on_error=lambda e, t: self._failed("site", e))

    # ------------------------------------------------------------------ the Large view (W15 E)
    def act_large_view(self) -> bool:
        """Open the Large view (one at a time: a second call leaves the open one as it is, in test mode without lifting it)."""
        lv = self.large
        if lv is not None and lv.alive():
            if not (self.app.test_mode or getattr(self.app, "offscreen", False)):
                try:
                    lv.top.lift()
                except tk.TclError:
                    pass
            return True
        from semlab.ui.widgets.largeview import LargeView
        self.large = LargeView(self.app, self)
        return True

    def act_show_lines(self, on: Optional[bool] = None) -> bool:
        """W15 round 4: draw the found lines and gaps across the whole image and its projections, or only as ticks at the
        image's edges and marks on the projections (None: the other way)."""
        on = (not self.lines_var.get()) if on is None else bool(on)
        self.lines_var.set(on)
        self.img.set_found_visible(on)
        self.yprof.set_found_visible(on)
        self.xprof.set_found_visible(on)
        return True

    def act_close_large_view(self) -> bool:
        lv = self.large
        if lv is None:
            return False
        lv.close()
        self.large = None
        return True

    # ------------------------------------------------------------------ the picture's contrast (W15 C)
    def _contrast_moved(self, lo: float, hi: float) -> None:
        """The slider moved: the picture is stretched again off the Tk thread, after a short pause (the latest wins).
        Only the picture: the profiles, fits and features read the array."""
        self.contrast = (float(lo), float(hi))
        self.contrast_label.configure(text="%g - %g %%" % self.contrast)
        self.app.settings.set("images.place.contrast", [self.contrast[0], self.contrast[1]])
        self.tab.debounce("place_contrast", 60, self._restretch)

    def _contrast_from_settings(self) -> None:
        """The range the user last chose (kept with the workspace's settings); read once, when the csv opens."""
        if getattr(self, "_contrast_read", False):
            return
        self._contrast_read = True
        v = self.app.settings.get("images.place.contrast", None)
        try:
            lo, hi = float(v[0]), float(v[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return
        if 0.0 <= lo < hi <= 100.0:
            self.contrast = (lo, hi)
            self.contrast_slider.set(lo, hi)
            self.contrast_label.configure(text="%g - %g %%" % self.contrast)

    def act_set_contrast(self, lo: float, hi: float) -> bool:
        lo, hi = float(lo), float(hi)
        if not (0.0 <= lo < hi <= 100.0):
            return False
        self.contrast_slider.set(lo, hi)
        self._contrast_moved(lo, hi)
        return True

    def act_reset_contrast(self) -> bool:
        return self.act_set_contrast(*pj.CONTRAST_DEFAULT)

    def _contrast_tip(self) -> str:
        return ("The picture's contrast: grey levels between these percentiles of the image (double click: 1 - 99 %). "
                "Only the picture changes, not the profiles or anything fitted.")

    def _restretch(self) -> None:
        d = self.data
        if d is None:
            return
        want = self.contrast
        if tuple(d.get("contrast", ())) == want:
            return
        key = (d["site"], d["carearea"], d["channel"], d["crop"])
        self._submit(pj.restretch_job, d["arr"], want[0], want[1], key, name="Stretching the contrast",
                     view="contrast", on_done=lambda r, d=d: self._restretched(d, r))

    def _restretched(self, d: Dict[str, Any], r: Dict[str, Any]) -> None:
        if d is not self.data or (r["lo"], r["hi"]) != tuple(self.contrast):
            return                      # another site, or the slider moved on: its own stretch is on the way
        d["display"], d["contrast"] = r["image"], (r["lo"], r["hi"])
        keep = self.img._view
        self.img.set_image(r["image"])
        if keep is not None:
            self.img._view = keep
            self.img.redraw()

    def _site_done(self, d: Dict[str, Any]) -> None:
        self._idle("site")
        if d["site"] != self.site or d["carearea"] != self.ca or d["channel"] != self.channel:
            return
        self.timing["site_s"] = time.perf_counter() - self._t_site
        first = self.data is None or self.img._img is None
        self.data = d
        self.img.set_values(d["arr"])       # W15 round 6: the hover reads the file's own number, the stretched copy's after it
        if first:
            self.img.set_image(d["display"])
        else:
            keep = self.img._view
            self.img.set_image(d["display"])
            if keep is not None:
                self.img._view = keep
                self.img.redraw()
        if tuple(d["contrast"]) != tuple(self.contrast):
            self.tab.debounce("place_contrast", 1, self._restretch)     # the slider moved while the site was read
        self._boxes_shown()
        pos = d["positions"]
        from semlab.data.schema import COL, ROW, WAFERXREL, WAFERYREL
        pts = d.get("lone_points") or []
        self.pos_plot.set_faint([p[1] for p in pts], [p[2] for p in pts])    # W15: the points left out, faint (first: the
        #                                                                       plot's home view takes them in)
        self.pos_plot.set_points(pos[WAFERXREL].to_numpy(float), pos[WAFERYREL].to_numpy(float),
                                 row=pos[ROW].to_numpy(), col=pos[COL].to_numpy())
        self.pos_title = "csv positions: %d rows x %d cols" % (d["n_rows"], d["n_cols"])
        self.pos_plot.set_title(self.pos_title)
        self.lone_note = str(d.get("lone_note", "") or "")
        self.lone_n = len(pts)
        self._choice_shown()
        self._profiles_shown()
        self._update_marks()

    def _profiles_shown(self) -> None:
        d = self.data
        if self.structure == "lines" and d.get("lines") is not None:
            if self._lines_read_current():      # W15 B: never drawn from a read made with other ROIs than in force
                self._lines_profiles_shown()
            return
        prof, py, px = d["profiles"], d["peaks_y"], d["peaks_x"]
        dark = d["polarity"] == "dark"
        self.yprof.set_profile(prof.y, prof.y_start, py.centres.tolist() if py.found else [], dark)
        self.xprof.set_profile(prof.x, prof.x_start, px.centres.tolist() if px.found else [], dark)
        if not py.found:
            self.yprof.set_note("No peaks")
        if not px.found:
            self.xprof.set_note("No peaks")
        self.pol_seg.set(d["polarity"])
        o = d["orientation"]
        if o is not None and self.work_by in ("", "pin") and self.decide_flip and o.turn is not None:
            self.turn = float(o.turn)
        self.message = ""
        self._say()

    def _say(self) -> None:
        """The sentences under the views: what the profiles and the pick say (D-52 point 2, D-53)."""
        lines = []
        d = self.data
        if self.structure == "lines":
            self.words.configure(text="\n".join(self._lines_sentences()))
            self._pixel_shown()
            self._enable()
            return
        if self.choice_stale:
            lines.append(self.choice_stale)         # W15: what is stored was made under another choice: fit again
        if self.choice_gone():
            lines.append(self.choice_gone())
        roi = self._roi_sentence()
        if roi:
            lines.append(roi)
        if self.message:
            lines.append(self.message)
        flip = self._flip_sentence()
        if flip:
            lines.append(flip)
        if self.pin is not None:
            # E-527 (D-56): the scale's sentence (the fit, or the known pixel size taken, with the numbers) comes
            # first of the pin's, so the user sees which scale was taken; the rest after it (the whole in the tip)
            sc = self._scale_sentence()
            if sc:
                lines.append(sc)
            lines.extend(w for w in self.pin.words if not (flip and w == self.pin.flip_words) and w != sc)
        elif d is not None:
            o = d["orientation"]
            py, px = d["peaks_y"], d["peaks_x"]
            if o is not None:
                lines.append(o.words[0])
                lines.extend(w for w in o.words[1:3])
            else:
                lines.append("y profile: %s  x profile: %s" % (py.words, px.words))
            todo = [n for n, k in (("a peak of the y profile", "row"), ("a peak of the x profile", "col"),
                                   ("a position of the csv", "index")) if self.picks[k] is None]
            if todo and self.work_by != "stored":
                lines.append("Pick %s: its row and column are pinned there." % ", ".join(todo))
        self.words.configure(text="\n".join(lines))
        self._pixel_shown()
        self._enable()

    # ===================================================================================== picks
    def _row_clicked(self, u: float) -> None:
        if self._found_profile_click("y", u):       # W15: a found line of the Lines kind: left out or taken back
            return
        self._snap("row", u)

    def _col_clicked(self, u: float) -> None:
        if self._found_profile_click("x", u):
            return
        self._snap("col", u)

    def _snap(self, which: str, u: float) -> None:
        if self.data is None:
            return
        peaks = self.data["peaks_y" if which == "row" else "peaks_x"]
        i = peaks.nearest(float(u))
        if i < 0:
            self.message = "The %s profile has no peaks to pick: %s" % ("y" if which == "row" else "x", peaks.words)
            self._say()
            return
        self.picks[which] = float(peaks.centres[i])
        (self.yprof if which == "row" else self.xprof).set_picked(self.picks[which])
        self._maybe_pin()

    def _pos_picked(self, i: Any) -> None:
        if i is None or self.data is None:
            return
        if self.two is not None and getattr(self, "_two_on", False):
            self._two_position(int(i))
            return
        self.picks["index"] = int(i)
        self._maybe_pin()

    def act_pick(self, row_px: Optional[float] = None, col_px: Optional[float] = None,
                 index: Optional[int] = None) -> None:
        """A pick as the user makes it: a click on the y profile at `row_px`, on the x profile at `col_px` (each
        snaps to its nearest peak), a click on position `index` of the csv's plot."""
        if row_px is not None:
            self._snap("row", row_px)
        if col_px is not None:
            self._snap("col", col_px)
        if index is not None:
            self.pos_plot.mark(int(index))
            self._pos_picked(int(index))

    def act_key(self, which: str, step: int) -> None:
        """Up / Down move the row pick one peak, Left / Right the column pick (the comb moves with it)."""
        if self.data is None or self.picks[which] is None:
            return
        peaks = self.data["peaks_y" if which == "row" else "peaks_x"]
        i = peaks.nearest(self.picks[which]) + int(step)
        if 0 <= i < len(peaks.centres):
            self.picks[which] = float(peaks.centres[i])
            (self.yprof if which == "row" else self.xprof).set_picked(self.picks[which])
            self._maybe_pin()

    def _maybe_pin(self, decide_flip: Optional[bool] = None) -> None:
        if self.data is None:
            return
        if None in (self.picks["row"], self.picks["col"], self.picks["index"]):
            self._say()
            return
        d = self.data
        if decide_flip is not None:
            self.decide_flip = bool(decide_flip)
        self._busy("pin", "Pinning")
        self._t_pin = time.perf_counter()
        self._submit(pj.pin_job, d["peaks_y"], d["peaks_x"], d["positions"], self.picks["row"], self.picks["col"],
                     self.picks["index"], d["size"], self.turn, self.flip, self.decide_flip, d.get("pixel_sizes"),
                     self.pixel_typed, name="Pinning the csv to the peaks", view="pin", on_done=self._pin_done,
                     on_error=lambda e, t: self._failed("pin", e))

    def _pin_done(self, p: Any) -> None:
        self._idle("pin")
        if self.data is None:
            return
        self.timing["pin_s"] = time.perf_counter() - self._t_pin
        self._push()
        self.pin = p
        work = p.placement
        off = self.offsets.get(self.site)
        if off is not None:
            # the pin placed this site, its own offset (a stage shift) included: the care area's placement is the
            # pin's less that offset, so the other sites' offsets still hold
            import dataclasses
            work = dataclasses.replace(work, offset_x=float(work.offset_x) - float(off[0]),
                                       offset_y=float(work.offset_y) - float(off[1]))
        self.work = work
        self.work_by = "pin"
        self.turn, self.flip = float(p.rotation), str(p.flip)
        self.fit = None
        self._ticks()
        self.message = ""
        if self.decide_flip:
            # a new pick: the flips scored before were of another comb
            self.flip_result = None
            if not p.flip_decided:
                self._ask_flip_scores()
        elif self.flip_result is not None and float(self.flip_result["turn"]) % 180.0 != self.turn % 180.0:
            # E-523: the user settled the turn (Turn 90): the four flips are scored again about it
            self.flip_result = None
            self._ask_flip_scores()
        self._flip_shown()
        self._say()
        self._update_marks()

    # ------------------------------------------------------------------ the flip the profiles cannot tell (B 4)
    def _ask_flip_scores(self) -> None:
        """D-51's score at the comb for flip none / x / y / both (`placing_jobs.flip_scores`, a process job after a
        thread job reads the csv's features): four numbers and the margin; the user picks."""
        d = self.data
        if d is None or None in (self.picks["row"], self.picks["col"], self.picks["index"]):
            return
        chk = self.check_var.get()
        chk = None if not chk or chk.startswith("(") else chk
        self._busy("flip", "Scoring the four flips")
        self._t_flip = time.perf_counter()

        def built(req: Any) -> None:
            self._submit_process(pj.flip_scores, req, name="The four flips at the comb", view="flip",
                                 on_done=self._flip_scored, on_error=lambda e, t: self._failed("flip", e))
        self._submit(pj.flip_build_job, self.app.ws, int(self.did), self.ca, int(self.site), d, dict(self.picks),
                     float(self.turn), chk, self._turn_told(), self._pixel_sizes(),
                     name="Reading the site's features for the flips",
                     view="flip_build",
                     on_done=built, on_error=lambda e, t: self._failed("flip", e))

    def _turn_told(self) -> bool:
        """The turn (0 or 90) is told: by the profiles' pitches, by the user's Turn 90, by "Turn 0 ok", or by the
        stored placement."""
        o = self.data.get("orientation") if self.data else None
        return bool(self.turn_by_hand or (o is not None and o.turn is not None))

    def act_turn_ok(self) -> bool:
        """The turn on screen is right: it counts as told, the placement stays as it is and the four flips are scored
        again about it (with an untold turn, keeping turn 0 took Turn 90 twice). False when there is no site on
        screen or the turn is told already."""
        if self.data is None or self._turn_told():
            return False
        self.turn_by_hand = True
        self.flip_result = None
        self._ask_flip_scores()
        self._flip_shown()
        return True

    def _turn_ok_tip(self) -> str:
        if self.data is None:
            return "Turn 0 ok: the turn on screen is right (a site must be on screen)"
        if self._turn_told():
            return "The turn is told already (by the profiles, by you or by the stored placement)"
        return ("The turn on screen (%g) is right: the profiles cannot tell 0 from 90, so say it here and the four "
                "flips are scored about it. Turn 90 turns it instead." % (float(self.turn) % 180.0))

    def _turn_ok_state(self) -> None:
        try:
            self.turn_ok_btn.state(["!disabled"] if self.data is not None and not self._turn_told() else ["disabled"])
        except tk.TclError:
            pass

    def _flip_scored(self, r: Dict[str, Any]) -> None:
        self._idle("flip")
        if r.get("site") != self.site:
            return
        self.timing["flip_s"] = time.perf_counter() - self._t_flip
        self.flip_result = r
        self._flip_shown()

    def _flip_shown(self) -> None:
        """The Flip drop-down (the four ways, each with its |r| once scored) and its line."""
        r = self.flip_result
        if r is not None:
            vals = ["%s  %s" % (w["way"], ("%.2f" % w["score"]) if w["score"] == w["score"] else "-")
                    for w in r["ways"]]
        else:
            vals = list(pj.FLIP_WAYS)
        self.flip_cb.configure(values=vals)
        self._turn_ok_state()
        cur = pj.way_of(self.work.rotation, self.work.flip) if self.work is not None else ""
        self.flip_var.set(next((v for v in vals if v.split(" ")[0] == cur), cur))
        self._say()

    def _flip_sentence(self) -> str:
        """The four flips' sentence (first under the views while the flip is the open question), '' otherwise."""
        if self.flip_result is not None:
            return self.flip_result["words"].replace(": pick it.", ": pick it in Flip.")
        if "flip" in self.running:
            return "Scoring the four flips at the comb (the profiles cannot tell the flip)..."
        return ""

    def act_pick_flip(self, flip: str, rotation: Optional[float] = None) -> bool:
        """The user's flip: one of none / x / y / both about the turn on screen (or a rotation and flip given), the
        pick pinned again under it (no fit decides it again); without a pick the placement on screen turns."""
        if self.data is None:
            return False
        if rotation is None:
            if flip not in pj.FLIP_WAYS:
                return False
            rot, fl = pj.flip_way(self.turn, flip)
        else:
            rot, fl = float(rotation) % 360.0, str(flip)
        self._orient_by_hand(rot, fl, "flip %s" % flip)
        return True

    def _ticks(self) -> None:
        p = self.pin
        if p is None:
            self.yprof.set_ticks([])
            self.xprof.set_ticks([])
            return
        from semlab.ml.profiles import OFF_PEAK
        d = self.data
        if d is None:
            return
        for view, fit, peaks in ((self.yprof, p.rows, d["peaks_y"]), (self.xprof, p.cols, d["peaks_x"])):
            off = [not (abs(v) <= OFF_PEAK * peaks.pitch_px) for v in fit.distance_px.tolist()]
            view.set_ticks(fit.tick_px.tolist(), off)

    # ===================================================================================== the marks
    def _update_marks(self) -> None:
        """The markers of the site on the image: the csv's positions under the placement on screen (amber rings),
        the image's grid of the pin (blue dots), or, after a refinement, the refined points over the csv's own with
        a line between them (a red cross: not found)."""
        d = self.data
        if d is None:
            self.img.set_layers([])
            return
        if self.work is None:
            self.img.set_layers([])
            self._say_stored()
            return
        site = self.site
        off = self.offsets.get(site)
        self._submit(pj.placed_job, d["positions"], self.work, d["size"], off, name="Placing the positions",
                     view="marks", on_done=lambda px: self._marks_done(px, site))

    def _marks_done(self, px: Any, site: int) -> None:
        if site != self.site or self.data is None:
            return
        self._placed = px
        layers = []
        r = self._refined_site(site)
        if self.structure == "lines" and self.lines_set is not None and int(site) in self.lines_set["sites"]:
            layers = self._lines_layers(site, px)
        elif r is not None:
            import numpy as np
            found = np.asarray(r.found, dtype=bool)
            layers.append({"name": "csv", "px": r.csv_px, "rgb": CSV_RING, "style": "ring", "r": 4.5, "hit": False})
            layers.append({"name": "refined", "px": r.refined_px, "rgb": [GRID_DOT if f else NOT_FOUND
                                                                          for f in found.tolist()],
                           "style": "dot", "r": 3.0, "to": r.csv_px, "line": "#ffd43b"})
            bad = r.refined_px[~found]
            layers.append({"name": "not found", "px": bad, "rgb": NOT_FOUND, "style": "cross", "r": 5.0, "hit": False})
            for L in layers:
                if isinstance(L["rgb"], list):
                    L["rgb"] = np.asarray(L["rgb"], dtype=np.uint8).reshape(-1, 3)
        else:
            layers.append({"name": "csv", "px": px, "rgb": CSV_RING, "style": "ring", "r": 4.5})
            grid = self.pin.grid_px if self.pin is not None else self._lines_grid(site)
            if grid is not None:
                layers.append({"name": "grid", "px": grid, "rgb": GRID_DOT, "style": "dot", "r": 2.5, "hit": False})
        self.img.set_layers(layers)
        self._fields_from_work()
        self._flip_shown()
        self._say_stored()

    def _refined_site(self, site: Optional[int]) -> Any:
        if self.refined is None or site is None:
            return None
        return next((r for r in self.refined.sites if int(r.site) == int(site)), None)

    def _mark_tip(self, layer: int, i: int) -> str:
        d = self.data
        L = self.img.layers()[layer] if layer < len(self.img.layers()) else None
        if d is None or L is None:
            return ""
        pos = d["positions"]
        q = L["px"][i]
        head = "%s %d" % (L.get("name", "position"), i)
        if i < len(pos):
            head = "Row %d, Col %d" % (int(pos["ROW"].iloc[i]), int(pos["COL"].iloc[i]))
        lines = [head, "x %.1f, y %.1f px" % (float(q[0]), float(q[1]))]
        lines.extend(self._lines_tip(i))
        r = self._refined_site(self.site)
        if r is not None and i < len(r.match):
            lines.append("moved %.1f, %.1f px; match %.2f%s" % (float(r.move_px[i, 0]), float(r.move_px[i, 1]),
                                                               float(r.match[i]), "" if r.found[i] else "; not found"))
        return "\n".join(lines)

    def _image_hover(self, payload: Any) -> None:
        if isinstance(payload, tuple) and len(payload) == 3 and payload[0] == "mark":
            self.pos_plot.mark(payload[2])

    def _pos_hover(self, i: Any) -> None:
        if i is None:
            self.img.mark(None)
            return
        layers = self.img.layers()
        li = 1 if len(layers) > 1 and layers[1].get("name") == "refined" else 0
        if layers:
            self.img.mark(li, int(i))

    def _mark_picked(self, layer: int, i: int) -> None:
        self.pos_plot.mark(int(i))
        if getattr(self, "_two_on", False):
            self._two_position(int(i))

    def _image_clicked(self, x: float, y: float) -> None:
        if self._found_image_click(x, y):           # W15: a found line or gap of the Lines kind
            return
        if getattr(self, "_two_on", False) and len(self.two) % 2 == 1:
            self.two.append(("px", (float(x), float(y))))
            self._two_step()

    # ===================================================================================== Adjust by hand
    def act_adjust(self, on: bool = True) -> None:
        self.adjust_var.set(bool(on))
        self._set_hand_enabled(bool(on))
        self._grid_rows_shown()
        if not on:
            self.act_drag(False)
            self._two_on = False
            self.hand_note.configure(text="")

    def _set_hand_enabled(self, on: bool) -> None:
        for w in self.hand_widgets:
            try:
                w.state(["!disabled"] if on else ["disabled"])
            except tk.TclError:
                pass

    def _fields_from_work(self) -> None:
        p = self.work
        if p is None:
            return
        self.scale_var.set(pj.scale_text(float(p.scale_x)))
        unit = self._unit()
        self.scale_unit.configure(text="px/%s" % (unit or "unit"))
        self.ox_var.set("%.1f" % float(p.offset_x))
        self.oy_var.set("%.1f" % float(p.offset_y))

    def _unit(self) -> str:
        """The csv's unit ('um', 'mm', '' unknown): the placement's own, else what the profiles' scale says."""
        u = str(getattr(self.work, "unit", "") or "") if self.work is not None else ""
        if not u and self.data is not None and self.data.get("orientation") is not None:
            sc = getattr(self.data["orientation"], "scale_y_profile", None)
            u = str(getattr(sc, "unit", "") or "") if sc is not None else ""
        return u if u in pj.UNIT_NM else ""

    def _scale_tip(self) -> str:
        if self.work is None:
            return "Pixels per csv unit"
        tip = pj.scale_tip(float(self.work.scale_x), self._unit())
        if abs(float(self.work.scale_y) - float(self.work.scale_x)) > 1e-6 * abs(float(self.work.scale_x)):
            tip += "\nThe field holds the x scale; along y: %s px per %s (Apply sets both to the field's)" % (
                pj.scale_text(float(self.work.scale_y)), self._unit() or "csv unit")
        return tip

    def _hand(self, placement: Any, by: str) -> None:
        """A change by hand: the placement on screen (the pin's ticks go: the hand moved off them)."""
        self._push()
        self.work = placement
        self.work_by = by
        self.turn, self.flip = float(placement.rotation), str(placement.flip)
        self.pin = None
        self.fit = None
        self._ticks()
        self._say()
        self._update_marks()

    def _base(self) -> Any:
        """The placement a hand change starts from: the one on screen, else the scale the profiles propose with
        the site's centre on the image's centre."""
        if self.work is not None:
            return self.work
        from semlab.data.placement import Placement
        k = 1.0
        o = self.data["orientation"] if self.data else None
        if o is not None and o.px_per_unit == o.px_per_unit:
            k = float(o.px_per_unit)
        return Placement(k, k, float(self.turn), str(self.flip), 0.0, 0.0)

    def act_turn(self) -> None:
        if self.data is None:
            return
        b = self._base()
        self.turn_by_hand = True        # E-523: the user settled the turn
        self._orient_by_hand(float((b.rotation + 90.0) % 360.0), str(b.flip), "turn 90")

    def act_flip(self, axis: str) -> None:
        if self.data is None:
            return
        b = self._base()
        self._orient_by_hand(float(b.rotation), "none" if b.flip == axis else axis, "flip %s" % axis)

    def act_orient(self, rotation: float, flip: str) -> None:
        """The turn and flip set by hand at once (tests; the numeric way of Turn 90 and Flip)."""
        if self.data is not None:
            self._orient_by_hand(float(rotation) % 360.0, str(flip), "turn %g, flip %s" % (float(rotation), flip))

    def _orient_by_hand(self, rotation: float, flip: str, by: str) -> None:
        """A turn or flip by hand: with a pick on the screen the comb is pinned there again under it (the user's
        turn and flip stand: no fit decides them); without one the placement on screen turns about its centre."""
        if None not in (self.picks["row"], self.picks["col"], self.picks["index"]):
            self.turn, self.flip = float(rotation), str(flip)
            self._maybe_pin(decide_flip=False)
            return
        import dataclasses
        self._hand(dataclasses.replace(self._base(), rotation=float(rotation), flip=str(flip)), by)

    def act_apply_fields(self, scale: Optional[float] = None, offset_x: Optional[float] = None,
                         offset_y: Optional[float] = None) -> bool:
        if self.data is None:
            return False
        import dataclasses
        b = self._base()
        try:
            if scale is not None:
                k = float(scale)
            elif self.scale_var.get().strip() == pj.scale_text(float(b.scale_x)):
                k = float(b.scale_x)        # the field as shown: the scale's own digits, not the rounded text
            else:
                k = pj.scale_value(self.scale_var.get())
            ox = float(offset_x if offset_x is not None else self.ox_var.get())
            oy = float(offset_y if offset_y is not None else self.oy_var.get())
        except (TypeError, ValueError):
            self.hand_note.configure(text="Scale and offsets are numbers.")
            return False
        if not k > 0:
            self.hand_note.configure(text="The scale is a positive number of pixels per csv unit.")
            return False
        self._hand(dataclasses.replace(b, scale_x=k, scale_y=k, offset_x=ox, offset_y=oy), "fields")
        return True

    def act_drag(self, on: bool = True) -> None:
        self.drag_var.set(bool(on))
        self.img.set_mode("drag" if on else "pan")
        if on:
            self.hand_note.configure(text="Drag on the image moves the positions.")

    def _dragged(self, dx: float, dy: float, final: bool) -> None:
        if self.work is None or self.data is None:
            return
        base = getattr(self, "_placed", None)
        if base is None:
            return
        if not final:
            # the preview: the markers move with the pointer, no job (throttled by the chart's own redraw)
            layers = self.img.layers()
            if layers:
                import numpy as np
                layers[0] = dict(layers[0], px=np.asarray(base) + np.array([dx, dy]))
                self.img.set_layers(layers[:1])
            return
        import dataclasses
        b = self.work
        self._hand(dataclasses.replace(b, offset_x=float(b.offset_x) + dx, offset_y=float(b.offset_y) + dy), "drag")

    def act_drag_by(self, dx: float, dy: float) -> None:
        """A drag of (dx, dy) image pixels (tests)."""
        self._dragged(float(dx), float(dy), False)
        self._dragged(float(dx), float(dy), True)

    def act_two_points(self) -> None:
        """Two points: click a position (the csv's plot or a marker), then its place on the image; twice."""
        if self.data is None:
            return
        self._two_on = True
        self.two = []
        self.hand_note.configure(text="Two points: click a position, then its place on the image (1 of 2).")

    def _two_position(self, i: int) -> None:
        if len(self.two) % 2 == 0:
            self.two.append(("pos", int(i)))
            self.hand_note.configure(text="Now click where position %d is on the image." % i)

    def act_two_click(self, index: int, x: float, y: float) -> None:
        """One pair of the two points (tests): position `index` to pixel (x, y)."""
        if not getattr(self, "_two_on", False):
            self.act_two_points()
        self._two_position(int(index))
        self._image_clicked(float(x), float(y))

    def _two_step(self) -> None:
        if len(self.two) < 4:
            self.hand_note.configure(text="Two points: click a position, then its place on the image (2 of 2).")
            return
        idx = [self.two[0][1], self.two[2][1]]
        pxs = [self.two[1][1], self.two[3][1]]
        self._two_on = False
        self.two = []
        d = self.data
        self._submit(pj.two_points_job, d["positions"], idx, pxs, d["size"], self.flip, self.offsets.get(self.site),
                     name="Fitting two points", view="two", on_done=lambda p: self._two_done(p),
                     on_error=lambda e, t: self._failed("two", e))

    def _two_done(self, p: Any) -> None:
        self.hand_note.configure(text="Two points: rotation %.3g, %.6g px per unit." % (p.rotation, p.scale_x))
        self._hand(p, "two points")

    # ===================================================================================== ROI and polarity
    def act_draw_roi(self) -> None:
        self.img.set_mode("roi")
        self.message = "Draw the ROI on the image (a drag)."
        self._say()

    def _roi_drawn(self, box: tuple) -> None:
        self.img.set_mode("drag" if self.drag_var.get() else "pan")
        if self.roi_target is not None:
            which, self.roi_target = self.roi_target, None
            self.act_set_lines_roi(which, box)
            return
        self.act_set_roi(box)

    def act_set_roi(self, box: Optional[Sequence[int]]) -> None:
        if self.structure == "lines":
            return
        self.roi = None if box is None else tuple(int(v) for v in box)
        # E-522: the ROI belongs to the images it was drawn on: the csv, the care area and the folder; it stays
        # across the sites of those (the words say it is in force) and goes back to Whole when one of them changes
        self._roi_where = self._where() if self.roi is not None else None
        self.img.set_roi_box(self.roi)
        self._profile_again()

    def _where(self) -> tuple:
        r = self.tab._first_folder()
        return (self.did, self.ca, None if r is None else r.get("folder"))

    def _roi_in_force(self) -> None:
        """Whole again when the csv, the care area or the folder is not the one the ROI was drawn on."""
        if self.roi is not None and getattr(self, "_roi_where", None) != self._where():
            self.roi = None
            self._roi_where = None
            self.img.set_roi_box(None)

    # ------------------------------------------------------------------ the pixel size (D-56, E-527)
    def _pixel_sizes(self) -> Optional[tuple]:
        """What `pin` and `propose_orientation` take: the typed size, else the file's own (None: the owner's 1, 0.5)."""
        if self.pixel_typed is not None:
            return (float(self.pixel_typed),)
        return self.data.get("pixel_sizes") if self.data else None

    def act_set_pixel(self, text: Any) -> bool:
        """The user's pixel size (nm per px): it wins over the candidates and the fit; '' goes back to the
        automatic choice. The pick on screen is pinned again under it (the turn and flip on screen stand); without
        a pick the profiles' proposal is read again."""
        s = str(text if text is not None else "").strip().replace(",", ".")
        if s.lower().endswith("nm/px"):
            s = s[:-5].strip()
        if not s:
            typed = None
        else:
            try:
                typed = float(s)
            except ValueError:
                typed = -1.0
            if not (typed > 0 and typed == typed and typed < 1e6):
                self.message = "A pixel size is a positive number of nm per pixel, not %r." % str(text)
                self._say()
                return False
        if typed == self.pixel_typed:
            self._pixel_shown()
            return True
        self.pixel_typed = typed
        self.message = ""
        if self.data is not None and None not in (self.picks["row"], self.picks["col"], self.picks["index"]):
            self._maybe_pin(decide_flip=False)
        elif self.data is not None:
            self._profile_again()
        self._pixel_shown()
        return True

    def _pixel_state(self) -> tuple:
        """(the field's number, its source words, the whole sentence) of the pixel size in force."""
        sc = getattr(self.pin, "scale", None) if self.pin is not None else None
        tiff = self.data.get("pixel_sizes") if self.data else None
        note = (self.data or {}).get("pixel_note") or ""
        if self.pixel_typed is not None:
            whole = "%s nm/px (typed): it wins over the tiff's size and the fit; clear the field and press Return " \
                    "for the automatic choice." % pj._num(self.pixel_typed)
            return pj._num(self.pixel_typed), "nm/px typed", whole
        if sc is not None and sc.candidate is not None:
            nm = float(sc.candidate[0])
            if tiff:
                return pj._num(nm), "nm/px tiff", "%s nm/px (the tiff's): %s" % (pj._num(nm), note or "its tags")
            return pj._num(nm), "nm/px near", ("%s nm/px (taken: nearest to the fit, the owner's 1 or 0.5 nm/px; "
                                                   "csv in %s)" % (pj._num(nm), sc.candidate[1]))
        if sc is not None:
            return "", "nm/px fit", "No pixel size taken: the fit's scale stands (no candidate within its error)."
        if tiff:
            return pj._num(tiff[0]), "nm/px tiff", "%s nm/px (the tiff's): %s" % (pj._num(tiff[0]),
                                                                                   note or "its tags")
        return "", "nm/px auto", ("Automatic: the tiff's size when its tags state one, else the owner's 1 or 0.5 "
                                  "nm/px nearest to the fit of a pick. %s" % note).strip()

    def _pixel_shown(self) -> None:
        num, src, _whole = self._pixel_state()
        try:
            typing = self.pixel_entry.focus_get() is self.pixel_entry
        except (KeyError, tk.TclError):
            typing = False
        if not typing:
            self.pixel_var.set(num)
        self.pixel_src.configure(text=src)

    def _pixel_tip(self) -> str:
        return "Pixel size in nm per pixel (type one and press Return; empty: automatic)\n%s" % (
            self._pixel_state()[2])

    def _scale_sentence(self) -> str:
        """The pin's scale sentence (`Pin.scale.words`; '' when the scale was given)."""
        sc = getattr(self.pin, "scale", None) if self.pin is not None else None
        return str(getattr(sc, "words", "") or "")

    def _roi_sentence(self) -> str:
        d = self.data
        if self.roi is None or d is None:
            return ""
        left, top, right, bottom = (int(v) for v in d.get("roi") or self.roi)
        h, w = d["arr"].shape[:2]
        if (left, top, right, bottom) == (0, 0, int(w), int(h)):
            return ""
        return ("ROI %d x %d px of %d x %d: the profiles are read inside it on every site of this csv and care "
                "area (Whole: the image)." % (right - left, bottom - top, w, h))

    def act_set_polarity(self, value: str) -> None:
        self.polarity = value if value in ("bright", "dark") else None
        self._profile_again()

    def _polarity_tip(self) -> str:
        d = self.data
        if d is None:
            return "Structures brighter or darker than the ground"
        return "The program's guess: %s (the gray levels lean %s); shown: %s" % (
            d["guess"], "up" if d["guess"] == "bright" else "down", d["polarity"])

    def _profile_again(self) -> None:
        d = self.data
        if d is None:
            return
        if self.structure == "lines":
            self._lines_profile_again()
            return
        self._busy("profile", "Profiles")
        self._submit(pj.profile_job, d["arr"], self.roi, self.polarity, d["positions"], self._pixel_sizes(),
                     name="The profiles",
                     view="profile", on_done=self._profile_done, on_error=lambda e, t: self._failed("profile", e))

    def _profile_done(self, r: Dict[str, Any]) -> None:
        self._idle("profile")
        if self.data is None:
            return
        self.data.update(r)
        self.picks = {"row": None, "col": None, "index": self.picks["index"]}
        self.yprof.set_picked(None)
        self.xprof.set_picked(None)
        self.pin = None
        self._ticks()
        self._profiles_shown()

    # ===================================================================================== context
    def act_set_carearea(self, ca: str) -> None:
        if self.book is None:
            return
        ca = "" if ca == "(none)" else str(ca)
        if ca in self.book["careareas"] and ca != self.ca:
            self.ca = ca
            self._carearea_changed()

    def act_set_site(self, site: Any) -> None:
        try:
            s = int(site)
        except (TypeError, ValueError):
            return
        if self.book is None or s not in self.book["sites"].get(self.ca, []):
            return
        if s != self.site:
            self.site = s
            self.site_var.set(str(s))
            self.load_site()

    def act_step(self, step: int) -> None:
        """Left / Right through the sites of the care area (to check the placement on each)."""
        if self.book is None or self.site is None:
            return
        sites = self.book["sites"].get(self.ca, [])
        if self.site not in sites:
            return
        j = sites.index(self.site) + int(step)
        if 0 <= j < len(sites):
            self.act_set_site(sites[j])

    def act_set_channel(self, label: str) -> None:
        c = next((c for c, lab in getattr(self, "_ch_pairs", []) if lab == label or c == label), None)
        if c is not None and c != self.channel:
            self.channel = c
            self.ch_var.set(dict(self._ch_pairs).get(c, c))
            self.refined = None
            self.refined_stored = False
            self.score = self.omap = None
            self._clear_results()
            if self.structure == "lines":
                self._lines_open()          # what the csv keeps is of this channel: read again
            self.load_site()

    def act_set_crop(self, value: Any) -> None:
        try:
            c = max(0, int(float(value)))
        except (TypeError, ValueError):
            return
        if c != self.crop:
            self.crop = c
            self.crop_var.set(str(c))
            self.app.settings.set("images.place.crop", c)
            self.load_site()

    # ===================================================================================== store, undo, leave
    def _push(self) -> None:
        self.undo_stack.append((self.work, self.work_by, dict(self.offsets), self.pin, self.turn, self.flip))
        del self.undo_stack[:-50]

    def act_undo(self) -> bool:
        if not self.undo_stack:
            return False
        self.work, self.work_by, self.offsets, self.pin, self.turn, self.flip = self.undo_stack.pop()
        self._ticks()
        self._say()
        self._update_marks()
        return True

    def act_leave(self) -> None:
        """Esc: back to the stored placement, nothing stored."""
        self.work = self.stored
        self.work_by = "stored" if self.stored is not None else ""
        self.offsets = dict((self.book or {}).get("offsets", {}).get(self.ca, {}))
        self.undo_stack = []
        self.pin = None
        self.picks = {"row": None, "col": None, "index": None}
        self.yprof.set_picked(None)
        self.xprof.set_picked(None)
        self._two_on = False
        self.act_drag(False)
        self.img.set_mode("pan")
        self._ticks()
        self.message = "Left without storing." if self.stored is None else "Back to the stored placement."
        self._say()
        self._update_marks()

    def unsaved(self) -> bool:
        return self.work is not None and (self.stored is None or _differs(self.work, self.stored) or
                                          self.offsets != dict((self.book or {}).get("offsets", {}).get(self.ca, {})))

    def act_use(self) -> bool:
        """Store the placement on screen for this csv and care area, and the fitted sites' own offsets."""
        if self.work is None or self.did is None:
            self.message = "Nothing to store: pick the peaks and a position first."
            self._say()
            return False
        # the site on screen keeps its own offset (a pin is taken less it, _pin_done); one with none stays without
        pinned = self.site if self.site not in self.offsets else None
        offs = dict(self.offsets)
        unit = None
        o = self.data["orientation"] if self.data else None
        if o is not None and o.scale_y_profile is not None and o.scale_y_profile.unit in ("um", "mm"):
            unit = o.scale_y_profile.unit
        lf = self.lines_fit if self.structure == "lines" else None
        cand = getattr(getattr(lf, "scale", None), "candidate", None)
        if unit is None and cand is not None and cand[1] in ("um", "mm"):
            unit = cand[1]                  # the lines' scale named the csv's unit (the features need it)
        self._submit(pj.store_job, self.app.ws, int(self.did), self.ca, self.work, self.work_by or "user", offs,
                     pinned, unit, name="Storing the placement", view="store", on_done=self._stored,
                     on_error=lambda e, t: self._failed("store", e))
        return True

    def _stored(self, r: Dict[str, Any]) -> None:
        self.stored = r["placement"]
        self.work = self.stored
        self.work_by = "stored"
        if self.book is not None:
            self.book["placements"][self.ca] = self.stored
            offs = dict(self.offsets)
            for s in list(offs):
                if s not in r["offsets"]:
                    offs.pop(s, None)
            offs.update(r["offsets"])
            self.offsets = offs
            self.book["offsets"][self.ca] = dict(offs)
        self.tab.status("Placement stored for csv %s, care area %s." % (self.csv_name, self.ca or "(none)"), "ok")
        self.tab.placement_changed()
        self._ask_proof()
        self._choice_open()                 # W15: a placement made now is under the choice in force (the note goes)
        self._say()
        self._update_marks()

    def _say_stored(self) -> None:
        p = self.stored
        text = ("Stored: %s" % pj.placement_words(p)) if p is not None else "Nothing stored for this care area."
        if self.unsaved():
            text = ("On screen, not stored: %s.   %s" if p is not None else "On screen, not stored: %s.") % (
                (pj.placement_words(self.work), text) if p is not None else (pj.placement_words(self.work),))
        self.stored_label.configure(text=text)
        self.proof_line.configure(text=self.proof_words)
        self._enable()

    def _ask_proof(self) -> None:
        if self.did is None or self.ca is None:
            return
        self._submit(pj.proof_words_job, self.app.ws, int(self.did), self.ca, name="The proof of the placement",
                     view="proof_words", on_done=self._proof_status)

    def _proof_status(self, st: Any) -> None:
        self.accepted = bool(st.accepted)
        self.proof_words = str(st.words)
        self.proof_label.configure(text=self.proof_words)
        self.tab.proof_changed(self.did, self.ca, st)
        self._say_stored()

    # ===================================================================================== the other sites
    def act_fit_sites(self, then: Any = None, adopt: bool = True) -> bool:
        """Fit every site of the care area to the placement on screen (`fit_sites`, a process job): each site's own
        offset and how it sits; listed, the user steps through them. `adopt` False (the fit Refine runs for its
        level-2 grids): the offsets are listed, not taken on screen (nothing to store behind the user's back)."""
        if self.structure == "lines":
            return self.act_propose_lines(then=then, adopt=adopt)
        if self.work is None or self.data is None or self.book is None:
            self.fit_words.configure(text="Place the positions on this site first.")
            return False
        sites = list(self.book["sites"].get(self.ca, []))
        d = self.data
        self._busy("fit", "Fitting %d sites" % len(sites))
        self._t_fit = time.perf_counter()

        def built(job: Any) -> None:
            from semlab.ml.profiles import fit_sites
            self._submit_process(fit_sites, job, name="Fitting the sites", view="fit",
                                 on_done=lambda f: self._fit_done(f, then, adopt),
                                 on_error=lambda e, t: self._failed("fit", e))
        self._submit(pj.fit_build_job, self.app.ws, int(self.did), self.ca, sites, self.channel, self.crop,
                     self.work, d["size"], self.roi, d["polarity"], name="Reading the sites' images",
                     view="fit_build", on_done=built, on_error=lambda e, t: self._failed("fit", e),
                     on_progress=lambda f, m: self._progress(f))
        return True

    def _fit_done(self, fit: Any, then: Any = None, adopt: bool = True) -> None:
        self._idle("fit")
        self.timing["fit_s"] = time.perf_counter() - self._t_fit
        self.fit = fit
        if adopt:
            self._push()
            cur = self.offsets.get(self.site)
            for f in fit.sites:
                if f.ok:
                    self.offsets[int(f.site)] = (float(f.offset[0]), float(f.offset[1]))
            # the site on screen is the one pinned: its own offset stays its own (the placement is its)
            if self.work_by != "stored":
                if cur is None:
                    self.offsets.pop(self.site, None)
                else:
                    self.offsets[self.site] = cur
        t = self.sites_tree
        t.delete(*t.get_children())
        shown = []
        for f in fit.sites:
            vals = ("%+.1f, %+.1f" % f.offset if f.offset[0] == f.offset[0] else "-",
                    "%d/%d" % (f.rows_on, f.n_rows), "%d/%d" % (f.cols_on, f.n_cols),
                    "%.1f" % f.rms_px if f.rms_px == f.rms_px else "-", "well" if f.ok else "off")
            t.insert("", "end", iid=str(f.site), text=str(f.site), values=vals, tags=() if f.ok else ("off",))
            shown.append((str(f.site), vals))
        hscroll.reset(t)
        hscroll.fit_items(t, shown, grow="sits")
        self.fit_words.configure(text=fit.words)
        self._update_marks()
        if then is not None:
            then()

    def _site_row_picked(self) -> None:
        sel = self.sites_tree.selection()
        if sel:
            self.act_set_site(sel[0])

    def _sites_tip(self, e: Any = None) -> Optional[str]:
        if e is None or self.fit is None:
            return None
        iid = self.sites_tree.identify_row(e.y)
        f = next((x for x in self.fit.sites if str(x.site) == iid), None)
        return f.words if f is not None else None

    # ===================================================================================== refine (D-53)
    def act_refine(self) -> bool:
        """The refinement of every site of the care area (a process job): level 2 from the sites' fit, level 3 the
        mean structure's match. It stands on the stored placement: store it first."""
        if self.stored is None or self.unsaved():
            self.refine_words.configure(text="Store the placement first (Use for this csv and care area): the "
                                             "refined points stand on the stored one.")
            return False
        if self.structure == "lines":
            return self._lines_refine()
        if self.fit is None:
            return self.act_fit_sites(then=self._refine_now, adopt=False)
        self._refine_now()
        return True

    def _refine_now(self) -> None:
        grids = {}
        for f in self.fit.sites:
            if f.ok or int(f.site) == self.site:
                grids[int(f.site)] = f.grid_px
        if not grids:
            self.refine_words.configure(text="No site sits well enough to refine: %s" % self.fit.words)
            return
        d = self.data
        pitch = self._pitch()
        self._busy("refine", "Refining %d sites" % len(grids))
        self._t_ref = time.perf_counter()

        def built(job: Any) -> None:
            from semlab.ml.refine import refine_positions
            self._submit_process(refine_positions, job, name="Refining the positions", view="refine",
                                 on_done=self._refined, on_error=lambda e, t: self._failed("refine", e))
        self._submit(pj.refine_build_job, self.app.ws, int(self.did), self.ca, self.channel, self.crop, self.stored,
                     d["size"], dict(self.offsets), grids, pitch, d["polarity"], self.best_point,
                     name="Reading the sites for the refinement", view="refine_build", on_done=built,
                     on_error=lambda e, t: self._failed("refine", e), on_progress=lambda f, m: self._progress(f))

    def _pitch(self) -> tuple:
        d = self.data
        if self.structure == "lines" and d.get("lines") is not None:
            a, b = pj.lines_pitch(d["lines"])
            if a == a and b == b:
                return a, b
        py, px = d["peaks_y"], d["peaks_x"]
        a = px.pitch_px if px.found else py.pitch_px
        b = py.pitch_px if py.found else px.pitch_px
        return float(a), float(b)

    def _refined(self, rr: Any) -> None:
        self._idle("refine")
        self.timing["refine_s"] = time.perf_counter() - self._t_ref
        self.refined = rr
        self.refined_stored = False
        self.refine_words.configure(text=rr.summary)
        self._fill_positions()
        self._submit(_picture_job, rr.mean, name="The mean structure", view="mean",
                     on_done=lambda img: self._mean_shown(img, rr))
        self._submit(pj.store_refined_job, self.app.ws, int(self.did), self.ca, rr, self.channel, dict(self.offsets),
                     name="Keeping the refined points", view="store_refined", on_done=self._refined_kept,
                     on_error=lambda e, t: self._failed("refine", e))
        self._update_marks()

    def _refined_kept(self, rp: Any) -> None:
        self.refined_stored = True
        self.tab.placement_changed()
        self._ask_proof()
        self._choice_open()
        self._lines_kept(rp)

    def _mean_shown(self, img: Any, rr: Any) -> None:
        if rr is not self.refined:
            return
        m = rr.mean
        self.mean_view.set_image(img)
        bp = m.best_point
        self.mean_view.set_layers([{"name": "centre", "px": [m.centre], "rgb": GRID_DOT, "style": "ring", "r": 6.0,
                                    "hit": False},
                                   {"name": "best point", "px": [bp], "rgb": BEST, "style": "cross", "r": 6.0}])
        same = abs(bp[0] - m.centre[0]) < 0.05 and abs(bp[1] - m.centre[1]) < 0.05
        # E-532 H4: the label has 237 px at 1280 x 775 (125 %); the rest is in the picture's tip
        self.best_label.configure(text="Best point (%.1f, %.1f)" % (bp[0], bp[1]))
        self._best_tip_text = ("The mean structure of %d patches; the best point is %s. Click the picture to name "
                               "another." % (m.n_used, "its centre" if same else "the point you named"))

    def _best_clicked(self, x: float, y: float) -> None:
        self.act_best_point(x, y)

    def act_best_point(self, x: Optional[float], y: Optional[float] = None) -> bool:
        """The point of the structure that counts, named once on the mean structure (None: its centre); every
        position is refined again to that point of its own structure."""
        self.best_point = None if x is None else (float(x), float(y))
        if self.refined is None:
            return False
        return self.act_refine()

    def _fill_positions(self) -> None:
        if self.structure == "lines":
            self._fill_lines_list()
            return
        t = self.pos_tree
        t.delete(*t.get_children())
        hscroll.reset(t)
        rr = self.refined
        if rr is None:
            return
        import numpy as np
        n = 0
        shown = []
        for r in rr.sites:
            pos = None
            if self.data is not None and int(r.site) == self.site:
                pos = self.data["positions"]
            bad = np.flatnonzero(~np.asarray(r.found, dtype=bool)).tolist()
            order = bad + [i for i in range(len(r.found)) if i not in set(bad)]
            for i in order[:400]:            # a list of the worst first (the not found), bounded
                taken = i in self.taken_in.get(int(r.site), set())
                rc = "%d, %d" % (int(pos["ROW"].iloc[i]), int(pos["COL"].iloc[i])) if pos is not None else str(i)
                vals = (rc, "", "", "", "", "", "%.2f" % r.match[i] if r.match[i] == r.match[i] else "-",
                        "yes" if r.found[i] else ("taken in" if taken else "no"),
                        "%+.1f" % r.move_px[i, 0], "%+.1f" % r.move_px[i, 1])
                t.insert("", "end", iid="%d:%d" % (int(r.site), i), text=str(r.site), values=vals,
                         tags=() if r.found[i] or taken else ("bad",))
                shown.append((str(r.site), vals))
                n += 1
        hscroll.fit_items(t, shown, grow="found")

    def _pos_row_picked(self) -> None:
        sel = self.pos_tree.selection()
        if not sel:
            return
        s, i = (int(v) for v in sel[0].split(":"))
        if s != self.site:
            self.act_set_site(s)
        self.pos_plot.mark(i)

    def act_take_in(self, site: Optional[int] = None, index: Optional[int] = None) -> bool:
        """A badly matched position taken in (or out again): it counts in the score and the features."""
        if site is None or index is None:
            sel = self.pos_tree.selection()
            if not sel:
                return False
            site, index = (int(v) for v in sel[0].split(":"))
        got = self.taken_in.setdefault(int(site), set())
        if int(index) in got:
            got.discard(int(index))
        else:
            got.add(int(index))
        self._fill_positions()
        return True

    # ===================================================================================== proof (D-51)
    def act_score(self, check: Optional[str] = None) -> bool:
        """The placement score (at the refined points when refined, else at the placed ones) and its offset map
        (refinement off), both in the process pool."""
        if self.stored is None or self.data is None:
            self.score_words.configure(text="Store a placement first: the score proves the stored one.")
            return False
        if check is not None:
            self.check_var.set(check)
        chk = self.check_var.get()
        chk = None if not chk or chk.startswith("(") else chk
        sites = list(self.book["sites"].get(self.ca, []))
        d = self.data
        self._busy("score", "Scoring the placement")
        self._t_score = time.perf_counter()
        pitch = self._pitch()

        def built(job: Any) -> None:
            from semlab.ml.placescore import placement_score
            self._submit_process(placement_score, job, name="The placement score", view="score",
                                 on_done=self._scored, on_error=lambda e, t: self._failed("score", e))
        self._submit(_score_build, self.app.ws, int(self.did), self.ca, self.channel, self.crop, self.stored,
                     d["size"], dict(self.offsets), self.refined, sites, pitch, chk,
                     {k: set(v) for k, v in self.taken_in.items()}, name="Reading the sites for the score",
                     view="score_build", on_done=built, on_error=lambda e, t: self._failed("score", e))
        return True

    def _scored(self, sc: Any) -> None:
        self.score = sc
        self.score_words.configure(text=sc.words[0])
        names = ["(proposed)"] + [f.name for f in sc.ranking]
        self.check_cb.configure(values=names)
        if self.check_var.get().startswith("("):
            self.check_var.set("(proposed)")
        sites = sorted(int(s.site) for s in sc.sites)
        found = {}
        if self.refined is not None:
            for r in self.refined.sites:
                found[int(r.site)] = r.found
        d = self.data
        pitch = self._pitch()

        def built(job: Any) -> None:
            from semlab.ml.placescore import offset_map
            self._submit_process(offset_map, job, name="The offset map", view="map", on_done=self._mapped,
                                 on_error=lambda e, t: self._failed("score", e))
        self._submit(pj.map_build_job, self.app.ws, int(self.did), self.ca, self.channel, self.crop, self.stored,
                     d["size"], dict(self.offsets), sites, pitch, sc.check, found, name="Reading the sites for the map",
                     view="map_build", on_done=built, on_error=lambda e, t: self._failed("score", e))
        self._enable()

    def _mapped(self, om: Any) -> None:
        self._idle("score")
        self.timing["score_map_s"] = time.perf_counter() - self._t_score
        self.omap = om
        self.way_cb.configure(values=["turn %g, flip %s" % w for w in om.ways])
        self.act_way(om.peak_way)
        words = list(om.words[:1]) + ([om.flip_words] if om.flip_words else [])
        self.map_words.configure(text="   ".join(words))
        self._enable()

    def act_way(self, way: int) -> None:
        om = self.omap
        if om is None or not 0 <= int(way) < len(om.ways):
            return
        self.way = int(way)
        self.way_cb.current(self.way)
        self._submit(_map_picture_job, om, self.way, name="The offset map", view="map_picture",
                     on_done=lambda img: self._map_shown(img, om))

    def _map_shown(self, img: Any, om: Any) -> None:
        if om is not self.omap:
            return
        import numpy as np
        self.map_view.set_image(img)
        dx, dy = np.asarray(om.dx, dtype=float), np.asarray(om.dy, dtype=float)
        layers = []
        if self.way == om.peak_way and len(dx) and len(dy):
            j = int(np.argmin(np.abs(dx - om.peak_dx)))
            i = int(np.argmin(np.abs(dy - om.peak_dy)))
            layers.append({"name": "peak", "px": [(j, i)], "rgb": BEST, "style": "ring", "r": 5.0})
        j0, i0 = int(np.argmin(np.abs(dx))), int(np.argmin(np.abs(dy)))
        layers.append({"name": "placement", "px": [(j0, i0)], "rgb": (255, 255, 255), "style": "cross", "r": 4.0,
                       "hit": False})
        self.map_view.set_layers(layers)

    def _map_tip(self) -> str:
        om = self.omap
        if om is None:
            return ""
        return "peak |r| %.2f at (%+.1f, %+.1f) px; chance %.2f" % (om.peak_r, om.peak_dx, om.peak_dy, om.map_chance)

    def act_use_map(self) -> bool:
        """The map's peak as the placement on screen: its turn and flip (the flip only when the map decided it) and
        its offset; the pick (when there is one) is pinned again under that turn and flip."""
        om = self.omap
        if om is None or self.stored is None:
            return False
        import dataclasses
        rot, flip, ox, oy = om.peak_placement
        if not om.flip_decided:
            flip = self.stored.flip
        if None not in (self.picks["row"], self.picks["col"], self.picks["index"]):
            self.turn, self.flip = float(rot), str(flip)
            self._maybe_pin(decide_flip=False)
            return True
        p = dataclasses.replace(self.stored, rotation=float(rot), flip=str(flip), offset_x=float(ox),
                                offset_y=float(oy))
        self._snap_pin(p, "map")
        return True

    def _snap_pin(self, placement: Any, by: str) -> None:
        """`placement` on screen, then pinned to the comb: the first placed position's nearest peaks on both
        profiles (the map's peak is a step of its grid; the pin puts every row on its peak), under its turn and
        flip (no fit decides them again)."""
        d = self.data
        if d is None:
            self._hand(placement, by)
            return
        self._hand(placement, by)
        site = self.site

        def snapped(px: Any) -> None:
            if site != self.site or self.data is not d:
                return
            import math
            py, pxk = d["peaks_y"], d["peaks_x"]
            i = next((k for k in range(len(px)) if all(math.isfinite(float(v)) for v in px[k])), None)
            if i is None or not (py.found and pxk.found):
                return
            iy, ix = py.nearest(float(px[i][1])), pxk.nearest(float(px[i][0]))
            if iy < 0 or ix < 0:
                return
            self.picks = {"row": float(py.centres[iy]), "col": float(pxk.centres[ix]), "index": int(i)}
            self.yprof.set_picked(self.picks["row"])
            self.xprof.set_picked(self.picks["col"])
            self.pos_plot.mark(int(i))
            self.turn, self.flip = float(placement.rotation), str(placement.flip)
            self._maybe_pin(decide_flip=False)
        self._submit(pj.placed_job, d["positions"], placement, d["size"], self.offsets.get(site),
                     name="Snapping to the peaks",
                     view="snap", on_done=snapped)

    def act_accept(self) -> bool:
        """"Accept this placement": the proof kept (the score, the map, at the refined points when they are
        kept); image features are taken from it only then (D-51)."""
        if self.score is None or self.stored is None or self.unsaved():
            self.proof_label.configure(text="Score the stored placement first; the proof is of the stored one.")
            return False
        self._submit(_accept, self.app.ws, int(self.did), self.ca, self.score, self.omap, self.channel,
                     self.channel if self.refined_stored else None, name="Accepting the placement", view="accept",
                     on_done=self._proof_status, on_error=lambda e, t: self.proof_label.configure(
                         text="Not accepted: %s" % e))
        return True

    # ===================================================================================== jobs and busy
    def _submit(self, fn: Any, *args: Any, name: str, view: str, **kw: Any) -> Any:
        return self.tab.submit(fn, *args, name=name, view="place_" + view, **kw)

    def _submit_process(self, fn: Any, *args: Any, name: str, view: str, **kw: Any) -> Any:
        return self.tab.submit_process(fn, *args, name=name, view="place_" + view, **kw)

    def _busy(self, what: str, text: str) -> None:
        self.running[what] = text
        self.bar_busy.configure(mode="indeterminate")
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
        self.message = "%s: %s" % ({"site": "The site cannot be read", "pin": "No pin", "fit": "The fit failed",
                                    "relay": "The comb could not be laid again", "refine": "The refinement failed",
                                    "score": "The score failed",
                                    "store": "Not stored", "profile": "No profiles", "two": "Two points",
                                    "flip": "The flips could not be scored"}.get(
            what, what), exc)
        if what == "site":
            self.img.show_message(self.message, "error")
        self._say()

    def act_cancel(self) -> None:
        saving = self._save is not None
        for v in ("site", "profile", "pin", "fit_build", "fit", "relay", "refine_build", "refine", "score_build", "score",
                  "map_build", "map", "flip_build", "flip", "lines_profile"):
            self.app.jobs.cancel_key(self.tab.key("place_" + v))
        self._save_cancel()
        self.running.clear()
        self.bar_busy.configure(mode="determinate", value=0.0)
        self.message = self.save_words if saving else "Cancelled."
        self._say()

    def _enable(self) -> None:
        busy = bool(self.running)
        st = lambda on: ["!disabled"] if on else ["disabled"]  # noqa: E731
        self._turn_ok_state()
        try:
            self.cancel_btn.state(st(busy))
            self.use_btn.state(st(self.work is not None and self.unsaved()))
            self.undo_btn.state(st(bool(self.undo_stack)))
            self.leave_btn.state(st(self.unsaved() or bool(self.undo_stack)))
            self.fit_btn.state(st(self.work is not None and self.data is not None))
            self.refine_btn.state(st(self.stored is not None and not self.unsaved()))
            self.score_btn.state(st(self.stored is not None and not self.unsaved()))
            self.use_map_btn.state(st(self.omap is not None))
            self.accept_btn.state(st(self.score is not None and not self.unsaved()))
            self.take_btn.state(st(self.refined is not None))
            self._lines_enable()
        except tk.TclError:
            pass
        self._steps_changed()

    def _clear_results(self) -> None:
        self.sites_tree.delete(*self.sites_tree.get_children())
        self.pos_tree.delete(*self.pos_tree.get_children())
        self.fit_words.configure(text="")
        self.refine_words.configure(text="")
        self.score_words.configure(text="")
        self.map_words.configure(text="")
        self.mean_view.clear()
        self.map_view.clear()
        self._lines_results_clear()
        self.taken_in = {}
        self.best_point = None
        self.best_label.configure(text="Best point: the centre")
        self._best_tip_text = ""

    def _focus(self, w: Any) -> None:
        try:
            w.focus_set()
        except tk.TclError:
            pass

    # ===================================================================================== the test hook
    def page_state(self) -> Dict[str, Any]:
        d = self.data
        p = self.work
        return {
            "dataset_id": self.did, "csv": self.csv_name, "carearea": self.ca, "site": self.site,
            "channel": self.channel, "crop": self.crop, "roi": self.roi, "roi_words": self._roi_sentence(),
            "scale_words": self._scale_sentence(), "pixel_sizes": d.get("pixel_sizes") if d else None,
            "pixel": self._pixel_state(), "pixel_typed": self.pixel_typed, "pixel_field": self.pixel_var.get(),
            "pixel_src": {"shown": self.pixel_src.shown_text(), "whole": self.pixel_src.whole_text,
                          "cut": self.pixel_src.is_cut(), "width": self.pixel_src.winfo_width()},
            "careareas": list((self.book or {}).get("careareas", [])),
            "sites": list((self.book or {}).get("sites", {}).get(self.ca, [])),
            "loaded": d is not None, "size": d["size"] if d else None,
            "polarity": d["polarity"] if d else None, "guess": d["guess"] if d else None,
            "peaks": (len(d["peaks_y"].centres), len(d["peaks_x"].centres)) if d else None,
            "pitch": (d["peaks_y"].pitch_px, d["peaks_x"].pitch_px) if d else None,
            "turn": (d["orientation"].turn, d["orientation"].by) if d and d["orientation"] is not None else None,
            "orientation_words": list(d["orientation"].words) if d and d["orientation"] is not None else [],
            "picks": dict(self.picks), "pinned": self.pin is not None,
            "pin_words": list(self.pin.words) if self.pin is not None else [],
            "flip_words": self.pin.flip_words if self.pin is not None else "",
            "turn_told": self._turn_told(), "turn_ok": not self.turn_ok_btn.instate(["disabled"]),
            "flip_way": self.flip_var.get().split(" ")[0], "flip_sentence": self._flip_sentence(),
            "flip_scores": None if self.flip_result is None else {
                "words": self.flip_result["words"], "best": self.flip_result["best"],
                "told": self.flip_result["told"], "margin": self.flip_result["margin"],
                "check": self.flip_result["check"], "chance": self.flip_result["chance"],
                "turn": self.flip_result["turn"], "turn_told": self.flip_result.get("turn_told", True),
                "blind": list(self.flip_result.get("blind", [])),
                "ways": [(w["way"], w["score"], w["n_on"]) for w in self.flip_result["ways"]]},
            "work": p.to_dict() if p is not None else None, "work_by": self.work_by,
            "stored": self.stored.to_dict() if self.stored is not None else None, "unsaved": self.unsaved(),
            "offsets": dict(self.offsets), "undo": len(self.undo_stack),
            "words": self.words.whole_text, "hand_note": self.hand_note.whole_text,
            "stored_words": self.stored_label.whole_text, "adjust": bool(self.adjust_var.get()),
            "mode": self.img.mode(), "marks": self.img.drawn_marks,
            "layers": [(L.get("name"), len(L["px"])) for L in self.img.layers()],
            "yprof": self.yprof.page_state(), "xprof": self.xprof.page_state(),
            "large": None if self.large is None or not self.large.alive() else self.large.page_state(),
            "contrast": {"range": tuple(self.contrast), "label": self.contrast_label.cget("text"),
                         "slider": tuple(self.contrast_slider.values()),
                         "picture": None if self.data is None else tuple(self.data.get("contrast", ()))},
            "fit": None if self.fit is None else {"words": self.fit.words,
                                                  "sites": [(f.site, f.offset, f.ok) for f in self.fit.sites]},
            "fit_words": self.fit_words.whole_text,
            "refined": None if self.refined is None else {"summary": self.refined.summary,
                                                          "sites": len(self.refined.sites)},
            "refine_words": self.refine_words.whole_text, "refined_stored": self.refined_stored,
            "best_point": self.best_point, "best_words": self.best_label.whole_text,
            "positions_listed": len(self.pos_tree.get_children()),
            "score": None if self.score is None else {"check": self.score.check, "r": self.score.r,
                                                      "chance": self.score.chance, "above": self.score.above},
            "score_words": self.score_words.whole_text, "map_words": self.map_words.whole_text,
            "map": None if self.omap is None else {"peak_way": self.omap.peak_way, "flip_decided": self.omap.flip_decided,
                                                   "flip": self.omap.flip, "cannot_tell": self.omap.cannot_tell,
                                                   "clear": self.omap.clear, "margin": self.omap.flip_margin},
            "accepted": self.accepted, "proof_words": self.proof_words, "message": self.message,
            "running": dict(self.running), "short": self.short, "side_page": self.side_page,
            "step": self.step(), "summaries": dict(self.sum_shown), "csv_view": self.csv_view,
            "grid_rows": bool(self.grid_bits.winfo_ismapped()), "hand_row": bool(self.hand.winfo_ismapped()),
            "proof_line": self.proof_line.whole_text,
            "timing": dict(self.timing), "structure": self.structure, "lines": self.lines_state(),
            "positions": self.choice_state(),
            "buttons": dict((k, not getattr(self, k).instate(["disabled"])) for k in (
                "use_btn", "undo_btn", "leave_btn", "fit_btn", "refine_btn", "score_btn", "use_map_btn",
                "accept_btn")),
        }


def _differs(a: Any, b: Any) -> bool:
    keys = ("scale_x", "scale_y", "rotation", "offset_x", "offset_y")
    return any(abs(float(getattr(a, k)) - float(getattr(b, k))) > 1e-9 for k in keys) or a.flip != b.flip


def _picture_job(ctx: Any, mean: Any) -> Any:
    return pj.structure_picture(mean)


def _map_picture_job(ctx: Any, om: Any, way: int) -> Any:
    return pj.map_picture(om, way)


def _score_build(ctx: Any, ws: Any, did: int, ca: str, channel: str, crop: int, placement: Any, size: Any,
                 offsets: Dict[int, Any], refined: Any, sites: Sequence[int], pitch: Any, check: Optional[str],
                 taken_in: Dict[int, Any]) -> Any:
    """The score's request at the refined points, or (not refined yet) at the placed ones of every site."""
    if refined is not None:
        return pj.score_build_job(ctx, ws, did, ca, channel, crop, placement, size, offsets, refined, pitch, check,
                                  taken_in)
    return pj.score_placed_job(ctx, ws, did, ca, channel, crop, placement, size, offsets, sites, pitch, check)


def _accept(ctx: Any, ws: Any, did: int, ca: str, score: Any, omap: Any, channel: str, refined: Any) -> Any:
    ws.set_placement_proof(int(did), ca, score, omap, accepted_by="user", channel=channel, refined=refined,
                           made_by="Images tab")
    return ws.placement_accepted(int(did), ca)
