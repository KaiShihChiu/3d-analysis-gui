"""The Folders card, one on each of the two image tabs (W11-ui-split, D-59).

The Images tab and the Image features tab each build a `FolderPane`: the image folders with lot, wafer and count (a
guessed wafer in italics), the folder's csv by its display name (the path's guess said as a guess, "none" offered), the
coverage line whose click lists what is missing, and "Image names...". The two panes show one choice: the selection is
kept in the workspace settings (`images.folders`) and a pick on one pane is published as the bus event "folders" that the
other pane follows (nothing is read again for it: the other pane has its own overview job, as it always had).

The owner (a tab) provides `submit`, `status`, `app`, and two hooks:
    on_overview(ov)   the folder list was read (the owner builds what depends on the channels, reads its sites);
    on_folders()      the selection changed (by a pick here, or a pick on the other tab, or the context's wafer).
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import images_jobs as ij
from semlab.ui import placing_jobs as pj
from semlab.ui import theme
from semlab.ui.widgets.card import Card
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.hscroll import fit_tree, host, seal
from semlab.ui.widgets.tooltip import Tooltip


def theme_italic() -> Any:
    from tkinter import font as tkfont
    try:
        f = tkfont.nametofont("TkDefaultFont").copy()
        f.configure(slant="italic")
        return f
    except tk.TclError:
        return ("TkDefaultFont", 9, "italic")


def csv_choices(csvs: Sequence[Tuple[int, str]], did: Optional[int], src: str) -> Tuple[List[Tuple[str, Any]], str]:
    """THE choices of a folder's csv, one list for the Folders pane and the Registry's image-folder details (W15 D):
    "none", the path's guess said as a guess when the folder's link is the path's, and each csv by its display name.
    Returns ([(shown text, value)], the text shown now); a value is a dataset id, None, or ("guess", id)."""
    from semlab.ui.project import csv_label
    choices = [("none", None)]          # type: List[Tuple[str, Any]]
    shown = "none"
    if did is not None and src == "path":
        guess = "%s (guess from the path)" % csv_label(did)
        choices.append((guess, ("guess", did)))
        shown = guess
    for i, _n in csvs:
        lab = csv_label(i)
        choices.append((lab, i))
        if did is not None and i == did and src != "path":
            shown = lab
    return choices, shown


def link_folders(app: Any, owner: Any, folders: Sequence[str], choices: Sequence[Tuple[str, Any]], choice: Any) -> bool:
    """Link `folders` to the csv `choice` names (its shown text or its dataset id; "none"; the path's guess) with the one job
    (`placing_jobs.link_job`) both places use; says so in the status line and publishes "images" when done."""
    if not folders:
        owner.status("Pick one or more folders first.", "warn")
        return False
    hit = None
    for lab, v in choices:
        if choice == lab or (not isinstance(choice, str) and v == choice):
            hit = (lab, v)
            break
    if hit is None:
        return False
    lab, v = hit
    proposal = isinstance(v, tuple)
    did = v[1] if proposal else v
    folders = list(folders)

    def link(ctx: Any) -> int:
        for fo in folders:
            ctx.check()
            pj.link_job(ctx, app.ws, fo, did, proposal=proposal)
        return len(folders)
    owner.submit(link, name="Linking the folder to its csv", view="link_csv",
                 on_done=lambda k: (owner.status("%d folder%s linked to %s" % (k, "" if k == 1 else "s", lab), "ok"),
                                    app.bus.publish("images", folder=None)),
                 on_error=lambda e, t: owner.status("Not linked: %s" % e, "error"))
    return True


class FolderPane(object):
    def __init__(self, owner: Any, parent: Any, compact: bool = False) -> None:
        self.owner = owner
        self.compact = bool(compact)      # the Image features tab: a narrow column, the image takes the width
        self.app = owner.app
        self.overview = None            # type: Optional[Dict[str, Any]]
        self.sel_folders = list(self.app.settings.get("images.folders", []) or [])      # type: List[str]
        self.coverage = None            # type: Optional[Dict[str, Any]]
        self._csv_choices = []          # type: List[Tuple[str, Any]]
        self._setting_tree = False
        self.lot_var = tk.StringVar()
        self.wafer_var = tk.StringVar()
        self._build(parent)
        owner.subscribe("folders", self._followed)

    # ================================================================================== layout
    def _build(self, left: Any) -> None:
        P = theme.px
        c = self.card = Card(left, title="Folders")
        b = c.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(0, weight=1)
        # W15 H: built in a host that keeps the pane's size: a long folder name makes the column wide, never the pane
        fh = self.fhost = host(b)
        self.ftree = ttk.Treeview(fh, columns=("n",), show="tree headings", selectmode="extended", height=5)
        self.ftree.heading("#0", text="Folder")
        self.ftree.heading("n", text="Images")
        self.ftree.column("#0", width=P(100 if self.compact else 170), stretch=True)
        self.ftree.column("n", width=P(60 if self.compact else 60), anchor="e", stretch=False)
        self.ftree.tag_configure("guessed", font=theme_italic())
        seal(fh, self.ftree)        # the bar under the list is there from the start (its room is kept); shift + wheel scrolls
        fh.grid(row=0, column=0, sticky="nsew")
        # the Extract card grows with the channels and the 1280 window is short: three folders already
        # need a scroll there (walk 1280, 2026-12-15)
        fsb = ttk.Scrollbar(b, orient="vertical", command=self.ftree.yview)
        fsb.grid(row=0, column=1, sticky="ns")
        self.ftree.configure(yscrollcommand=fsb.set)
        self.ftree.bind("<<TreeviewSelect>>", lambda e=None: self._folders_picked())
        self.ftip = Tooltip(self.ftree, self._folder_tip)
        # D-55 (W8): the empty state stands in the empty tree's own room (no image: no folder row under it); a row
        # of its own under the tree made the tree jump when the first images came
        self.empty_label = ttk.Label(b, text="", wraplength=P(230), justify="left", style="Muted.TLabel")
        self.ftree.bind("<Configure>", lambda e=None: self.empty_label.configure(
            wraplength=max(80, (e.width if e is not None else self.ftree.winfo_width()) - P(16))), add="+")
        # in the card's head: a row of its own left the tree one folder high at 1280x775 (walk, 2026-12-15)
        self.names_btn = c.add_action("Image names...", self.act_image_names)
        # W8 (D-50 answer 1): the folder's csv, by its display name; the path's guess shown as a guess; "none"
        # offered. The wafer comes from the csv (act_set_wafer stays for a folder linked to none).
        row = ttk.Frame(b)
        row.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(P(6), 0))
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text="csv").grid(row=0, column=0, sticky="w")
        self.csv_var = tk.StringVar()
        self.csv_cb = ttk.Combobox(row, textvariable=self.csv_var, state="readonly", width=8 if self.compact else 12)
        self.csv_cb.grid(row=0, column=1, sticky="ew", padx=(P(4), 0))
        self.csv_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_csv(self.csv_var.get()))
        self.csv_tip = Tooltip(self.csv_cb, lambda e=None: self._csv_tip())
        self.cover_label = CutLabel(b, text="", style="Muted.TLabel", lines=2, cursor="hand2")
        self.cover_label.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(P(2), 0))
        self.cover_label.bind("<Button-1>", lambda e=None: self.act_coverage_notes())

    # ================================================================================== the list
    def overview_done(self, ov: Dict[str, Any]) -> None:
        self.overview = ov
        known = {r["folder"] for r in ov["folders"]}
        self.sel_folders = [x for x in self.sel_folders if x in known]
        if not self.sel_folders:
            w = self.app.state.wafer
            hit = [r["folder"] for r in ov["folders"] if w is not None and (r["lot"], r["wafer"]) == tuple(w)]
            self.sel_folders = hit[:1] or [r["folder"] for r in ov["folders"][:1]]
        self.ftree.delete(*self.ftree.get_children())
        for r in ov["folders"]:
            self.ftree.insert("", "end", iid=r["folder"], text=r["label"], values=(r["n"],),
                              tags=("guessed",) if r["guessed"] else ())
        fit_tree(self.ftree, {"#0": [r["label"] for r in ov["folders"]], "n": [r["n"] for r in ov["folders"]]})
        self._tree_selects([x for x in self.sel_folders if self.ftree.exists(x)])
        self.fill_wafer_boxes(notify=False)
        text = ij.empty_text(ov["n_images"], ov["unmatched"])
        if text:
            self.empty_label.configure(text=text)
            self.empty_label.place(in_=self.ftree, x=theme.px(8), y=theme.px(28), relwidth=1.0,
                                   width=-theme.px(16))
            self.empty_label.lift()
        else:
            self.empty_label.place_forget()
        self.owner.on_overview(ov)

    def _tree_selects(self, sel: Sequence[str]) -> None:
        self._setting_tree = True
        try:
            self.ftree.selection_set(list(sel))
        finally:
            self._setting_tree = False

    def _folder_tip(self, e: Any) -> Optional[str]:
        iid = self.ftree.identify_row(e.y)
        if not iid or self.overview is None:
            return None
        r = next((x for x in self.overview["folders"] if x["folder"] == iid), None)
        if r is None:
            return None
        how = ("guessed from the path (italics)" if r["guessed"] else "set by you" if r["wafer"] else
               "no wafer yet: Lot, Wafer, Set")
        return "%s\n%d images; wafer %s" % (r["folder"], r["n"], how)

    def fill_wafer_boxes(self, notify: bool = True) -> None:
        if self.overview is None or not self.sel_folders:
            return
        r = self._first_folder()
        if r is not None:
            self.lot_var.set(r["lot"])
            self.wafer_var.set(r["wafer"])
        self._fill_csv_box(r)
        self._ask_coverage()
        if notify:
            self.owner.on_folders()

    # ----------------------------------------------------------------------------- the folder's csv (W8)
    def _fill_csv_box(self, r: Optional[Dict[str, Any]]) -> None:
        """The drop-down of the first selected folder: "none", each csv by its display name, and the path's guess
        as "<name> (guess from the path)" when the link is the path's."""
        csvs = (self.overview or {}).get("csvs", [])
        did = r.get("dataset_id") if r else None
        src = r.get("dataset_source", "none") if r else "none"
        choices, shown = csv_choices(csvs, did, src)
        self._csv_choices = choices
        self.csv_cb.configure(values=[c for c, _v in choices])
        self.csv_var.set(shown if r is not None else "")
        try:
            self.csv_cb.state(["!disabled"] if r is not None else ["disabled"])
        except tk.TclError:
            pass

    def _csv_tip(self) -> Optional[str]:
        r = self._first_folder()
        if r is None:
            return "Pick a folder to link it to its csv"
        how = {"path": "guessed from the folder's path: pick it to keep it, or another csv",
               "user": "set by you", "none": "linked to no csv"}.get(r.get("dataset_source", "none"),
                                                                 r.get("dataset_source", ""))
        return "%s\ncsv: %s (%s)" % (r["folder"], self.csv_var.get() or "none", how)

    def _first_folder(self) -> Optional[Dict[str, Any]]:
        if self.overview is None or not self.sel_folders:
            return None
        return next((x for x in self.overview["folders"] if x["folder"] == self.sel_folders[0]), None)

    def linked_csv(self) -> Optional[int]:
        """The csv of the first selected folder (None: linked to none), as the Place page opens it."""
        r = self._first_folder()
        return None if r is None else r.get("dataset_id")

    def act_set_csv(self, choice: Any) -> bool:
        """Link the selected folders to a csv: its display name (or its dataset id), "none", or the path's guess."""
        return link_folders(self.app, self.owner, self.sel_folders, self._csv_choices, choice)

    def _ask_coverage(self) -> None:
        r = self._first_folder()
        if r is None or self.app.ws is None:
            self.coverage = None
            self.cover_label.configure(text="")
            return
        folder = r["folder"]
        self.owner.submit(pj.coverage_job, self.app.ws, folder, name="What the folder's csv covers", view="coverage",
                          on_done=self._coverage_done,
                          on_error=lambda e, t: self._coverage_done({"folder": folder, "linked": False,
                                                                     "line": "Coverage: %s" % e, "notes": []}))

    def _coverage_done(self, cov: Dict[str, Any]) -> None:
        r = self._first_folder()
        if r is None or cov.get("folder") != r["folder"]:
            return
        self.coverage = cov
        self.cover_label.configure(text=cov["line"] + ("  (click: what is missing)" if cov.get("notes") else ""))

    def act_coverage_notes(self) -> Any:
        """The coverage line's click: what is missing, per channel and care area, in a copyable window."""
        cov = self.coverage
        if not cov or not cov.get("notes"):
            return None
        return self.app.show_notes("Coverage of %s" % cov["folder"], [cov["line"]] + list(cov["notes"]))

    # ----------------------------------------------------------------------------- the selection
    def _folders_picked(self) -> None:
        if self._setting_tree:
            return
        sel = list(self.ftree.selection())
        if sel == self.sel_folders:
            return
        self.sel_folders = sel
        self.app.settings.set("images.folders", sel)
        self.fill_wafer_boxes()
        self.app.bus.publish("folders", source=id(self), folders=list(sel))

    def _followed(self, source: Any = None, folders: Sequence[str] = (), **kw: Any) -> None:
        """The other tab's pane picked folders: the same choice here (its csv and coverage are read for it; the owner
        hears of it, a hidden tab opens its page when it is shown)."""
        if source == id(self) or list(folders) == self.sel_folders or self.overview is None:
            return
        self.sel_folders = list(folders)
        self._tree_selects([x for x in self.sel_folders if self.ftree.exists(x)])
        self.fill_wafer_boxes()

    def act_select_folders(self, folders: Sequence[str]) -> None:
        self.ftree.selection_set(list(folders))
        self.owner.frame.update_idletasks()
        self._folders_picked()

    def follow_wafer(self) -> None:
        """The context's wafer changed: the folder of that wafer is the selection."""
        if self.overview is None:
            return
        w = self.app.state.wafer
        hit = [r["folder"] for r in self.overview["folders"] if w is not None and (r["lot"], r["wafer"]) == tuple(w)]
        if hit and hit != self.sel_folders:
            self.act_select_folders(hit[:1])

    def act_set_wafer(self, lot: Optional[str] = None, wafer: Optional[str] = None) -> bool:
        o = self.owner
        lot = self.lot_var.get().strip() if lot is None else str(lot)
        wafer = self.wafer_var.get().strip() if wafer is None else str(wafer)
        if not self.sel_folders or not wafer:
            o.status("Pick one or more folders and type their wafer first.", "warn")
            return False
        o.submit(ij.set_wafer_job, self.app.ws, list(self.sel_folders), lot, wafer, name="Setting the wafer",
                 view="set_wafer", on_done=lambda k: (o.status("%d folder%s set to %s / %s" % (
                     k, "" if k == 1 else "s", lot, wafer), "ok"), self.app.bus.publish("images", folder=None)))
        return True

    def act_image_names(self, answer: Any = None) -> Any:
        from semlab.ui.widgets.imagenames import open_image_names
        return open_image_names(self.app, answer=answer)

    def page_state(self) -> Dict[str, Any]:
        ov = self.overview or {"folders": [], "channels": [], "n_images": 0, "unmatched": 0}
        return {
            "folders": [(r["label"], r["n"], r["lot"], r["wafer"], r["guessed"]) for r in ov["folders"]],
            "selected_folders": list(self.sel_folders),
            "empty": ij.empty_text(ov["n_images"], ov["unmatched"]),
            "csv": {"shown": self.csv_var.get(), "choices": [c for c, _v in self._csv_choices],
                    "linked": self.linked_csv(), "enabled": not self.csv_cb.instate(["disabled"])},
            "coverage": dict(self.coverage) if self.coverage else None,
            "coverage_line": self.cover_label.whole_text,
        }
