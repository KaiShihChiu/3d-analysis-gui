"""The Place page's structure Lines between bars (decision D-57, plan item W10-ui-fsw-compare; the owner's three rounds
of 2026-12-17; the brief W10-fsw-lines part D). A mixin of `placing.PlacePage`.

Structure: Grid (today's screen, unchanged) | Lines between bars (a bar above the image). With Lines the page asks for
what the kind needs, in the side page "Lines": a polarity per axis (the csv's columns are the dark gaps of the x
profile, its rows the bright lines of the y profile), a ROI per projection (x, y; drawn on the image in two outline
styles named beside the buttons, kept with `Workspace.set_rois`, proposed from another csv with `propose_rois` /
`take_rois`, copied with "Use for other csv..." / `copy_rois`), the check feature, and "Propose lines"
(`fswlines.propose_lines` in the process pool: the csv's grid laid on the image's gaps and lines as a rigid comb; the
counts in words, a count that does not hold is a warning and nothing is taken from it). The direction of the csv's
axes against the image is one fact per csv and care area (`set_direction`): the words say how it was decided; when it
cannot tell, the default stands and two buttons per axis ask the user.

Refine (the Refine page, in both structures): "Best point: Peak top | Geometric centre" (`set_refined_point`, no
job: both points are found by one refinement and kept; D-61: the peak top is the default and the words say "(default)",
then "(chosen by you)"; the point in use is marked on the image and on both profiles, the other point fainter, a line
not found in red; `tabs/placing_save.py` saves it), Compare (both points on the image, joined by a line), the
strip's half width (1 to 12 px; a change refines again); the mean line of each kind with both points marked takes the
mean structure's cell; the list has both y, their difference, the match and found. Nothing moves between Grid and
Lines, between the points or as results come in (D-55): every widget is there from the start, only its state changes.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import placing_jobs as pj
from semlab.ui import profile_save as ps
from semlab.ui import theme
from semlab.ui.widgets import hscroll
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.tooltip import Tooltip

ROI_X_COLOR = "#d9b84a"     # the x projection's ROI: a solid amber outline
ROI_Y_COLOR = "#2f7fd0"     # the y projection's ROI: a dashed blue outline
PEAK_RGB = ps.POINT_RGB["peak"]       # the peak top: a blue dot
CENTRE_RGB = ps.POINT_RGB["centre"]   # the geometric centre: an orange square
LOST_RGB = ps.LOST_RGB                # not found: stays at level 2, a red cross
CSV_RGB = (255, 212, 59)
LIST_CHUNK = 150            # rows put into the list per Tk pass (a stall over 50 ms is a defect)
MIN_ROI = 8                 # a ROI is at least this many pixels each way
# the Advanced row (E-560): name -> (label, default shown, least, most, decimals, what it is)
ADV_FIELDS = (("min_match", "Least match", "0.5", 0.0, 0.99), ("min_amp", "Least height", "0.3", 0.0, 1.0),
              ("centre_level", "Centre level", "0.15", 0.02, 0.9), ("x_pitch", "x pitch (px)", "", None, None),
              ("smooth_px", "Smoothing (px)", "", 0.0, 6.0))
ADV_WORDS = {"min_match": "least match", "min_amp": "least height", "centre_level": "centre level",
             "smooth_px": "smoothing", "x_pitch": "x pitch"}
SMOOTH_HINT = "1 to 2 px helps on noisy images; 3 px and more costs accuracy"


class _FitView(object):
    """What `placing.PlacePage.fit` holds for the lines kind: the sites' fits and one line of words."""

    def __init__(self, fit: Any) -> None:
        self.sites = list(fit.sites)
        self.words = " ".join(str(w) for w in fit.words[-1:]) if fit.words else ""
        self.placement = fit.placement
        self.lines = True


class _Dir(object):
    """builder-ml's `Direction` read as the workspace's `DirectionRecord` (by: 'given' is the user's, '' cannot tell)."""

    def __init__(self, d: Any) -> None:
        self.sign_y, self.sign_x = float(d.sign_y), float(d.sign_x)
        self.decided_y, self.decided_x = bool(d.decided_y), bool(d.decided_x)
        by = str(d.by or "")
        self.by = {"given": "user", "": "cannot tell"}.get(by, by)
        self.scores, self.check, self.words = dict(d.scores or {}), str(d.check or ""), str(d.words or "")

    def signs(self) -> Tuple[Optional[float], Optional[float]]:
        return (self.sign_y if self.decided_y else None, self.sign_x if self.decided_x else None)


