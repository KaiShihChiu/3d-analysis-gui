"""The positions the Place page stands on (W15-ui-structure-group; the owner saw ROW 0..30 where a feature has 30 rows).

A csv holds features of different physical positions: a site average ("FOV average") sits on a row of its own at the site's
centre. Every read of the positions a placement, a refinement, a proof and the position features stand on is cut to the
positions of ONE structure feature (`site_positions(by_feature=)`), and a row or column that holds one point is left out
(`leave_out_lone=`); the choice is kept per csv and care area (`Workspace.placing_choice`), so every job reads it itself
(`placing_jobs.pos_kw`) and the rows of every read line up.

This mixin of `placing.PlacePage` is the picker "Positions of", the check box "Leave out rows / columns of one point"
and the sentence under the position plot (what was left out, and when what is stored was made under another choice: never
reused silently, the user fits again). The places are the csv plot's cell (no row of the page moves, D-55): the plot keeps
its weight, the two controls and the sentence stand under it.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, Optional

from semlab.ui import placing_jobs as pj
from semlab.ui import theme
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.tooltip import Tooltip


class ChoiceMixin(object):
    # ===================================================================================== state
    def _choice_init(self) -> None:
        self.choice = None              # type: Optional[Dict[str, Any]]    pj.choice_job's: the choice in force
        self.choice_stale = ""          # what is stored was made under another choice (said until it is made again)
        self.lone_n = 0                 # the points it left out (drawn faint)
        self.lone_note = ""             # the data layer's sentence of what the grid read left out (`attrs["lone_note"]`)
        self.choice_labels = {}         # type: Dict[str, str]      picker label -> feature
        self.pos_title = ""             # the position plot's title: "csv positions: 30 rows x 20 cols"

    # ===================================================================================== build
    def _build_choice(self, host: Any) -> None:
        P = theme.px
        row = self.pick_row = ttk.Frame(host)
        row.grid(row=1, column=0, sticky="ew", pady=(P(2), 0))
        ttk.Label(row, text="Positions of").pack(side="left")
        self.feat_var = tk.StringVar(value="")
        self.feat_cb = ttk.Combobox(row, textvariable=self.feat_var, state="readonly", width=16)
        self.feat_cb.pack(side="left", fill="x", expand=True, padx=(P(3), 0))
        self.feat_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_positions_feature(self.feat_var.get()))
        Tooltip(self.feat_cb, lambda e=None: self._feat_tip())
        self.lone_var = tk.BooleanVar(value=True)
        self.lone_cb = ttk.Checkbutton(host, text="Leave out rows / columns of one point", variable=self.lone_var,
                                       command=lambda: self.act_set_lone(self.lone_var.get()))
        self.lone_cb.grid(row=2, column=0, sticky="w")
        Tooltip(self.lone_cb, lambda e=None: self._lone_tip())
        self.lone_label = CutLabel(host, text="", lines=1)
        self.lone_label.grid(row=3, column=0, sticky="ew")

    def _feat_tip(self) -> str:
        ch = self.choice
        if ch is None:
            return "The feature whose positions the placement stands on."
        out = ("The feature whose positions the placement, the refinement, the proof and the position features stand on "
               "(its own rows and columns: 'GLR_FSW_L0  30 x 20' is 30 rows, 20 columns). A site average sits on a row "
               "of its own and is not one of them.")
        if ch["chosen"]:
            out += " The program's choice: %s (the commonest point count)." % ch["chosen"]
        if ch["gone"]:
            out += " The feature kept (%s) is not in the csv: the program's choice stands." % ch["stored"]
        return out

    def _lone_tip(self) -> str:
        out = ("A row (or column) of the grid that holds one point while the others hold every column (a site average "
               "written at the site's centre) is left out, and the rows and columns are numbered on what stays. The "
               "points left out are drawn faint in the plot.")
        if self.lone_note:
            out += " " + self.lone_note
        return out

    # ===================================================================================== read
    def _choice_open(self) -> None:
        """Read the choice in force and whether what is stored was made before it (a job)."""
        if self.did is None or self.ca is None:
            return
        self._submit(pj.choice_job, self.app.ws, int(self.did), self.ca, name="The choice of positions", view="choice",
                     on_done=self._choice_done, on_error=lambda e, t: self._choice_failed(e))

    def _choice_failed(self, exc: Any) -> None:
        self.choice = None
        self.choice_stale = ""
        self._choice_shown()

    def _choice_done(self, d: Dict[str, Any]) -> None:
        if d["dataset_id"] != self.did or d["carearea"] != self.ca:
            return
        self.choice = d
        self.choice_stale = str(d.get("words_stale") or "")
        self._choice_shown()
        self._say()

    def _choice_shown(self) -> None:
        ch = self.choice
        try:
            labels = {} if ch is None else dict((f["label"], f["feature"]) for f in ch["features"])
            self.choice_labels = labels
            self.feat_cb.configure(values=list(labels))
            cur = ""
            if ch is not None:
                cur = next((f["label"] for f in ch["features"] if f["feature"] == ch["feature"]), "")
            self.feat_var.set(cur)
            self.lone_var.set(True if ch is None else bool(ch["lone"]))
            on = ch is not None and self.did is not None
            self.feat_cb.state(["!disabled", "readonly"] if on and ch["features"] else ["disabled"])
            self.lone_cb.state(["!disabled"] if on and ch["features"] else ["disabled"])
            self.lone_label.configure(text=self.choice_text())
        except tk.TclError:
            pass

    def choice_text(self) -> str:
        """The sentence under the position plot: what is stored was made under another choice (fit again), then what the
        grid read left out of the rows and columns."""
        parts = []
        if self.choice_stale:
            parts.append("What is stored was made under another choice: fit again.")
        if self.choice is not None and self.choice["gone"]:
            parts.append("The feature kept (%s) is not in the csv: %s stands." % (self.choice["stored"] or "none",
                                                                                 self.choice["feature"] or "the structure group"))
        if self.lone_n:
            # the data layer's sentence is a tip on the check box (it is two lines long); the plot's has the count
            parts.append("%d point%s left out (faint): rows / columns of one point." % (
                self.lone_n, "" if self.lone_n == 1 else "s"))
        return " ".join(parts)

    # ===================================================================================== act
    def act_set_positions_feature(self, value: Any) -> bool:
        """Another feature's positions: its own rows and columns. Everything read, fitted or refined on the old rows is
        dropped from the screen (the rows differ); what is stored is said to be of another choice."""
        ch = self.choice
        if ch is None or self.did is None or self.ca is None:
            return False
        name = self.choice_labels.get(str(value))
        if name is None and str(value) in [f["feature"] for f in ch["features"]]:
            name = str(value)
        if name is None or name == ch["feature"]:
            return False
        return self._choice_change(name, None)

    def act_set_lone(self, on: Any) -> bool:
        """Leave out the rows and columns of one point (or keep them): the positions are read again."""
        ch = self.choice
        if ch is None or self.did is None or self.ca is None:
            return False
        on = bool(on)
        self.lone_var.set(on)
        if on == ch["lone"]:
            return False
        return self._choice_change(None, on)

    def _choice_change(self, feature: Optional[str], lone: Optional[bool]) -> bool:
        self._submit(pj.set_choice_job, self.app.ws, int(self.did), self.ca, feature, lone,
                     name="Keeping the choice of positions", view="choice", on_done=self._choice_changed,
                     on_error=lambda e, t: self._failed("choice", e))
        return True

    def _choice_changed(self, d: Dict[str, Any]) -> None:
        if d["dataset_id"] != self.did or d["carearea"] != self.ca:
            return
        self.choice = d
        self.choice_stale = str(d.get("words_stale") or "")
        self.lone_note = ""
        self.lone_n = 0
        self._choice_shown()
        # the rows differ: what was read, fitted or refined on the old ones is not shown (the say kept with the ROIs was
        # dropped by the store): the care area opens again on the same site, the stored placement as it stands
        self._keep_site = self.site
        self._carearea_changed(read_choice=False)

    def choice_state(self) -> Dict[str, Any]:
        ch = self.choice
        return {"feature": None if ch is None else ch["feature"], "chosen": None if ch is None else ch["chosen"],
                "lone": None if ch is None else ch["lone"], "kept": None if ch is None else ch["kept"],
                "gone": None if ch is None else ch["gone"],
                "labels": list(self.choice_labels), "picked": self.feat_var.get(), "check_box": bool(self.lone_var.get()),
                "enabled": [not self.feat_cb.instate(["disabled"]), not self.lone_cb.instate(["disabled"])],
                "note": self.lone_label.whole_text, "note_shown": self.lone_label.shown_text(),
                "note_cut": self.lone_label.is_cut(), "stale": self.choice_stale, "lone_note": self.lone_note,
                "kw": None if ch is None else dict(ch["kw"]), "plot_title": self.pos_title}