class LinesMixin(object):
    LIST_GRID = ("rc", "dx", "dy", "match", "found")
    LIST_LINES = ("rc", "kind", "x", "ypk", "yctr", "gap", "match", "found")
    # column widths in P units: the grid list's, and the lines list's (narrower, so the image keeps its room)
    WIDTHS_GRID = {"rc": 70, "kind": 34, "x": 46, "ypk": 52, "yctr": 58, "gap": 44, "dx": 54, "dy": 54, "match": 56,
                   "found": 50}
    WIDTHS_LINES = {"rc": 38, "kind": 42, "x": 40, "ypk": 56, "yctr": 62, "gap": 40, "match": 50, "found": 40}

    # ===================================================================================== state
    def _lines_init(self) -> None:
        self.structure = "grid"
        self._struct_by = {}            # type: Dict[tuple, str]    (csv, care area) -> the structure the user chose
        self.roi_x = None               # type: Optional[tuple]
        self.roi_y = None               # type: Optional[tuple]
        self.roi_record = None          # type: Any
        self.roi_proposal = None        # type: Any
        self.roi_ignored = False
        self.roi_target = None          # type: Optional[str]    'x' | 'y' while the user draws it
        self.pol_x, self.pol_y = pj.POL_X, pj.POL_Y
        self.direction = None           # type: Any
        self.check = None               # type: Optional[str]
        self.check_choices = []         # type: List[str]
        self.lines_fit = None           # type: Any
        self.lines_count_words = ""
        self.lines_count_ok = True
        self.lines_warn = []            # type: List[str]
        self.lines_set = None           # type: Optional[Dict[str, Any]]
        self.refined_raw = None         # type: Any
        self.point = "peak"
        self.point_chosen = False       # D-61: the peak top is the default; True once the user switched the point
        self.compare = False
        self.strip_half = pj.STRIP_DEFAULT
        self.lines_rc = {}              # type: Dict[int, Any]
        self.roi_note = ""
        self.copy_words = ""
        self.point_note = ""
        self.how_note = ""
        self.prop_words = ""
        self.list_sort = ("", False)
        self.copy_dialog = None         # type: Any
        self._list_gen = 0
        self._list_rows = []            # type: List[Dict[str, Any]]
        self._list_pos = 0
        self._line_tip_text = ""
        self._point_pending = False
        self._lines_ready = False
        self.adv = dict((k, None) for k, _l, _d, _lo, _hi in ADV_FIELDS)   # type: Dict[str, Optional[float]]
        self.adv_open = False
        self.adv_pitch_used = None      # type: Optional[float]   the x pitch the kept set was made with
        self.adv_msg = ""
        self.adv_vars = {}              # type: Dict[str, Any]

    def _lines_reset(self) -> None:
        """A care area (or csv) opened: nothing of the lines kind is known until `_lines_open` reads what is kept."""
        self.roi_x = self.roi_y = None
        self.roi_record = self.roi_proposal = None
        self.roi_ignored = False
        self.roi_target = None
        self.direction = None
        self.lines_fit = None
        self.lines_count_words, self.lines_count_ok, self.lines_warn = "", True, []
        self.lines_set = None
        self.refined_raw = None
        self.lines_rc = {}
        self.roi_note = self.copy_words = self.point_note = ""
        self._point_pending = False
        self._lines_ready = False
        self.point_chosen = False
        self.adv = dict((k, None) for k in self.adv)
        self.adv_pitch_used, self.adv_msg = None, ""
        self.say, self.found_pending = pj.empty_say(), None
        self._list_gen += 1
        self.structure = self._struct_by.get((self.did, self.ca), "grid")
        self._apply_structure(redraw=False)

    # ===================================================================================== build
    def _build_structure(self, bar: Any) -> None:
        P = theme.px
        self.struct_seg = Segmented(bar, [("grid", "Grid"), ("lines", "Lines between bars")], value="grid",
                                    on_change=lambda v: self.act_set_structure(v, user=True))
        self.struct_seg.pack(side="left", padx=(P(4), 0))
        Tooltip(self.struct_seg, lambda e=None: ("Structure of the csv's positions: Grid (peaks on a grid, matched to the "
                                                 "mean structure) or Lines between bars (thin lines between the bars of "
                                                 "a pattern, read on a strip profile; two best points)"))

    def _build_lines(self, p: Any) -> None:
        P = theme.px
        p.columnconfigure(0, weight=1)
        # the two ROIs: each in its own outline style, named here by a swatch (a legend outside the image), each with
        # the polarity of its axis (the csv's columns are the dark gaps of the x profile, its rows the bright lines of
        # the y profile)
        self.roi_swatch, self.roi_label, self.roi_draw_btn, self.roi_clear_btn = {}, {}, {}, {}
        for k, which in enumerate(("x", "y")):
            fr = ttk.Frame(p)
            fr.grid(row=k, column=0, sticky="ew", pady=(0 if k == 0 else P(1), 0))
            sw = tk.Canvas(fr, width=P(20), height=P(12), highlightthickness=0, background="#ffffff", borderwidth=0)
            sw.pack(side="left")
            col = ROI_X_COLOR if which == "x" else ROI_Y_COLOR
            sw.create_line(1, P(6), P(20) - 1, P(6), fill=col, width=2, dash=(4, 3) if which == "y" else ())
            self.roi_swatch[which] = sw
            ttk.Label(fr, text="ROI %s" % which).pack(side="left", padx=(P(3), P(3)))
            b = ttk.Button(fr, text="Draw", width=-4, style="Small.TButton",
                           command=lambda w=which: self.act_draw_lines_roi(w))
            b.pack(side="left")
            self.roi_draw_btn[which] = b
            b = ttk.Button(fr, text="Clear", width=-4, style="Small.TButton",
                           command=lambda w=which: self.act_set_lines_roi(w, None))
            b.pack(side="left", padx=(P(2), 0))
            self.roi_clear_btn[which] = b
            if which == "x":
                seg = self.polx_seg = Segmented(fr, [("dark", "Dark"), ("bright", "Bright")], value=pj.POL_X,
                                                on_change=lambda v: self.act_set_lines_polarity("x", v))
            else:
                seg = self.poly_seg = Segmented(fr, [("bright", "Bright"), ("dark", "Dark")], value=pj.POL_Y,
                                                on_change=lambda v: self.act_set_lines_polarity("y", v))
            seg.pack(side="left", padx=(P(4), 0))
            Tooltip(seg, lambda e=None, w=which: ("Polarity of the %s projection: the csv's %s are the %s of the %s "
                                                  "profile (the default)" % (
                                                      w, "columns" if w == "x" else "rows",
                                                      "dark gaps" if w == "x" else "bright lines", w)))
            lab = CutLabel(fr, text="", chars=4)
            lab.pack(side="left", fill="x", expand=True, padx=(P(4), 0))
            self.roi_label[which] = lab
        # one row: Use for other csv..., then the words (the proposal from another csv, or what the copy did) and the
        # proposal's Use | Ignore
        fr = ttk.Frame(p)
        fr.grid(row=2, column=0, sticky="ew", pady=(P(2), 0))
        self.copy_btn = ttk.Button(fr, text="Use for other csv...", width=-4, style="Small.TButton",
                                   command=lambda: self.act_copy_rois())
        self.copy_btn.pack(side="left")
        self.prop_use_btn = ttk.Button(fr, text="Use", width=-4, style="Small.TButton",
                                       command=lambda: self.act_use_proposed_rois())
        self.prop_use_btn.pack(side="left", padx=(P(8), 0))
        self.prop_ignore_btn = ttk.Button(fr, text="Ignore", width=-4, style="Small.TButton",
                                          command=lambda: self.act_ignore_proposed_rois())
        self.prop_ignore_btn.pack(side="left", padx=(P(2), 0))
        self._build_anyway(fr)          # W15: "Use anyway" (fewer lines or gaps found than the csv asks)
        # the words of the copy or of the proposal: a row of their own, two lines (whole at 1920 x 1080, W10-ui-polish)
        self.copy_label = CutLabel(p, text="", lines=2)
        self.copy_label.grid(row=3, column=0, sticky="ew")
        fr = ttk.Frame(p)
        fr.grid(row=4, column=0, sticky="ew", pady=(P(2), 0))
        self.propose_btn = ttk.Button(fr, text="Propose lines", style="Accent.TButton", width=-4,
                                      command=lambda: self.act_propose_lines())
        self.propose_btn.pack(side="left")
        self._build_shift(fr)           # W15: arrows and the start / count of each axis, in this row's room (round 6)
        self.counts_label = CutLabel(p, text="", lines=1)
        self.counts_label.grid(row=5, column=0, sticky="ew")
        # D-59 point 3: what the program concluded (the columns, the direction and how it was told) is in the normal text
        # colour; only an explanation is gray
        # the columns' words (E-560): "Columns line up (largest offset 0.5 px)", or which columns sit where
        self.cols_label = CutLabel(p, text="", lines=3)
        self.cols_label.grid(row=6, column=0, sticky="ew")
        # W15 round 4: the direction's one-line sentence ("csv y: same as the image; csv x: ...") stood over the two
        # Same / Opposite pairs that say the same: it is their tip now (`dir_text`), the room is the csv plot's
        self.dir_text = ""
        # W15 round 6 (the owner: "what is this feature choice for?"): the picker that was "Check" in the row of Propose lines
        # is "Direction by" now, beside the sentence that reports its score (the same two lines' room, nothing grows)
        hw = ttk.Frame(p)
        hw.grid(row=7, column=0, sticky="ew")
        hw.columnconfigure(1, weight=1)
        pick = ttk.Frame(hw)
        pick.grid(row=0, column=0, sticky="nw")
        self.lcheck_label = ttk.Label(pick, text="Direction by", style="Tight.TLabel", font="TkSmallCaptionFont")
        self.lcheck_label.pack(anchor="w")
        self.lcheck_var = tk.StringVar(value="")
        self.lcheck_cb = ttk.Combobox(pick, textvariable=self.lcheck_var, state="readonly", width=12,
                                      style="Compact.TCombobox")
        self.lcheck_cb.pack(anchor="w")
        self.how_label = CutLabel(hw, text="", lines=2, chars=4)
        self.how_label.grid(row=0, column=1, sticky="nsew", padx=(P(6), 0))
        self.lcheck_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_check(self.lcheck_var.get()))
        for w in (self.lcheck_label, self.lcheck_cb):
            Tooltip(w, lambda e=None: self._check_tip())
        fr = ttk.Frame(p)
        fr.grid(row=8, column=0, sticky="ew", pady=(P(2), 0))
        ttk.Label(fr, text="csv y").pack(side="left")
        self.diry_seg = Segmented(fr, [("same", "Same"), ("opposite", "Opposite")], value=None,
                                  on_change=lambda v: self.act_set_direction(y=v))
        self.diry_seg.pack(side="left", padx=(P(3), P(10)))
        ttk.Label(fr, text="csv x").pack(side="left")
        self.dirx_seg = Segmented(fr, [("same", "Same"), ("opposite", "Opposite")], value=None,
                                  on_change=lambda v: self.act_set_direction(x=v))
        self.dirx_seg.pack(side="left", padx=(P(3), 0))
        Tooltip(fr, lambda e=None: (self.dir_text + "\n" if self.dir_text else "") +
                "Which way the csv's axes run against the image (same: its y grows up the picture, "
                "its x to the right). Told by the program, or by you when it cannot tell.")
        self._build_advanced(p, 9)

    def _build_advanced(self, p: Any, row: int) -> None:
        """"Advanced", closed by default: the three constants of the lines refinement, the smoothing of both jobs and the
        x pitch by hand. Its room is fixed (D-55): the rows keep their height when the fields are hidden, so nothing
        moves when it opens. Closed, the header says the values in use."""
        P = theme.px
        head = ttk.Frame(p)
        head.grid(row=row, column=0, sticky="ew", pady=(P(2), 0))
        self.adv_var = tk.BooleanVar(value=False)
        self.adv_cb = ttk.Checkbutton(head, text="Advanced", variable=self.adv_var,
                                      command=lambda: self.act_advanced(self.adv_var.get()))
        self.adv_cb.pack(side="left")
        self.adv_summary = CutLabel(head, text="", style="Muted.TLabel", chars=4, lines=2)
        self.adv_summary.pack(side="left", fill="x", expand=True, padx=(P(6), 0))
        # W10-ui-polish: the fields are the second view of the chart's cell (csv_host): "csv positions" | "Advanced",
        # each the cell's whole size, so the chart is never squeezed and nothing changes size when the view switches
        room = self.adv_room = ttk.Frame(self.csv_host)
        room.grid(row=0, column=0, sticky="nsew")
        for c in (1, 3):
            room.columnconfigure(c, weight=1)
        for r in range(3):
            room.rowconfigure(r, minsize=P(28))
        self.adv_widgets = []           # type: List[Any]
        self.adv_entries = {}           # type: Dict[str, Any]
        place = {"min_match": (0, 0), "min_amp": (0, 2), "centre_level": (1, 0), "x_pitch": (1, 2),
                 "smooth_px": (2, 0)}
        for key, label, _dflt, _lo, _hi in ADV_FIELDS:
            r, c = place[key]
            lab = ttk.Label(room, text=label)
            lab.grid(row=r, column=c, sticky="w")
            var = self.adv_vars[key] = tk.StringVar(value="")
            ent = ttk.Entry(room, textvariable=var, width=5)
            ent.grid(row=r, column=c + 1, sticky="w", padx=(P(3), P(8)))
            ent.bind("<Return>", lambda e=None, k=key: self.act_set_advanced(k, self.adv_vars[k].get()))
            ent.bind("<FocusOut>", lambda e=None, k=key: self.act_set_advanced(k, self.adv_vars[k].get()))
            self.adv_entries[key] = ent
            self.adv_widgets += [lab, ent]
        # the smoothing's hint under the fields (and the refusal's words, the same slot: they never show together)
        self.adv_hint = CutLabel(room, text=SMOOTH_HINT, lines=2, style="Muted.TLabel")
        self.adv_hint.grid(row=3, column=0, columnspan=4, sticky="new")
        room.rowconfigure(3, weight=1)
        Tooltip(room, lambda e=None: self._adv_tip())
        self._adv_visible(False)

    def _build_lines_row(self, p: Any) -> Any:
        P = theme.px
        fr = ttk.Frame(p)
        ttk.Label(fr, text="Best point").pack(side="left")
        self.point_seg = Segmented(fr, [("peak", "Peak top"), ("centre", "Centre")], value="peak",
                                   on_change=lambda v: self.act_set_point(v))
        self.point_seg.pack(side="left", padx=(P(3), P(6)))
        self.compare_var = tk.BooleanVar(value=False)
        self.compare_cb = ttk.Checkbutton(fr, text="Compare", variable=self.compare_var,
                                          command=lambda: self.act_set_compare(self.compare_var.get()))
        self.compare_cb.pack(side="left")
        ttk.Label(fr, text="Strip").pack(side="left", padx=(P(6), P(2)))
        self.strip_var = tk.StringVar(value=str(pj.STRIP_DEFAULT))
        self.strip_sb = ttk.Spinbox(fr, from_=pj.STRIP_MIN, to=pj.STRIP_MAX, width=3, textvariable=self.strip_var,
                                    command=lambda: self.act_set_strip(self.strip_var.get()))
        self.strip_sb.pack(side="left")
        self.strip_sb.bind("<Return>", lambda e=None: self.act_set_strip(self.strip_var.get()))
        self.strip_sb.bind("<FocusOut>", lambda e=None: self.act_set_strip(self.strip_var.get()))
        Tooltip(fr, lambda e=None: ("Best point: the peak top of each line, or the geometric centre of its extent (the button Centre); both "
                                    "are found by one refinement and kept, switching needs no job. The peak top is the "
                                    "default. %s. Compare joins the two points of a line. "
                                    "Strip: the strip's half width in pixels (%d to %d) the line's profile is read "
                                    "over; a change refines again." % (ps.legend_words(self.point), pj.STRIP_MIN,
                                                                       pj.STRIP_MAX)))
        return fr

    # ===================================================================================== the structure
    def act_set_structure(self, value: str, user: bool = False) -> bool:
        """Grid | Lines between bars for the csv and care area on screen."""
        if value not in ("grid", "lines"):
            return False
        self.structure = value
        self._struct_by[(self.did, self.ca)] = value
        self._apply_structure()
        if value == "lines" and user:
            self.act_side("lines")
        return True

    def _apply_structure(self, redraw: bool = True) -> None:
        """The widgets of the structure now in force; `redraw` False: the care area is being opened (the site on
        screen is the old one: its profiles must not be read again, they would set the new care area's turn)."""
        lines = self.structure == "lines"
        self.struct_seg.set(self.structure)
        self._grid_rows_shown()
        try:
            for w in (self.roi_btn, self.whole_btn):
                w.state(["disabled"] if lines else ["!disabled"])
            for v in ("bright", "dark"):
                self.pol_seg.set_enabled(v, not lines)
            if lines:
                self.mean_view.grid_remove()
                self.line_view.grid()
                self.pos_tree.configure(displaycolumns=self.LIST_LINES)
                for k, wd in self.WIDTHS_LINES.items():
                    self.pos_tree.column(k, width=theme.px(wd))
                hscroll.reset(self.pos_tree, floor=True)
                self.pos_tree.heading("rc", text="No.")
            else:
                for k, wd in self.WIDTHS_GRID.items():
                    self.pos_tree.column(k, width=theme.px(wd))
                hscroll.reset(self.pos_tree, floor=True)
                self.pos_tree.heading("rc", text="Row, col")
                self.line_view.grid_remove()
                self.mean_view.grid()
                self.pos_tree.configure(displaycolumns=self.LIST_GRID)
        except tk.TclError:
            return
        self._boxes_shown()
        self._lines_shown()
        self._found_shown()
        if self.side_page in ("sites", "lines"):
            self.side_page = "lines" if lines else "sites"       # the Place step's controls follow the kind
            self._show_side()
        if self.data is not None and redraw:
            if lines and self.data.get("lines") is None:
                self._profile_again()
            elif lines and not self._lines_read_current():
                pass                    # read with other ROIs than the ones in force (W15 B): read again, drawn when back
            else:
                self._profiles_shown()
            self._update_marks()
        if lines and self.lines_set is not None:
            self._lines_set_shown()
        elif not lines:
            self._fill_positions()
            mean = getattr(self.refined, "mean", None)      # the Grid kind's own words, not the Lines kind's
            self.best_label.configure(text="Best point: the centre" if mean is None else
                                      "Best point (%.1f, %.1f)" % tuple(mean.best_point))
        self._say()

    def _grid_rows_shown(self) -> None:
        """D-59 point 2: the Grid kind's rows of controls (Draw ROI, Whole, Flip, Turn 0 ok and the hand row: Drag,
        px/unit, Turn 90, Flip x, Flip y, Offset, Apply, Two points) are not shown in the Lines kind, whose pane has its
        own; "Adjust by hand" brings them back. The Grid's Bright | Dark pair is the Grid's alone (the Lines kind has one
        pair per projection, beside its ROI). The height they leave goes to the image."""
        lines = self.structure == "lines"
        hand = bool(self.adjust_var.get())
        try:
            self.pol_seg.pack_forget()
            self.grid_bits.pack_forget()
            if not lines:
                self.pol_seg.pack(in_=self.grid_row, side="left")
            if not lines or hand:
                self.grid_bits.pack(in_=self.grid_row, side="left")
            if not lines or hand:
                self.hand.grid()
            else:
                self.hand.grid_remove()
            # A4: in the Lines kind the Data bar and "Adjust by hand" stand in the first row, after the kind switch, and
            # the second row is there only while "Adjust by hand" is ticked (its Draw ROI, Whole, Flip and Turn 0 ok)
            for w in (self.crop_label, self.crop_sb, self.adjust_cb):
                w.pack_forget()
            if lines:
                self.crop_label.pack(in_=self.bar1, side="left", padx=(theme.px(8), 0), before=self.csv_label)
                self.crop_sb.pack(in_=self.bar1, side="left", padx=(theme.px(3), 0), before=self.csv_label)
                self.adjust_cb.pack(in_=self.bar1, side="left", padx=(theme.px(8), 0), before=self.csv_label)
            else:
                self.crop_label.pack(in_=self.bar2, side="left", before=self.grid_row)
                self.crop_sb.pack(in_=self.bar2, side="left", padx=(theme.px(3), theme.px(4)), before=self.grid_row)
                self.adjust_cb.pack(in_=self.bar2, side="right")
            self.bar2.pack_forget()
            if not lines or hand:
                self.bar2.pack(in_=self.bar, side="top", fill="x", pady=(theme.px(3), 0))
        except tk.TclError:
            pass

    # ===================================================================================== what is kept
    def _lines_args(self) -> Optional[tuple]:
        if self.structure != "lines":
            return None
        return (self.roi_x, self.roi_y, self.pol_x, self.pol_y, self.adv["x_pitch"], self.adv["smooth_px"])

    def _lines_read_current(self) -> bool:
        """W15 B: the profiles on screen are the function of what is in force. The record of the ROIs (a job) and the
        site's profiles (another) land in either order, and the ROI may be drawn while the site is read: whatever was
        read with other arguments than the ones in force is read again here (False: it was; the new read is on its way)."""
        d = self.data
        if self.structure != "lines" or d is None or d.get("lines") is None:
            return True
        if tuple(d["lines"].get("asked", ())) == pj.lines_args_key(*self._lines_args()):
            return True
        self._lines_profile_again()
        return False

    # ===================================================================================== the Advanced row (E-560)
    def act_advanced(self, on: bool) -> bool:
        """Open or close the Advanced row (closed by default; its room is there either way)."""
        self.adv_open = bool(on)
        self.adv_var.set(self.adv_open)
        if self.adv_open and self.short and not self.csv_view:
            self.act_side("csv")                # a short window shows the chart's cell in the controls' place
        self._adv_visible(self.adv_open)
        return True

    def _adv_visible(self, on: bool) -> None:
        """The chart's cell holds the csv positions or, when Advanced is open on the Lines page, the Advanced fields:
        two views of the cell's whole size (the same place, nothing resizes)."""
        page = self.side_page
        shows = bool(on) and (page == "lines" or (bool(self.short) and self.csv_view))
        if shows:
            self.pos_plot.grid_remove()
            self.adv_room.grid()
        else:
            self.adv_room.grid_remove()
            self.pos_plot.grid()

    def _adv_cell(self) -> None:
        """The side's page changed: the cell shows the view that page asks for."""
        self._adv_visible(self.adv_open)

    def _adv_range(self, key: str) -> Tuple[float, float]:
        """The allowed range of an argument (builder-ml's): the x pitch is 3 px to half the x profile's width."""
        for k, _lab, _dflt, lo, hi in ADV_FIELDS:
            if k == key and lo is not None:
                return float(lo), float(hi)
        from semlab.ml.profiles import MIN_PITCH_PX
        d = self.data
        width = None
        if d is not None and d.get("lines") is not None:
            width = len(d["lines"]["x_profile"].x)
        elif d is not None:
            width = d["size"][0]
        return float(MIN_PITCH_PX), (float(width) / 2.0 if width else 10.0 ** 4)

    def _adv_check(self, key: str, text: Any) -> Tuple[bool, Optional[float], str]:
        """(accepted, the value (None: the default / found / today's), the refusal's words with the range)."""
        t = str(text if text is not None else "").strip().replace(",", ".")
        if not t:
            return True, None, ""
        try:
            v = float(t)
        except ValueError:
            v = float("nan")
        lo, hi = self._adv_range(key)
        if not (v == v and lo <= v <= hi):
            label = dict((k, l) for k, l, _d, _lo, _hi in ADV_FIELDS)[key]
            unit = " px" if key in ("smooth_px", "x_pitch") else ""
            more = " (half the x profile)" if key == "x_pitch" else ""
            return False, None, "%s is %.4g to %.4g%s%s, not %s." % (label.replace(" (px)", ""), lo, hi, unit, more,
                                                                        t if len(t) < 14 else t[:12] + "...")
        return True, v, ""

    def act_set_advanced(self, key: str, text: Any) -> bool:
        """The user's value of one Advanced field ('' : the default, found, today's). A value out of its range is refused
        at the field (the old value comes back, the range is said in the hint's place); a changed one acts at once:
        the three constants refine again, the smoothing and the x pitch also find the lines again."""
        if key not in self.adv:
            return False
        ok, v, msg = self._adv_check(key, text)
        if not ok:
            self.adv_msg = msg
            self._adv_shown()
            return False
        self.adv_msg = ""
        dflt = dict((k, d) for k, _l, d, _lo, _hi in ADV_FIELDS)[key]
        if v is not None and dflt and abs(v - float(dflt)) < 1e-12:
            v = None
        changed = v != self.adv[key]
        self.adv[key] = v
        self._adv_shown()
        if changed:
            self._adv_changed(key)
        return True

    def _adv_changed(self, key: str) -> None:
        if key in ("smooth_px", "x_pitch"):
            # the lines and gaps are found again with it: the profiles now, and (a set kept) the proposal and refinement
            self.lines_fit = None
            self.fit = None
            self.lines_count_words, self.lines_count_ok, self.lines_warn = "", True, []
            self._lines_shown()
            if self.structure == "lines":
                self._profile_again()
        if self.structure == "lines" and self.lines_set is not None:
            self.act_refine()

    def _adv_shown(self) -> None:
        """The fields hold the values in use (the default where none was given), the header says them, the hint's slot
        the refusal if there is one."""
        for key, _lab, dflt, _lo, _hi in ADV_FIELDS:
            v = self.adv[key]
            try:
                typing = self.adv_entries[key].focus_get() is self.adv_entries[key]
            except (KeyError, tk.TclError):
                typing = False
            if not typing or self.adv_msg:
                self.adv_vars[key].set(dflt if v is None else "%g" % v)
        try:
            if self.adv_msg:
                self.adv_hint.configure(text=self.adv_msg, style="Error.TLabel")
            else:
                self.adv_hint.configure(text=SMOOTH_HINT, style="Muted.TLabel")
            self.adv_summary.configure(text=self._adv_words())
        except tk.TclError:
            pass

    def _lines_room(self, wide: bool) -> None:
        """W15 round 4: a wide window (the side column of SIDE_WIDE_MIN) says the columns' words on two lines and the
        Advanced values on one, and the room goes to the csv positions plot; a narrower column keeps three and two."""
        if getattr(self, "_room_wide", None) == bool(wide):
            return
        self._room_wide = bool(wide)
        self.cols_label.set_lines(2 if wide else 3)
        self.adv_summary.set_lines(1 if wide else 2)

    def _adv_words(self) -> str:
        """The Advanced header: what differs from the defaults (the opened view has every value), then the x pitch."""
        a = self.adv
        dflt = dict((k, d) for k, _l, d, _lo, _hi in ADV_FIELDS)
        parts = ["%s %s" % (ADV_WORDS[k], "%g" % a[k]) for k in ("min_match", "min_amp", "centre_level")
                 if a[k] is not None and float(a[k]) != float(dflt[k])]
        if a["smooth_px"] is not None:
            parts.append("smoothing %g px" % a["smooth_px"])
        if not parts:
            parts = ["defaults"]
        if a["x_pitch"] is not None:
            parts.append("x pitch %g px (typed)" % a["x_pitch"])
        elif self._pitch_used() is not None:
            parts.append("x pitch %.1f px (found)" % self._pitch_used())
        else:
            parts.append("x pitch found")
        return ", ".join(parts)

    def _adv_tip(self) -> str:
        return ("Advanced (they act at once on the lines kept):\n"
                "Least match: a line matching its mean line less is not found (0 to 0.99; 0.5).\n"
                "Least height: nor one lower than this share of its mean line's (0 to 1; 0.3).\n"
                "Centre level: the geometric centre is read at this share of the line's height (0.02 to 0.9; "
                "0.15); the peak top does not move.\n"
                "Smoothing: a Gaussian (0 to 6 px) the lines are found and the columns aligned after, and the match "
                "made on; empty: today's. %s.\n"
                "x pitch by hand: pixels between two gaps (3 to half the x profile); empty: found.\n"
                "In use: %s" % (SMOOTH_HINT, self._adv_words()))

    def _adv_from_model(self, m: Dict[str, Any]) -> None:
        """The values the kept (or just made) set was made with, shown in the row."""
        args = m.get("args") or {}
        dflt = dict((k, d) for k, _l, d, _lo, _hi in ADV_FIELDS)
        for k in ("min_match", "min_amp", "centre_level"):
            v = args.get(k)
            if v is not None:
                self.adv[k] = None if abs(float(v) - float(dflt[k])) < 1e-12 else float(v)
        sm = args.get("smooth_px")
        if sm is not None:
            self.adv["smooth_px"] = float(sm) if float(sm) > 0 else None
        # the pitch typed by hand, as the store kept it (LINES_ARGS "x_pitch"; None: the pitch was found)
        self.adv["x_pitch"] = None if m.get("x_pitch") is None else float(m["x_pitch"])
        self._adv_shown()

    def _pitch_used(self) -> Optional[float]:
        """The x pitch in use: the typed one, else the pitch of the gaps found on the site on screen."""
        if self.adv["x_pitch"] is not None:
            return float(self.adv["x_pitch"])
        L = (self.data or {}).get("lines")
        if L is not None and L["peaks_x"].found:
            return float(L["peaks_x"].pitch_px)
        return None

    def _columns_words(self) -> str:
        """The columns' words of the lines on screen: of the proposal just made, else of the set kept (one sentence when
        every site says the same, else a site each)."""
        fit, per = self.lines_fit, []
        if fit is not None and getattr(fit, "columns", None):
            per = [(int(sf.site), str(c.words), bool(c.used), float(c.largest)) for sf, c in zip(fit.sites, fit.columns)
                   if c is not None]
        elif self.lines_set is not None and self.lines_set.get("columns"):
            import numpy as np
            for s, c in sorted(self.lines_set["columns"].items(), key=lambda kv: int(kv[0])):
                off = np.abs(np.asarray(c["offsets"], dtype=np.float64))
                per.append((int(s), str(c["words"]), bool(c["used"]), float(np.nanmax(off)) if np.isfinite(off).any()
                            else 0.0))
        if not per:
            return ""
        if len(per) == 1 or len(set(w for _s, w, _u, _l in per)) == 1:
            return per[0][1]
        if not any(u for _s, _w, u, _l in per):
            return "Columns line up on %d sites (largest offset %.1f px)." % (len(per), max(l for _s, _w, _u, l in per))
        return "; ".join("site %d: %s" % (s, w.rstrip(".")) for s, w, _u, _l in per) + "."

    def _warn_words(self) -> str:
        """What the counts that do not hold say: each site's sentence, once when the sites say the same."""
        import re
        bodies = []
        for w in self.lines_warn:
            b = re.sub(r"^site \d+: ", "", str(w)).strip()
            # the sentence has two lines in a wide window (round 4) and builder-ml's words grew by "rows without a line are
            # placed by the grid" (round 6): its asides ("one too few", the rule of the run that is used) and "the comb is
            # laid as it is" go in every window; the numbers and what happens to the rows stay
            b = re.sub(r"\s*\([^()]*\)", "", b)
            b = re.sub(r"the ([xy]) profile of the ROI shows", r"the ROI's \1 profile shows", b)
            b = b.replace("the comb is laid as it is, ", "")
            if b not in bodies:
                bodies.append(b)
        return bodies[0] if len(bodies) == 1 else " ".join(str(w) for w in self.lines_warn)

    def _lines_open(self) -> None:
        if self.did is None or self.ca is None or self.book is None:
            return
        sites = list(self.book["sites"].get(self.ca, []))
        self._submit(pj.lines_book_job, self.app.ws, int(self.did), self.ca, self.channel, sites, None,
                     name="The ROIs, direction and lines the csv keeps", view="lines_book", on_done=self._lines_opened,
                     on_error=lambda e, t: self._failed("lines", e))

    def _lines_opened(self, d: Dict[str, Any]) -> None:
        if d["dataset_id"] != self.did or d["carearea"] != self.ca:
            return
        rec = d["rois"]
        self.roi_record = rec
        self.roi_x, self.roi_y = (rec.roi_x, rec.roi_y) if rec is not None else (None, None)
        self.roi_proposal = d["proposal"]
        # W15: what you left out, kept with the ROIs. W15 round 6: the start and the count are the page's until the store keeps
        # them (builder-data): they stay while the csv and care area stay, and go with the ROIs, the polarity, the csv.
        self.say = pj.say_merged(d.get("say"), self.say)
        self.direction = d["direction"]
        self.check_choices = list(d["features"])
        keep = self.direction.check if self.direction is not None else ""
        self.check = keep if keep in self.check_choices else (self.check_choices[0] if self.check_choices else None)
        self.lines_rc = d["rc"]
        stored = d["stored"]
        if stored is not None:
            self.lines_set = stored
            self.point = stored["point"] if stored["point"] in pj.POINTS else "peak"
            self.strip_half = max(pj.STRIP_MIN, min(pj.STRIP_MAX, int(round(stored["strip_half"]))))
            self._adv_from_model(stored)
        self._lines_ready = True
        if (self.did, self.ca) not in self._struct_by:
            self.structure = "lines" if (rec is not None or self.direction is not None or stored is not None) else "grid"
        self._apply_structure()
        if self.lines_set is not None and self.structure == "lines":
            self._update_marks()

    # ===================================================================================== ROIs
    def _clip_roi(self, box: Sequence[float]) -> Optional[tuple]:
        w, h = self.data["size"] if self.data else (10 ** 6, 10 ** 6)
        l, t, r, b = (int(round(float(v))) for v in box)
        l, r = max(0, min(l, r)), min(int(w), max(l, r))
        t, b = max(0, min(t, b)), min(int(h), max(t, b))
        if r - l < MIN_ROI or b - t < MIN_ROI:
            return None
        return (l, t, r, b)

    def act_draw_lines_roi(self, which: str) -> bool:
        if self.structure != "lines" or which not in ("x", "y"):
            return False
        self.roi_target = which
        self.img.set_mode("roi")
        self.message = "Draw the ROI of the %s projection on the image (a drag)." % which
        self._say()
        return True

    def act_set_lines_roi(self, which: str, box: Optional[Sequence[float]]) -> bool:
        """The ROI of projection `which` ('x' or 'y') as (left, top, right, bottom) image pixels; None: the whole image.
        Kept at once for the csv and care area (`set_rois`), before any refinement is stored."""
        if self.structure != "lines" or which not in ("x", "y") or self.did is None:
            return False
        roi = None
        if box is not None:
            roi = self._clip_roi(box)
            if roi is None:
                self.img.set_roi_box(None)
                self.message = "A ROI is at least %d pixels each way and inside the image." % MIN_ROI
                self._say()
                return False
        self.img.set_roi_box(None)
        if which == "x":
            self.roi_x = roi
        else:
            self.roi_y = roi
        self.roi_target = None
        self.roi_proposal = None
        self.message = ""
        self._lines_roi_changed()
        return True

    def _lines_roi_changed(self) -> None:
        self.say, self.found_pending = pj.empty_say(), None     # other ROIs: the store drops the say, other lines are found
        self.lines_fit = None
        self.fit = None
        self.lines_count_words, self.lines_count_ok, self.lines_warn = "", True, []
        self._boxes_shown()
        self._lines_shown()
        self._profile_again()
        size = self.data["size"] if self.data else None
        if size is None:
            return
        self._submit(pj.rois_set_job, self.app.ws, int(self.did), self.ca, self.roi_x, self.roi_y, size,
                     name="Keeping the ROIs", view="rois", on_done=self._rois_kept,
                     on_error=lambda e, t: self._failed("rois", e))

    def _rois_kept(self, rec: Any) -> None:
        self.roi_record = rec
        self.roi_note = "" if rec is None else str(rec.words)
        self._lines_shown()
        self._ask_stale()

    def _ask_stale(self) -> None:
        """What the changed ROIs (or any other change) made stale: the refined points' own words."""
        if self.did is None or self.ca is None:
            return
        self._submit(pj.lines_stale_job, self.app.ws, int(self.did), self.ca, self.channel, name="What went stale",
                     view="lines_stale", on_done=self._stale_said)

    def _stale_said(self, words: str) -> None:
        if self.lines_set is not None:
            self.lines_set["stale"] = words
        self._lines_set_shown()

    def act_use_proposed_rois(self) -> bool:
        """Use the ROIs another csv keeps (the proposal of `propose_rois`): kept for this csv and care area now."""
        prop = self.roi_proposal
        if prop is None or not prop.proposed or self.did is None:
            return False
        size = self.data["size"] if self.data else None
        self._submit(pj.rois_take_job, self.app.ws, int(self.did), self.ca, size, name="Taking the proposed ROIs",
                     view="rois", on_done=self._rois_taken, on_error=lambda e, t: self._failed("rois", e))
        return True

    def _rois_taken(self, rec: Any) -> None:
        self.roi_record, self.roi_proposal = rec, None
        self.roi_x, self.roi_y = rec.roi_x, rec.roi_y
        self.roi_note = str(rec.words)
        self.say, self.found_pending = pj.clean_say(rec.say()), None
        self.lines_fit = None
        self.fit = None
        self._boxes_shown()
        self._lines_shown()
        self._profile_again()
        self._ask_stale()

    def act_ignore_proposed_rois(self) -> bool:
        if self.roi_proposal is None or not self.roi_proposal.proposed:
            return False
        self.roi_ignored = True
        self._lines_shown()
        return True

    def act_copy_rois(self, names: Optional[Sequence[str]] = None) -> bool:
        """"Use for other csv...": the dialog of the project's csv with this care area; with `names` (tests, and the
        dialog's OK) the ROIs go to those csv now (`copy_rois`)."""
        if self.structure != "lines" or self.did is None or self.ca is None:
            return False
        if self.roi_record is None:
            self.copy_words = "Draw or take the ROIs first: this csv keeps none."
            self._lines_shown()
            return False
        if names is None:
            self._submit(pj.csv_for_rois_job, self.app.ws, int(self.did), self.ca, name="The csv with this care area",
                         view="rois_csv", on_done=self._copy_dialog, on_error=lambda e, t: self._failed("rois", e))
            return True
        if not list(names):
            return False
        self._submit(pj.rois_copy_job, self.app.ws, int(self.did), self.ca, list(names), name="Copying the ROIs",
                     view="rois_copy", on_done=self._rois_copied, on_error=lambda e, t: self._copy_failed(e))
        return True

    def _copy_dialog(self, csvs: Sequence[Tuple[int, str]]) -> None:
        if self.copy_dialog is not None and self.copy_dialog.alive():
            return
        if not csvs:
            self.copy_words = "No other csv of the project has care area %s." % (self.ca or "(none)")
            self._lines_shown()
            return
        from semlab.ui.widgets.roicopy import RoiCopyDialog
        self.copy_dialog = RoiCopyDialog(self.app, csvs, lambda names: self.act_copy_rois(names=names),
                                         source=self.csv_name)

    def _rois_copied(self, recs: Sequence[Any]) -> None:
        from semlab.ui.project import csv_label
        names = [csv_label(r.dataset_id) for r in recs]
        extra = " ".join(r.words for r in recs if "images of csv" in r.words)
        self.copy_words = ("The ROIs went to %s." % ", ".join(names) if names else "No other csv took them.") + (
            " " + extra if extra else "")
        self._lines_shown()

    def _copy_failed(self, exc: Any) -> None:
        self.copy_words = "Not copied: %s" % exc
        self._lines_shown()

    def _boxes_shown(self) -> None:
        if self.structure == "lines":
            boxes = []
            if self.roi_x is not None:
                boxes.append(("ROI x", self.roi_x, ROI_X_COLOR, False))
            if self.roi_y is not None:
                boxes.append(("ROI y", self.roi_y, ROI_Y_COLOR, True))
            self.img.set_roi_box(None)
            self.img.set_boxes(boxes)
        else:
            self.img.set_boxes([])
            self.img.set_roi_box(self.roi)

    # ===================================================================================== polarity and profiles
    def act_set_lines_polarity(self, axis: str, value: str) -> bool:
        if value not in ("bright", "dark") or axis not in ("x", "y"):
            return False
        if axis == "x":
            self.pol_x = value
            self.polx_seg.set(value)
        else:
            self.pol_y = value
            self.poly_seg.set(value)
        if not pj.say_is_empty(self.say) and self.did is not None:
            # the say was about the lines and gaps of the other polarity (`clear_say`)
            self._submit(pj.say_clear_job, self.app.ws, int(self.did), self.ca, name="Dropping what you left out",
                         view="say", on_done=lambda ok: None)
        self.say, self.found_pending = pj.empty_say(), None
        self.lines_fit = None
        self.fit = None
        self.lines_count_words, self.lines_count_ok, self.lines_warn = "", True, []
        self._lines_shown()
        self._found_shown()
        if self.structure == "lines":
            self._profile_again()
        return True

    def _lines_profile_again(self) -> None:
        d = self.data
        if d is None:
            return
        self._busy("profile", "Profiles")
        self._submit(pj.lines_profile_job, d["arr"], self.roi_x, self.roi_y, self.pol_x, self.pol_y,
                     self.adv["x_pitch"], self.adv["smooth_px"], name="The profiles of the lines", view="lines_profile", on_done=self._lines_profile_done,
                     on_error=lambda e, t: self._failed("profile", e))

    def _lines_profile_done(self, r: Dict[str, Any]) -> None:
        self._idle("profile")
        if self.data is None:
            return
        self.data["lines"] = r
        if self.structure == "lines" and self._lines_read_current():
            self._lines_profiles_shown()

    def _lines_profiles_shown(self) -> None:
        d = self.data
        L = d["lines"]
        px, lp, prof = L["peaks_x"], L["lines"], L["x_profile"]
        self._profile_marks(redraw=False)       # the new site's marks first: the profiles draw next
        self.xprof.set_profile(prof.x, prof.x_start, px.centres.tolist() if px.found else [], L["pol_x"] == "dark")
        if L["y"] is not None:
            self.yprof.set_profile(L["y"], L["y_start"], lp.centres.tolist() if lp.found else [], L["pol_y"] == "dark")
            if not lp.found:
                self.yprof.set_note("No lines")
        else:
            self.yprof.clear_profile("No lines")
        if not px.found:
            self.xprof.set_note("No gaps")
        self._lines_ticks()
        self.message = ""
        self._say()

    def _lines_ticks(self) -> None:
        """The comb's teeth of the site on screen, as ticks on the two profiles (red where no line or gap is under one)."""
        fit, site = self.lines_fit, self.site
        self._found_shown()                 # W15: the lines and gaps found, by status, on the image and both projections
        if fit is None or site is None or self.data is None or self.data.get("lines") is None:
            self.yprof.set_ticks([])
            self.xprof.set_ticks([])
            return
        for sf, cb in zip(fit.sites, fit.combs):
            if int(sf.site) != int(site) or cb is None:
                continue
            cy, cx = cb
            lp, px = self.data["lines"]["lines"], self.data["lines"]["peaks_x"]
            pitch_y = float(lp.pitch_px) if lp is not None and lp.found else 0.0
            pitch_x = float(px.pitch_px) if px.found else 0.0
            offy = [not (abs(v) <= 0.2 * pitch_y) if v == v else True for v in cy.distance_px.tolist()]
            offx = [not (abs(v) <= 0.2 * pitch_x) if v == v else True for v in cx.distance_px.tolist()]
            self.yprof.set_ticks(cy.tick_px.tolist(), offy)
            self.xprof.set_ticks(cx.tick_px.tolist(), offx)
            return

    def _check_tip(self) -> str:
        """The tip of the "Direction by" picker (W15 round 6: it was "Check" and said nothing to the owner)."""
        d = self.direction
        score = ""
        if d is not None and d.by == "score":
            score = " " + pj.direction_how(d)
        return ("Direction by: the csv feature whose values tell which way the csv's axes run against the image. The "
                "program scores each way (csv y up or down the picture, csv x right or left) against this feature, "
                "which follows the lines' brightness, and takes the way that scores best: it picks the feature itself, "
                "change it only when the sentence beside says it cannot tell. The way can also be set by hand under it "
                "(Same / Opposite).%s" % score)

    def _few_lines_words(self) -> str:
        """W15 round 6: with fewer lines (gaps) found than the csv has rows (columns) say which control holds (builder-ml's
        finding: an arrow is relative to each site's own proposal, the start holds on every site). One short line: it stands
        under the columns' words (their second line is free), in the pane the controls are in."""
        f = self._found_site()
        if f is None:
            return ""
        few = [noun for noun, part in (("lines", f["lines"]), ("gaps", f["gaps"])) if part["n_found"] < part["n_asked"]]
        if not few:
            return ""
        places = max(int(f["lines"]["places"]), int(f["gaps"]["places"]))
        if places > 1:      # the comb fits at more than one place (`AxisReading.places`): the start is the cure
            return "%d places fit: set start (holds on every site), an arrow is per site." % places
        return "Fewer %s found: start holds on every site, an arrow is per site." % " and ".join(few)

    def _lines_sentences(self) -> List[str]:
        out = []
        if self.choice_stale:
            out.append(self.choice_stale)           # W15: what is stored was made under another choice: fit again
        if self.choice_gone():
            out.append(self.choice_gone())
        if self.message:
            out.append(self.message)
        d = self.data
        if d is not None and d.get("lines") is not None:
            out.append(d["lines"]["words"])
        elif d is not None:
            out.append("Reading the profiles of the lines...")
        return out

    # ===================================================================================== propose (levels 1 and 2)
    def act_set_check(self, name: str) -> bool:
        if name not in self.check_choices:
            return False
        self.check = name
        self.lcheck_var.set(name)
        d = self.direction
        if d is not None and d.by in ("score", "cannot tell") and self.did is not None:
            # the score was against another feature: decided again (the user's and the spacings' stand)
            self._submit(pj.direction_clear_job, self.app.ws, int(self.did), self.ca, name="Clearing the direction",
                         view="direction", on_done=lambda ok: None)
            self.direction = None
            self.how_note = "Check feature changed: Propose lines decides the direction again."
        self._lines_shown()
        return True

    def act_propose_lines(self, then: Any = None, adopt: bool = True, say_change: bool = False) -> bool:
        """`propose_lines` (a process job) for every site of the care area: the csv's grid on the image's gaps and
        lines as a rigid comb, the direction (the one kept, else decided), a placement and each site's own offset. More
        lines or gaps found than the csv asks is no refusal (W15): the comb lies on the best run and the user's say (the
        lines left out, the shift) is part of the request. `say_change`: made again after a click or a shift (what is
        drawn stays until the new fit comes; no undo step)."""
        if self.structure != "lines" or self.data is None or self.book is None or self.did is None:
            self.fit_words.configure(text="Pick the structure Lines between bars and open a site first.")
            return False
        d = self.data
        sites = [int(self.site)] + [int(s) for s in self.book["sites"].get(self.ca, []) if int(s) != int(self.site)]
        signs = self.direction.signs() if self.direction is not None else (None, None)
        self._busy("fit", "Proposing lines on %d sites" % len(sites))
        self._t_fit = __import__("time").perf_counter()
        self.found_pending = None
        if not say_change:
            self.lines_fit = None

        def built(job: Any) -> None:
            from semlab.ml.fswlines import propose_lines
            self._submit_process(propose_lines, job, name="Proposing the lines", view="fit",
                                 on_done=lambda f: self._lines_proposed(f, then, adopt, signs, say_change),
                                 on_error=lambda e, t: self._failed("fit", e))
        self._submit(pj.lines_build_job, self.app.ws, int(self.did), self.ca, sites, self.channel, self.crop, d["size"],
                     self.roi_x, self.roi_y, self.pol_x, self.pol_y, signs, self.check, self._pixel_sizes(),
                     self.adv["x_pitch"], self.adv["smooth_px"], dict(self.say), name="Reading the sites' images",
                     view="fit_build", on_done=built,
                     on_error=lambda e, t: self._failed("fit", e), on_progress=lambda f, m: self._progress(f))
        return True

    def _lines_proposed(self, fit: Any, then: Any, adopt: bool, signs: Sequence[Optional[float]],
                        say_change: bool = False) -> None:
        self._idle("fit")
        self.timing["fit_s"] = __import__("time").perf_counter() - self._t_fit
        self.lines_fit = fit
        text, ok, warn = pj.counts_words(fit)
        self.lines_count_words, self.lines_count_ok, self.lines_warn = text, ok, warn
        if fit.placement is None:
            # no site could be fitted: said, and nothing is taken from it (no placement, no offsets, no direction)
            self.fit = None
            self.found_pending = None
            self.fit_words.configure(text=" ".join(warn) if warn else text)
            self._lines_shown()
            self._lines_ticks()
            self._say()
            return
        if not ok:
            # fewer lines or gaps found than the csv asks (W15): said; the user goes on with "Use anyway", a row without a
            # line stays "not found" and none is guessed. Nothing is taken until then.
            self.fit = None
            self.found_pending = (fit, then, adopt, signs, say_change)
            self.fit_words.configure(text=" ".join(warn) if warn else text)
            self._lines_shown()
            self._lines_ticks()
            self._say()
            return
        self.found_pending = None
        self._lines_adopt(fit, then, adopt, signs, say_change)

    def _lines_adopt(self, fit: Any, then: Any, adopt: bool, signs: Sequence[Optional[float]],
                     say_change: bool = False) -> None:
        """The fit is taken: the direction, the sites listed, the placement on screen (`adopt`)."""
        if fit.direction is not None and not (signs[0] is not None and signs[1] is not None):
            self.direction = _Dir(fit.direction)
        if not (signs[0] is not None and signs[1] is not None):
            self._submit(pj.direction_store_job, self.app.ws, int(self.did), self.ca, fit.direction,
                         "semlab.ml.fswlines 1", name="Keeping the direction", view="direction",
                         on_done=self._direction_kept, on_error=lambda e, t: self._failed("direction", e))
        self.fit = _FitView(fit)
        t = self.sites_tree
        t.delete(*t.get_children())
        shown = []
        for f in sorted(fit.sites, key=lambda x: int(x.site)):
            vals = ("%+.1f, %+.1f" % f.offset if f.offset[0] == f.offset[0] else "-",
                    "%d/%d" % (f.rows_on, f.n_rows), "%d/%d" % (f.cols_on, f.n_cols),
                    "%.1f" % f.rms_px if f.rms_px == f.rms_px else "-", "well" if f.ok else "off")
            t.insert("", "end", iid=str(f.site), text=str(f.site), values=vals, tags=() if f.ok else ("off",))
            shown.append((str(f.site), vals))
        hscroll.reset(t)
        hscroll.fit_items(t, shown, grow="sits")
        self.fit_words.configure(text=" ".join(fit.words[-2:]))
        if adopt:
            if not say_change:
                self._push()
            self.work, self.work_by = fit.placement, "lines"
            self.turn, self.flip = float(fit.rotation), str(fit.flip)
            self.turn_by_hand = True
            self.pin = None
            self.offsets = {int(f.site): (float(f.offset[0]), float(f.offset[1])) for f in fit.sites
                            if f.offset[0] == f.offset[0]}
            self.flip_result = None
            self._flip_shown()
        self._lines_shown()
        self._lines_ticks()
        self._say()
        self._update_marks()
        if then is not None:
            then()


    def _direction_kept(self, rec: Any) -> None:
        self.direction = rec
        self._lines_shown()

    def act_set_direction(self, y: Optional[str] = None, x: Optional[str] = None) -> bool:
        """The user's choice of which way the csv's axes run (stored as the user's; every site follows): y and x are
        'same' (the csv's y grows up the picture, its x to the right) or 'opposite'. The lines are proposed again."""
        if self.structure != "lines" or self.did is None:
            return False
        cur = self.direction
        sy, sx = (cur.sign_y, cur.sign_x) if cur is not None else (-1.0, 1.0)
        dy, dx = (cur.decided_y, cur.decided_x) if cur is not None else (False, False)
        if y in ("same", "opposite"):
            sy, dy = (-1.0 if y == "same" else 1.0), True
        if x in ("same", "opposite"):
            sx, dx = (1.0 if x == "same" else -1.0), True
        if not (dy or dx):
            return False
        words = "Your choice: csv y %s, csv x %s." % (pj.way_text("y", sy) if dy else "(not told)",
                                                      pj.way_text("x", sx) if dx else "(not told)")
        rec = {"sign_y": sy, "sign_x": sx, "decided_y": dy, "decided_x": dx, "by": "user", "check": self.check or "",
               "words": words, "scores": dict(cur.scores) if cur is not None and cur.scores else {}}
        self._submit(pj.direction_store_job, self.app.ws, int(self.did), self.ca, rec, "Images tab",
                     name="Keeping your direction", view="direction", on_done=self._direction_chosen,
                     on_error=lambda e, t: self._failed("direction", e))
        return True

    def _direction_chosen(self, rec: Any) -> None:
        self.direction = rec
        self._lines_shown()
        if rec.decided and self.data is not None:
            self.act_propose_lines()

    # ===================================================================================== refine (level 3)
    def _lines_refine(self) -> bool:
        if self.fit is None or not getattr(self.fit, "lines", False):
            return self.act_propose_lines(then=self._lines_refine_now, adopt=False)
        self._lines_refine_now()
        return True

    def _lines_refine_now(self) -> None:
        grids = {int(f.site): f.grid_px for f in self.fit.sites if f.offset[0] == f.offset[0]}
        if not grids:
            self.refine_words.configure(text="No site has lines to refine: %s" % self.fit.words)
            return
        d = self.data
        pitch = self._pitch()
        info = {"strip_half": float(self.strip_half), "point": self.point, "centre_by": "mean",
                "min_match": self.adv["min_match"], "min_amp": self.adv["min_amp"],
                "centre_level": self.adv["centre_level"], "smooth_px": self.adv["smooth_px"],
                # what the placing ran with, handed to the refinement so the kept points' fingerprint has it (W11)
                "polarity_x": self.pol_x, "polarity_y": self.pol_y, "x_pitch": self.adv["x_pitch"]}
        self._busy("refine", "Refining %d sites" % len(grids))
        self._t_ref = __import__("time").perf_counter()

        def built(job: Any) -> None:
            from semlab.ml.refine import refine_positions
            self._submit_process(refine_positions, job, name="Refining the lines", view="refine",
                                 on_done=self._lines_refined, on_error=lambda e, t: self._failed("refine", e))
        # W15 round 6: a position placed by the grid (no line or gap measured there) is not read: kept at its place, found False
        meas = {}
        for sf, m in zip(getattr(self.lines_fit, "sites", []), getattr(self.lines_fit, "measured", None) or []):
            if m is not None and not all(bool(v) for v in m):
                meas[int(sf.site)] = m
        self._submit(pj.refine_build_job, self.app.ws, int(self.did), self.ca, self.channel, self.crop, self.stored,
                     d["size"], dict(self.offsets), grids, pitch, "bright", None, info, meas,
                     name="Reading the sites for the refinement", view="refine_build", on_done=built,
                     on_error=lambda e, t: self._failed("refine", e), on_progress=lambda f, m: self._progress(f))

    def _lines_refined(self, rr: Any) -> None:
        self._idle("refine")
        self.timing["refine_s"] = __import__("time").perf_counter() - self._t_ref
        self.refined_raw = rr
        model = pj.lines_model_from_result(rr, self.lines_rc)
        fit = self.lines_fit
        self.adv_pitch_used = self._pitch_used()
        model["x_pitch"] = self.adv["x_pitch"]       # the store keeps the pitch given by hand (None: found)
        if fit is not None and getattr(fit, "columns", None):
            model["columns"] = dict((int(sf.site), {"offsets": [float(v) for v in c.offsets], "used": bool(c.used),
                                                    "words": str(c.words)})
                                    for sf, c in zip(fit.sites, fit.columns) if c is not None)
        self.lines_set = model
        self._adv_from_model(model)
        self.point = model["point"]
        self.refined = pj.refined_at(rr, model, self.point, self._matrix())
        self.refined_stored = False
        self.taken_in = {}
        self._lines_set_shown()
        cols = list(getattr(fit, "columns", None) or []) if fit is not None else []
        csites = [int(f.site) for f in fit.sites] if fit is not None else []
        self._submit(pj.store_refined_job, self.app.ws, int(self.did), self.ca, rr, self.channel, dict(self.offsets),
                     cols, csites, model["x_pitch"],
                     {"smooth_px": self.adv["smooth_px"], "polarity_x": self.pol_x, "polarity_y": self.pol_y,
                      "x_pitch": self.adv["x_pitch"]}, name="Keeping the refined points", view="store_refined",
                     on_done=self._refined_kept, on_error=lambda e, t: self._failed("refine", e))
        self._update_marks()

    def _matrix(self) -> Any:
        import numpy as np
        p = self.stored if self.stored is not None else self.work
        return None if p is None else np.asarray(p.matrix(), dtype=np.float64)

    def _lines_kept(self, rp: Any) -> None:
        """The refined points of the lines kind are kept (`set_refined`): a point chosen meanwhile is kept too."""
        if self.lines_set is None:
            return
        self.lines_set["stored"] = True
        self.lines_set["stale"] = str(rp.stale or "")
        if self._point_pending or rp.point != self.point:
            self._point_pending = False
            self._submit_point()
        self._lines_set_shown()

    # ===================================================================================== the point in use
    def act_set_point(self, point: str) -> bool:
        """Best point: 'peak' (the line's peak top) or 'centre' (its geometric centre). No job runs: both points were
        found by one refinement and kept; the workspace's point in use is switched, and what read the other one
        goes stale (said in Position features)."""
        if point not in pj.POINTS:
            return False
        changed = point != self.point
        self.point = point
        if changed:
            self.point_chosen = True         # D-61: from now on the words say "(chosen by you)"
        self.point_seg.set(point)
        if self.lines_set is None:
            self._lines_shown()
            return True
        self.lines_set["point"] = point
        if self.refined_raw is not None:
            self.refined = pj.refined_at(self.refined_raw, self.lines_set, point, self._matrix())
        self.line_view.set_point(point)
        self._lines_set_shown()
        self._update_marks()
        self._profile_marks()
        if changed:
            if self.lines_set.get("stored"):
                self._submit_point()
            else:
                self._point_pending = True
        return True

    def _submit_point(self) -> None:
        self._submit(pj.refined_point_job, self.app.ws, int(self.did), self.ca, self.point, self.channel,
                     name="Switching the best point", view="point", on_done=self._point_done,
                     on_error=lambda e, t: self._failed("point", e))

    def _point_done(self, d: Dict[str, Any]) -> None:
        self.point_note = str(d.get("features_stale") or "")
        if self.lines_set is not None:
            self.lines_set["stale"] = str(d.get("stale") or "")
        self._lines_set_shown()
        self.tab.placement_changed()
        self._ask_proof()

    def act_set_compare(self, on: bool) -> bool:
        self.compare = bool(on)
        self.compare_var.set(self.compare)
        self._update_marks()
        return True

    def act_set_strip(self, value: Any) -> bool:
        """The strip's half width in pixels (1 to 12); a change refines again."""
        try:
            v = int(round(float(str(value).replace(",", "."))))
        except (TypeError, ValueError):
            self.strip_var.set(str(self.strip_half))
            return False
        v = max(pj.STRIP_MIN, min(pj.STRIP_MAX, v))
        self.strip_var.set(str(v))
        if v == self.strip_half:
            return True
        self.strip_half = v
        if self.structure == "lines" and self.refined_raw is not None or (
                self.structure == "lines" and self.lines_set is not None):
            return self.act_refine()
        return True

    # ===================================================================================== what is shown
    def _lines_grid(self, site: int) -> Any:
        fit = self.lines_fit
        if self.structure != "lines" or fit is None:
            return None
        for f in fit.sites:
            if int(f.site) == int(site):
                return f.grid_px
        return None

    def _lines_layers(self, site: int, px: Any) -> List[Dict[str, Any]]:
        """The markers of the site on the image under Lines: the csv's positions (amber rings), the point in use (peak top:
        blue dots, geometric centre: orange squares; a line to the csv's own), the other point always (D-61: the same
        shape in its own colour, fainter and smaller; with Compare in full colour with a white line to the point in use),
        and a red cross where a line was not found (it stays at level 2)."""
        import numpy as np
        m = self.lines_set["sites"][int(site)]
        point = self.point
        other = "centre" if point == "peak" else "peak"
        found = np.asarray(m["found"], dtype=bool)
        use = np.asarray(m[point], dtype=np.float64)
        oth = np.asarray(m[other], dtype=np.float64)
        style = {"peak": ("dot", PEAK_RGB), "centre": ("square", CENTRE_RGB)}
        layers = [{"name": "csv", "px": px, "rgb": CSV_RGB, "style": "ring", "r": 4.5, "hit": False}]
        rgb = np.where(found[:, None], np.array(style[point][1], dtype=np.uint8), np.array(LOST_RGB, dtype=np.uint8))
        layers.append({"name": "refined", "px": use, "rgb": rgb.astype(np.uint8), "style": style[point][0], "r": 3.0,
                       "to": px if len(px) == len(use) else None, "line": "#ffd43b"})
        if self.compare:
            layers.append({"name": "other point", "px": np.where(found[:, None], oth, np.nan),
                           "rgb": style[other][1], "style": style[other][0], "r": 3.0,
                           "to": np.where(found[:, None], use, np.nan), "line": "#ffffff", "hit": False})
        else:
            # D-61: the other point is always there, fainter and smaller, so the two can be compared by eye
            layers.append({"name": "other point", "px": np.where(found[:, None], oth, np.nan),
                           "rgb": ps.faint(style[other][1], 0.35), "style": style[other][0], "r": 2.2, "hit": False})
        layers.append({"name": "not found", "px": use[~found], "rgb": LOST_RGB, "style": "cross", "r": 5.0,
                       "hit": False})
        return layers

    def _lines_tip(self, i: int) -> List[str]:
        m = (self.lines_set or {}).get("sites", {}).get(self.site) if self.structure == "lines" else None
        if m is None or not 0 <= i < len(m["found"]):
            return []
        pk, ce = m["peak"][i], m["centre"][i]
        out = ["peak top y %.1f, centre y %.1f (centre - peak %+.1f px); kind %d" % (
            float(pk[1]), float(ce[1]), float(ce[1] - pk[1]), int(m["kind"][i]))]
        if not m["found"][i]:
            out.append("not found: it stays at level 2")
        return out

    def _lines_set_shown(self) -> None:
        """The mean line, the sentence and the list of the lines set on screen."""
        m = self.lines_set
        if m is None:
            return
        self.line_view.set_lines(m["mean_lines"], self.point)
        n_all = sum(len(s["found"]) for s in m["sites"].values())
        n_lost = sum(int((~s["found"]).sum()) for s in m["sites"].values())
        words = m["sentence"]
        if m.get("stale"):
            words = "Stale: %s. %s" % (m["stale"], words)
        self.refine_words.configure(text=words)
        self._line_tip_text = "\n".join([ml["words"] for ml in m["mean_lines"]] +
                                        ["Strip half width %g px; %d lines, %d not found." % (m["strip_half"], n_all,
                                                                                               n_lost)])
        note = ps.best_words(self.point, self._point_is_chosen())
        if self.point_note:
            note += "; features at the positions: stale (%s)" % self.point_note
        self.best_label.configure(text=note)
        self.point_seg.set(self.point)
        self._profile_marks()
        self.strip_var.set(str(int(round(m["strip_half"]))))
        self._fill_lines_list()
        self._enable()

    def _point_is_chosen(self) -> bool:
        """The point in use is the user's: switched in this window, or a centre kept from before (the default is the peak)."""
        return bool(self.point_chosen or self.point != "peak")

    def _profile_marks(self, redraw: bool = True) -> None:
        """D-61: the lines of the site on screen marked on both profiles (the point in use, the other point, the lines not
        found), from the lines set; cleared when the site has none."""
        m = None
        if self.structure == "lines" and self.lines_set is not None and self.site is not None:
            m = self.lines_set["sites"].get(int(self.site))
        try:
            if m is None:
                self.xprof.set_marks(None, redraw=redraw)
                self.yprof.set_marks(None, redraw=redraw)
                return
            self.xprof.set_marks(ps.marker_positions(m, "x", self.point), self.point, redraw=redraw)
            self.yprof.set_marks(ps.marker_positions(m, "y", self.point), self.point, redraw=redraw)
        except tk.TclError:
            pass

    def _lines_results_clear(self) -> None:
        self.lines_set = None
        self.refined_raw = None
        self._list_gen += 1
        self._list_rows = []
        self._profile_marks()
        try:
            self.line_view.clear()
        except tk.TclError:
            pass

    def _lines_shown(self) -> None:
        """Every widget of the Lines page from the state (they are all there from the start, D-55)."""
        try:
            self.polx_seg.set(self.pol_x)
            self.poly_seg.set(self.pol_y)
            for which, roi in (("x", self.roi_x), ("y", self.roi_y)):
                self.roi_label[which].configure(text="whole image" if roi is None else
                                                "%d, %d to %d, %d" % tuple(roi))
            prop = self.roi_proposal
            if prop is not None and prop.proposed and self.roi_record is None and not self.roi_ignored:
                self.prop_words = "Proposed from %s (same image size)" % prop.from_name
            else:
                self.prop_words = ""
            self.copy_label.configure(text=self._lines_note())
            # W15 J2: red only when the user must act (fewer found than asked, not yet accepted by "Use anyway"); more lines
            # than rows is no error and is said in the normal ink
            act = (not self.lines_count_ok) and self.found_pending is not None
            self.counts_label.configure(text=self.lines_count_words.strip(), style="Error.TLabel" if act else "TLabel")
            # the next line: the columns' words, or (a count that does not hold) what the counts say, once, in red
            if self.lines_count_ok:
                few = self._few_lines_words()
                self.cols_label.configure(text=self._columns_words() + (("\n" + few) if few else ""), style="TLabel")
            else:
                self.cols_label.configure(text=self._warn_words(), style="Error.TLabel" if act else "TLabel")
            self._adv_shown()
            d = self.direction
            if d is None:
                self.dir_text = "Direction: not decided yet (Propose lines decides it)"
                self.how_label.configure(text=getattr(self, "how_note", ""))
                self.diry_seg.set(None)
                self.dirx_seg.set(None)
            else:
                self.dir_text = pj.direction_line(d)
                self.how_label.configure(text=pj.direction_how(d))
                self.diry_seg.set(("same" if d.sign_y < 0 else "opposite") if d.decided_y else None)
                self.dirx_seg.set(("same" if d.sign_x > 0 else "opposite") if d.decided_x else None)
            if self.check_choices:
                self.lcheck_cb.configure(values=self.check_choices)
            self.lcheck_var.set(self.check or "")
            self.point_seg.set(self.point)
            if self.structure == "lines" and self.lines_set is None:
                self.best_label.configure(text=ps.best_words(self.point, self._point_is_chosen()))
            self.compare_var.set(self.compare)
            self.strip_var.set(str(int(self.strip_half)))
        except tk.TclError:
            return
        self._enable()

    def _lines_note(self) -> str:
        """The three lines under the ROI rows: what the fit made of the lines and gaps found on the site on screen (W15) when
        there is a fit, else the proposal's, the copy's or the ROIs' words."""
        if self.found_words and self._found_site() is not None:
            return self.found_words
        prop = self.roi_proposal
        note = self.prop_words or self.copy_words or self.roi_note
        if not note and prop is not None and not prop.proposed and prop.state in ("other size", "no image"):
            note = prop.words
        return note

    def _lines_enable(self) -> None:
        lines = self.structure == "lines" and self.data is not None
        st = lambda on: ["!disabled"] if on else ["disabled"]  # noqa: E731
        for which in ("x", "y"):
            self.roi_draw_btn[which].state(st(lines))
            self.roi_clear_btn[which].state(st(lines and (self.roi_x if which == "x" else self.roi_y) is not None))
        prop = self.roi_proposal
        ask = bool(prop is not None and prop.proposed and self.roi_record is None and not self.roi_ignored and lines)
        self.prop_use_btn.state(st(ask))
        self.prop_ignore_btn.state(st(ask))
        self.copy_btn.state(st(lines and self.roi_record is not None))
        self.propose_btn.state(st(lines and "fit" not in self.running and "fit_build" not in self.running))
        self.lcheck_cb.state(["!disabled", "readonly"] if lines else ["disabled"])
        for seg, on in ((self.polx_seg, lines), (self.poly_seg, lines)):
            for v in ("dark", "bright"):
                seg.set_enabled(v, on)
        d = self.direction
        for seg in (self.diry_seg, self.dirx_seg):
            for v in ("same", "opposite"):
                seg.set_enabled(v, lines and d is not None)
        on = self.structure == "lines"
        for v in pj.POINTS:
            self.point_seg.set_enabled(v, on)
        self.compare_cb.state(st(on))
        self.strip_sb.state(st(on))
        self._save_enable(on)
        for e in self.adv_entries.values():
            e.state(st(on))
        self._found_enable()

    # ===================================================================================== the list
    def act_sort_list(self, col: str) -> bool:
        """Sort the list of positions by a column (a second click turns it round)."""
        if self.structure != "lines" or col not in self.LIST_LINES:
            return False
        c, rev = self.list_sort
        self.list_sort = (col, (not rev) if c == col else False)
        self._fill_lines_list()
        return True

    def _fill_lines_list(self) -> None:
        t = self.pos_tree
        self._list_gen += 1
        t.delete(*t.get_children())
        m = self.lines_set
        if m is None:
            self._list_rows = []
            return
        rows = pj.list_rows(m, self.point, self.taken_in)
        col, rev = self.list_sort
        if col:
            key = {"rc": lambda r: (r["site"], r["row"], r["col"]), "kind": lambda r: r["kind"], "x": lambda r: r["x"],
                   "ypk": lambda r: r["ypeak"], "yctr": lambda r: r["ycentre"], "gap": lambda r: r["gap"],
                   "match": lambda r: r["match"], "found": lambda r: (r["found"], r["taken"])}[col]

            def safe(r: Dict[str, Any]) -> Any:
                v = key(r)
                return (1, 0) if isinstance(v, float) and v != v else (0, v)
            rows.sort(key=safe, reverse=bool(rev))
        self._list_rows = rows
        self._list_pos = 0
        self._list_chunk(self._list_gen)

    def _list_chunk(self, gen: int) -> None:
        if gen != self._list_gen:
            return
        t = self.pos_tree
        rows = self._list_rows
        end = min(len(rows), self._list_pos + LIST_CHUNK)
        shown = []
        if self._list_pos == 0:
            hscroll.reset(t)
        for r in rows[self._list_pos:end]:
            found = "yes" if r["found"] else ("taken in" if r["taken"] else "level 2")
            vals = ("%d, %d" % (r["row"], r["col"]), r["kind"], "%.1f" % r["x"], "%.1f" % r["ypeak"],
                    "%.1f" % r["ycentre"], "%+.1f" % r["gap"] if r["gap"] == r["gap"] else "-",
                    "%.2f" % r["match"] if r["match"] == r["match"] else "-", found, "", "")
            t.insert("", "end", iid="%d:%d" % (r["site"], r["index"]), text=str(r["site"]), values=vals,
                     tags=() if r["found"] or r["taken"] else ("bad",))
            shown.append((str(r["site"]), vals))
        hscroll.fit_items(t, shown, keep=True, grow="found")
        self._list_pos = end
        if end < len(rows):
            self.tab.debounce("place_list", 1, lambda: self._list_chunk(gen))

    # ===================================================================================== the test hook
    def lines_state(self) -> Dict[str, Any]:
        m = self.lines_set
        d = self.direction
        prop = self.roi_proposal
        return {
            "structure": self.structure, "ready": self._lines_ready, "roi_x": self.roi_x, "roi_y": self.roi_y,
            "roi_kept": None if self.roi_record is None else {
                "x": self.roi_record.roi_x, "y": self.roi_record.roi_y, "taken_from": self.roi_record.taken_from,
                "words": self.roi_record.words, "size": tuple(self.roi_record.image_size)},
            "proposal": None if prop is None else {"state": prop.state, "from": prop.from_name, "words": prop.words,
                                                   "shown": bool(self.prop_words)},
            "proposal_buttons": [not self.prop_use_btn.instate(["disabled"]),
                                 not self.prop_ignore_btn.instate(["disabled"])],
            "roi_texts": {k: v.whole_text for k, v in self.roi_label.items()}, "roi_target": self.roi_target,
            "boxes": [(b[0], b[1], b[3]) for b in self.img.boxes()], "copy_words": self.copy_label.whole_text,
            "polarity": (self.pol_x, self.pol_y),
            "direction": None if d is None else {"sign_y": d.sign_y, "sign_x": d.sign_x, "decided_y": d.decided_y,
                                                 "decided_x": d.decided_x, "by": d.by, "check": d.check,
                                                 "scores": dict(d.scores or {})},
            "direction_line": self.dir_text, "direction_how": self.how_label.whole_text,
            "direction_buttons": (self.diry_seg.value, self.dirx_seg.value),
            "columns_words": self.cols_label.whole_text, "columns_kept": None if m is None else m.get("columns"),
            "advanced": {"open": self.adv_open, "values": dict(self.adv), "fields": dict(
                (k, v.get()) for k, v in self.adv_vars.items()), "summary": self.adv_summary.whole_text,
                "hint": self.adv_hint.whole_text, "message": self.adv_msg, "pitch_used": self._pitch_used(),
                "shown": [k for k, e in self.adv_entries.items() if e.winfo_ismapped()],
                "args_kept": None if m is None else m.get("args")},
            "check": self.check, "check_choices": list(self.check_choices),
            "counts": self.lines_count_words, "counts_ok": self.lines_count_ok, "counts_shown": self.counts_label.whole_text,
            "counts_red": str(self.counts_label.cget("style")) == "Error.TLabel",
            "cols_red": str(self.cols_label.cget("style")) == "Error.TLabel",
            "fit": None if self.lines_fit is None else {"sites": len(self.lines_fit.sites),
                                                        "counts_ok": bool(self.lines_fit.counts_ok),
                                                        "placed_all": bool(self.lines_fit.placed_all),
                                                        "positioned_all": bool(getattr(self.lines_fit, "positioned_all",
                                                                                       self.lines_fit.placed_all)),
                                                        "basis": getattr(self.lines_fit, "basis", None) is not None},
            "found": self.found_state(),
            "point": self.point, "point_chosen": self._point_is_chosen(),
            "point_words": ps.point_words(self.point, self._point_is_chosen()), "save": self.save_state(),
            "compare": self.compare, "strip_half": self.strip_half,
            "set": None if m is None else {"point": m["point"], "strip_half": m["strip_half"], "kinds": m["kinds"],
                                           "sentence": m["sentence"], "stale": m.get("stale", ""),
                                           "stored": bool(m.get("stored")), "sites": sorted(m["sites"]),
                                           "n": sum(len(s["found"]) for s in m["sites"].values()),
                                           "not_found": sum(int((~s["found"]).sum()) for s in m["sites"].values())},
            "mean_line": self.line_view.page_state(), "best_words": self.best_label.whole_text,
            "point_note": self.point_note, "list_rows": len(self._list_rows), "list_shown": len(self.pos_tree.get_children()),
            "list_sort": self.list_sort, "columns": list(self.pos_tree.cget("displaycolumns")),
            "copy_dialog": None if self.copy_dialog is None or not self.copy_dialog.alive() else
            self.copy_dialog.page_state(),
            "buttons": dict((k, not getattr(self, k).instate(["disabled"])) for k in (
                "propose_btn", "copy_btn", "prop_use_btn", "prop_ignore_btn", "compare_cb", "strip_sb")),
        }
