"""Registry (ui.md section 3): say where the data is, see what was found, fix what was guessed.

test_state() keys:
    empty            no source registered: the empty state with its Add folder button is shown
    sources          [{"path", "n_files"}] the source list
    source_lines     the source lines as shown (a long path cut in its middle; the tooltip has it whole)
    scanning         True while a scan runs (progress in the job indicator; "cancel_scan" stops it)
    files            number of rows the file table lists now (after kind and filter)
    files_by_kind    {"sem_csv": n, "tem_csv": n, "image": n, ...} over every registered file
    kind             the kind shown: "all" | "sem_csv" | "tem_csv" | "image" | "other"
    selected         the name of the selected file, or None
    details          what the details panel shows: "sem_csv" | "tem_csv" | "image" | "other" | None
    roles            [(column, role)] of the selected SEM csv (roles as the user reads them)
    summary          the summary line of the selected SEM csv
    tem_datasets     [{"id", "name", "n_values", "n_dies", "n_structures", "origin"}]
    mapping_dialog   state of the open TEM mapping dialog (ok, count, ...) or None
    editor           state of the open TEM editor (name, dies, structures, dirty, ...) or None
    image_folder     {"folder", "lot", "wafer", "source", "n_images", "channels", "lots", "wafers"} of the
                     selected image file's folder, or None
    unreadable       {file name: reason} SEM csv files whose summary could not be read (their Status
                     says "cannot be read"; the reason is in their details)
    message          the last thing this tab said

test_action(...) names:
    add_folder(path)                     Add folder (the folder dialog answers `path`), scan starts
    add_files(paths)                     Add files (each file's folder becomes a non-recursive source)
    rescan(path=None)                    Rescan one source, or all
    cancel_scan()                        Cancel the running scans
    remove_source(path, confirm=True)    Remove a source
    set_kind(kind) / set_filter(text)    The kind buttons and the filter box
    select_file(name)                    Click a file row
    set_role(column, role) / apply_roles()   Change a role in the details and press Apply roles
    open_tem_dialog(name)                Create TEM dataset... on a TEM csv: the mapping dialog opens
    dialog_fields(**fields)              Change fields of the open mapping dialog
    dialog_create()                      Press Create in the mapping dialog
    create_tem_dataset(name, dataset_name=None)   The whole dialog path with the guessed mapping
    new_tem_by_hand() / edit_tem(name)   Open the TEM editor
    editor_add_die(lot, wafer, x, y) / editor_add_structure(name) / editor_paste(text) / editor_save()
    editor_close(confirm=None)           Close the editor (asks when there are unsaved edits)
    delete_tem(name, confirm=True)       Delete a TEM dataset
    set_folder_wafer(lot, wafer)         The Lot and Wafer pickers of an image folder, then Set
    group_collection(name, ids=None)     Group as collection... (the selected SEM csv rows, or `ids`)
    rename_collection(name, new) / set_collection_members(name, ids=None) / delete_collection(name, confirm)

test_state()["collections"]: [{"name", "members" (csv names), "builtin", "n_wafers"}], "All SEM csv" first.
"""
import os
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence

from semlab.ui import theme
from semlab.ui.tabs.base import TabBase
from semlab.ui.widgets.card import Card, grid_card
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.splitter import Splitter
from semlab.ui.widgets.tooltip import Tooltip, ellipsize_middle
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable

COLLS_MAX_ROWS = 5
DETAILS_MIN = 92         # px at 100 %: the Details card keeps its title and two rows of the role list
KINDS = [("all", "All"), ("sem_csv", "SEM csv"), ("tem_csv", "TEM csv"), ("image", "Images"), ("other", "Other")]
ROLE_NAMES = ["X position", "Y position", "Die X", "Die Y", "Lot", "Wafer", "Site", "Radius", "Relative id",
              "Care area", "Feature", "Metadata", "Ignore"]
_ROLE_FIELDS = [("x", "X position"), ("y", "Y position"), ("xindex", "Die X"), ("yindex", "Die Y"),
                ("lot", "Lot"), ("wafer", "Wafer"), ("site", "Site"), ("radius", "Radius"),
                ("relativeid", "Relative id"), ("carearea", "Care area")]
FILES_REFRESH_MS = 500
KIND_LABELS = {"sem_csv": "SEM csv", "tem_csv": "TEM csv", "image": "Image", "image_unmatched": "Image (no pattern)",
               "other_csv": "Other csv"}


def _kind_group(kind: str) -> str:
    """The kind button a file kind is listed under."""
    if kind in ("image", "image_unmatched"):
        return "image"
    return kind if kind in ("sem_csv", "tem_csv") else "other"


# ------------------------------------------------------------------------------------ job functions

def _list_all(ctx: Any, ws: Any) -> Dict[str, Any]:
    src = ws.sources()
    files = ws.files()
    sem = ws.sem_datasets()
    tem = ws.tem_datasets()
    by_path = {str(r.path): r for r in sem.itertuples()}
    kinds = [str(k) for k in files["kind"]] if len(files) else []
    rows_n, wafers_n, ids = [], [], []
    for p in (files["path"] if len(files) else []):
        r = by_path.get(str(p))
        rows_n.append(int(r.n_rows) if r is not None and r.n_rows == r.n_rows and r.n_rows is not None else None)
        wafers_n.append(int(r.n_wafers) if r is not None and r.n_wafers == r.n_wafers and r.n_wafers is not None
                        else None)
        ids.append(int(r.id) if r is not None else None)
    cols = {
        "kind": kinds,
        "name": [str(x) for x in files["name"]] if len(files) else [],
        "folder": [os.path.basename(str(x).rstrip("\\/")) for x in files["folder"]] if len(files) else [],
        "rows": rows_n, "wafers": wafers_n,
        "status": [str(x) for x in files["status"]] if len(files) else [],
        "path": [str(x) for x in files["path"]] if len(files) else [],
        "folder_path": [str(x) for x in files["folder"]] if len(files) else [],
        "error": [("" if x is None or x != x else str(x)) for x in files["error"]] if len(files) else [],
        "id": [int(x) for x in files["id"]] if len(files) else [],
        "dataset": ids,
    }
    todo = [int(r.id) for r in sem.itertuples() if r.n_rows is None or r.n_rows != r.n_rows]
    names = {int(r.id): str(r.name) for r in sem.itertuples()}
    colls = []
    try:
        cl = ws.sem_collections()
    except Exception:  # noqa: BLE001 - a workspace without collections still lists its files
        cl = None
    for r in (cl.itertuples() if cl is not None else ()):
        mem = [int(m) for m in (r.members or [])]
        colls.append({"id": int(r.id), "name": str(r.name), "members": mem,
                      "member_names": [names.get(m, str(m)) for m in mem], "builtin": bool(r.builtin),
                      "n_wafers": None if r.n_wafers is None or r.n_wafers != r.n_wafers else int(r.n_wafers),
                      "n_dies": None if r.n_dies is None or r.n_dies != r.n_dies else int(r.n_dies)})
    return {"collections": colls, "sources":[{"id": int(r.id), "path": str(r.path), "n_files": int(r.n_files or 0)}
                        for r in src.itertuples()],
            "files": cols,
            "tem": [{"id": int(r.id), "name": str(r.name), "origin": str(r.origin), "n_values": int(r.n_values or 0),
                     "n_dies": int(r.n_dies or 0), "n_structures": len(r.structures or [])} for r in tem.itertuples()],
            "unsummarised": todo}


def _scan(ctx: Any, ws: Any, paths: List[str], recursive: bool = True, source_ids: Optional[List[int]] = None) -> Any:
    ids = list(source_ids or [])
    for p in paths:
        ids.append(ws.add_source(p, recursive=recursive))
    out = []
    for k, sid in enumerate(ids):
        def prog(f: Any, m: str = "", k: int = k) -> None:
            ctx.progress((k + (f or 0.0)) / max(1, len(ids)), m)
        out.append(ws.scan_source(sid, cancel=ctx.cancelled, progress=prog))
    return out


def _summarise(ctx: Any, ws: Any, ids: List[int]) -> Dict[str, Any]:
    """Summarise each dataset; one that cannot be read is reported with its reason and never stops
    the others (main's walk: empty.csv held the status bar and its row said "ok")."""
    failed = {}     # type: Dict[int, str]
    for k, i in enumerate(ids):
        ctx.check()
        ctx.progress(k / max(1, len(ids)), "dataset %d of %d" % (k + 1, len(ids)))
        try:
            ws.summarise_sem(i, cancel=ctx.cancelled)
        except Exception as exc:  # noqa: BLE001 - the file's own fault, shown in its row
            ctx.check()
            failed[int(i)] = str(exc) or type(exc).__name__
    return {"done": len(ids) - len(failed), "failed": failed}


def _sem_details(ctx: Any, ws: Any, dataset_id: int, path: str) -> Dict[str, Any]:
    from semlab.data import sniff_csv
    s = sniff_csv(path, n_rows=20)
    table = ws.load_sem(dataset_id, cancel=ctx.cancelled)
    r = table.roles
    role_of = {}
    for field, name in _ROLE_FIELDS:
        v = getattr(r, field)
        if v:
            role_of[v] = name
    for f in r.features:
        role_of[f] = "Feature"
    for m in r.meta:
        role_of[m] = "Metadata"
    sem = ws.sem_datasets()
    row = sem.loc[sem["id"] == dataset_id].iloc[0]
    from semlab.data import location_groups
    groups = location_groups(table.df, table.features)
    summary = "%s rows, %s wafers, %s dies, %s sites, %d features, care areas %s; %d location groups (%s)" % (
        _n(row["n_rows"]), _n(row["n_wafers"]), _n(row["n_dies"]), _n(row["n_sites"]), len(table.features),
        ", ".join(c or "-" for c in table.careareas), len(groups),
        ", ".join("%s: %d" % (g.name, len(g.features)) for g in groups[:6]))
    # D-35: a feature with a few empty cells stays in its group; say where, once per feature
    holes = ["%s: %s" % (g.name, n) for g in groups for n in (getattr(g, "notes", None) or [])]
    return {"roles": [(c, role_of.get(c, "Ignore")) for c in s.columns], "summary": summary,
            "warnings": list(table.warnings) + [w for w in holes if w not in table.warnings], "holes": holes}


def _image_details(ctx: Any, ws: Any, folder: str) -> Dict[str, Any]:
    """An image folder: its lot and wafer (and where they came from), the images per channel, and
    the lots and wafers the workspace knows (the pickers' choices)."""
    folders = ws.image_folders()
    row = folders.loc[folders["folder"] == folder]
    imgs = ws.images()
    sub = imgs.loc[imgs["folder"] == folder] if len(imgs) else imgs
    counts = sorted((str(ch) or "-", int(n)) for ch, n in sub.groupby("channel", observed=True).size().items()) if len(sub) else []
    w = ws.wafers()
    lots = sorted(set(str(x) for x in w["LOTID"]) - {""}) if len(w) else []
    wafers = sorted(set(str(x) for x in w["WAFERID"]) - {""}) if len(w) else []
    known = len(row) > 0
    return {"folder": folder, "known": known,
            "lot": str(row["LOTID"].iloc[0]) if known else "", "wafer": str(row["WAFERID"].iloc[0]) if known else "",
            "source": str(row["wafer_source"].iloc[0] or "") if known else "",
            "n_images": int(row["n_images"].iloc[0]) if known else 0, "channels": counts,
            "lots": lots, "wafers": wafers}


def _set_folder_wafer(ctx: Any, ws: Any, folder: str, lot: str, wafer: str) -> str:
    ws.set_folder_wafer(folder, lot, wafer)
    return folder


def _n(v: Any) -> str:
    try:
        return "{:,}".format(int(v))
    except (TypeError, ValueError):
        return "-"


def _apply_roles(ctx: Any, ws: Any, dataset_id: int, pairs: List[Any]) -> None:
    from semlab.data import ColumnRoles
    by = {}
    feats, meta = [], []
    for col, role in pairs:
        if role == "Feature":
            feats.append(col)
        elif role == "Metadata":
            meta.append(col)
        elif role != "Ignore":
            if role in by:
                raise ValueError("Two columns have the role %s: %s and %s" % (role, by[role], col))
            by[role] = col
    names = dict((n, f) for f, n in _ROLE_FIELDS)
    for need in ("X position", "Y position", "Die X", "Die Y"):
        if need not in by:
            raise ValueError("No column has the role %s" % need)
    kw = dict((names[k], v) for k, v in by.items())
    ws.set_sem_roles(dataset_id, ColumnRoles(features=feats, meta=meta, **kw))
    ws.summarise_sem(dataset_id, cancel=ctx.cancelled)


def _collection_job(ctx: Any, ws: Any, what: str, cid: Optional[int], name: Optional[str],
                    ids: Optional[List[int]]) -> Optional[int]:
    """Create, rename, set the members of or delete a SEM collection (D-25)."""
    if what == "create":
        return ws.create_sem_collection(name, ids or [])
    if what == "rename":
        ws.set_sem_collection(cid, name=name)
    elif what == "members":
        ws.set_sem_collection(cid, dataset_ids=ids or [])
    elif what == "delete":
        ws.delete_sem_collection(cid)
    return cid


def _delete_tem(ctx: Any, ws: Any, tem_id: int) -> None:
    ws.delete_tem_dataset(int(tem_id))


def _remove_source(ctx: Any, ws: Any, source_id: int) -> None:
    ws.remove_source(int(source_id))


# ------------------------------------------------------------------------------------ the tab

class Tab(TabBase):
    name = "registry"
    title = "Registry"

    def __init__(self, app: Any, frame: Any) -> None:
        super(Tab, self).__init__(app, frame)
        self.data = None            # type: Optional[Dict[str, Any]]
        self.kind = "all"
        self.selected = None        # type: Optional[int]   source row of the files table
        self.details_kind = None    # type: Optional[str]
        self.roles = []             # type: List[Any]
        self.summary = ""
        self.message = ""
        self.scans = 0
        self.dialog = None          # type: Any
        self.editor = None          # type: Any
        self.unreadable = {}        # type: Dict[int, str]   SEM dataset id -> why its summary failed

    def build_content(self) -> None:
        f = self.frame
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.empty = Card(f, "No data registered yet", padding=theme.px(16))
        ttk.Label(self.empty.body, text="Add a folder that holds SEM feature csv files, "
                  "TEM csv files or SEM images.", wraplength=theme.px(520)).grid(row=0, column=0, sticky="w")
        ttk.Button(self.empty.body, text="Add folder", style="Accent.TButton",
                   command=lambda: self.app.ask_add_folder()).grid(row=1, column=0, sticky="w", pady=theme.px(10))
        # W3-ui-tabs-f: half and half; at 0.58 the Details card kept only its title at 1280x775 (walk1)
        self.main = Splitter(f, "registry.v", self.app.settings, orient="vertical", default=[0.5])
        top = Splitter(self.main, "registry.h", self.app.settings, orient="horizontal", default=[0.26])
        self.main.add(top, weight=3)
        # every section is a Card (D-24); the splitters' sashes are the gaps between them
        self.cards = {}     # type: Dict[str, Card]
        # sources
        src_card = self.cards["sources"] = Card(top, "Sources")
        sf = src_card.body
        sf.columnconfigure(0, weight=1)
        sf.rowconfigure(1, weight=1)
        self.sources = ttk.Treeview(sf, columns=("n",), show="tree", selectmode="browse", height=6)
        self.sources.column("#0", width=theme.px(200), stretch=True)
        self.sources.column("n", width=theme.px(60), anchor="e", stretch=False)
        self.sources.grid(row=1, column=0, sticky="nsew")
        # a long path is cut in its middle to the column's width; the whole path is in a tooltip
        self.sources.bind("<Configure>", lambda e: self.debounce("sources", 60, self._fit_sources), add="+")
        self.sources_tip = Tooltip(self.sources, self._source_tip)
        b = ttk.Frame(sf)
        b.grid(row=2, column=0, sticky="ew", pady=(theme.px(6), 0))
        ttk.Button(b, text="Add folder", command=lambda: self.app.ask_add_folder()).grid(row=0, column=0, sticky="ew")
        ttk.Button(b, text="Add files", command=lambda: self.app.ask_add_files()).grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(b, text="Rescan (F5)", command=lambda: self.act_rescan(self._selected_source())).grid(
            row=1, column=0, sticky="ew", pady=(4, 0))
        ttk.Button(b, text="Remove", command=lambda: self._remove_clicked()).grid(row=1, column=1, sticky="ew",
                                                                                   padx=4, pady=(4, 0))
        top.add(src_card, weight=1)
        # files
        files_card = self.cards["files"] = Card(top, "Files")
        ff = files_card.body
        ff.columnconfigure(0, weight=1)
        ff.rowconfigure(1, weight=1)
        self.kinds = Segmented(files_card.actions, KINDS, value="all", on_change=self.act_set_kind)
        self.kinds.pack(side="left")
        # ui.md 3: Image names... above the file table (the same dialog as in the Images tab)
        files_card.add_action("Image names...", lambda: self.act_image_names())
        P = theme.px
        cols = [Column("Kind", width=P(70)), Column("Name", width=P(220)), Column("Folder", width=P(120)),
                Column("Rows", width=P(70), anchor="e", fmt=lambda v: "{:,}".format(v) if v is not None else ""), Column("Wafers", width=P(56), anchor="e"),
                Column("Status", width=P(70))]
        # extended: several SEM csv rows are selected for "Group as collection..." (D-25)
        self.table = VirtualTable(ff, cols, jobs=self.app.jobs, on_select=self._file_selected,
                                  selectmode="extended", empty_text="No files", job_name="Files")
        self.table.grid(row=1, column=0, sticky="nsew")
        top.add(files_card, weight=3)
        # details and TEM datasets
        low = ttk.Frame(self.main)
        low.columnconfigure(0, weight=1)
        low.rowconfigure(0, weight=1, minsize=theme.px(DETAILS_MIN))   # grid shrinks a weighted row first
        self.details =self.cards["details"] = Card(low, "Details of the selected file")
        grid_card(self.details, 0, first_row=True)
        self.details_body = self.details.body
        self.details_body.columnconfigure(0, weight=1)
        self.details_body.rowconfigure(0, weight=1)
        # SEM collections (D-25): several csv as one SEM data; "All SEM csv" is built in
        col_card = self.cards["collections"] = grid_card(Card(low, "Collections"), 1, sticky="ew")
        col_card.add_action("Group as collection...", lambda: self.act_group_collection())
        self.rename_btn = col_card.add_action("Rename...", lambda: self.act_rename_collection())
        self.members_btn = col_card.add_action("Edit members", lambda: self.act_set_collection_members())
        self.delcoll_btn = col_card.add_action("Delete", lambda: self.act_delete_collection())
        cb = col_card.body
        cb.columnconfigure(0, weight=1)
        self.colls = ttk.Treeview(cb, columns=("members", "wafers", "dies"), show="tree headings",
                                  selectmode="browse", height=1)
        self.colls.heading("#0", text="Name", anchor="w")
        self.colls.heading("members", text="Members", anchor="w")
        self.colls.heading("wafers", text="Wafers", anchor="e")
        self.colls.heading("dies", text="Dies", anchor="e")
        self.colls.column("#0", width=theme.px(180), stretch=False)
        self.colls.column("members", width=theme.px(300), stretch=True)
        self.colls.column("wafers", width=theme.px(60), anchor="e", stretch=False)
        self.colls.column("dies", width=theme.px(60), anchor="e", stretch=False)
        self.colls.grid(row=0, column=0, sticky="ew")
        self.colls.bind("<<TreeviewSelect>>", lambda e: self._collection_buttons(), add="+")
        self.colls.bind("<Double-1>", lambda e: self._use_collection(), add="+")
        self.coll_tip = Tooltip(self.colls, self._collection_tip)
        tem_card = self.cards["tem"] = grid_card(Card(low, "TEM datasets"), 2, sticky="ew")
        self.tem_var = tk.StringVar()               # on the title line: the card is one line high
        self.tem_combo = ttk.Combobox(tem_card.head, textvariable=self.tem_var, state="readonly", width=60)
        self.tem_combo.pack(side="left", padx=(theme.px(8), 0))
        tem_card.add_action("New by hand...", self.act_new_tem_by_hand)
        tem_card.add_action("Edit...", lambda: self._edit_clicked())
        tem_card.add_action("Delete", lambda: self._delete_clicked())
        self.main.add(low, weight=2)
        self.main.grid(row=0, column=0, sticky="nsew")
        self._show_details(None)
        self.subscribe("command", self._on_command)
        self.subscribe("datasets", lambda **kw: self.reload())
        self.subscribe("project", lambda **kw: self.reload())
        self.frame.bind_all("<F5>", lambda e: self.act_rescan(self._selected_source()) if self.visible else None,
                            add="+")
        self.app.when_ready(self.reload)

    # ------------------------------------------------------------------ data

    def reload(self) -> None:
        if self.app.ws is None:
            return
        self.submit(_list_all, self.app.ws, name="Listing the files", view="list", on_done=self._listed)

    def _listed(self, d: Dict[str, Any]) -> None:
        self.data = d
        self.sources.delete(*self.sources.get_children())
        for s in d["sources"]:
            self.sources.insert("", "end", iid=str(s["id"]), text=s["path"], values=("{:,}".format(s["n_files"]),))
        self._fit_sources()
        self._fill_files()
        # the Collections card and the TEM list in a Tk slice of their own: the whole listing held Tk
        # 24-37 ms in one callback beside a tab switch (W3-ui-tabs-f probe_gaps)
        self.debounce("listed_rest", 1, lambda: self._listed_rest(d))
        if d["sources"]:
            self.empty.grid_remove()
            self.main.grid()
        else:
            self.main.grid_remove()
            self.empty.grid(row=0, column=0, sticky="nw")
        todo = [i for i in d["unsummarised"] if i not in self.unreadable]
        if todo and not self.scans and not getattr(self, "_summarising", False):
            self._start_summary(todo)

    def _listed_rest(self, d: Dict[str, Any]) -> None:
        if self.data is not d:
            return
        self._fill_collections()
        names = ["%s  (%s, %d values, %d dies, %d structures)" % (t["name"], t["origin"], t["n_values"],
                                                                  t["n_dies"], t["n_structures"]) for t in d["tem"]]
        self.tem_combo.configure(values=names)
        if names and self.tem_var.get() not in names:
            self.tem_var.set(names[0])
        elif not names:
            self.tem_var.set("")

    def _start_summary(self, todo: List[Any]) -> None:
        self._summarising = True

        def ended(r: Optional[Dict[str, Any]]) -> None:
            self._summarising = False
            if r is None:
                return
            self.unreadable.update(r["failed"])
            if r["failed"]:
                self._fill_files()
                n = len(r["failed"])
                self.app.toast("%d SEM csv file%s could not be read: see %s Status in the Files table"
                               % (n, "" if n == 1 else "s", "its" if n == 1 else "their"), kind="warn")
            if r["done"]:
                self.app.bus.publish("datasets", kind="sem")
        self.submit(_summarise, self.app.ws, todo, name="Summarising SEM datasets",
                    view="summary", on_done=ended,
                    on_error=lambda exc, t: (ended(None), self._say("Summary failed: %s" % exc, "error")),
                    on_cancel=lambda: ended(None))

    def _fit_sources(self) -> None:
        if self.data is None:
            return
        width = int(self.sources.column("#0", "width")) - theme.px(24)     # less the tree's indent
        for s in self.data["sources"]:
            iid = str(s["id"])
            if self.sources.exists(iid):
                self.sources.item(iid, text=ellipsize_middle(s["path"], width))

    def _source_tip(self, e: Any) -> Optional[str]:
        iid = self.sources.identify_row(e.y)
        if not iid or self.data is None:
            return None
        s = next((s for s in self.data["sources"] if str(s["id"]) == iid), None)
        if s is None or self.sources.item(iid, "text") == s["path"]:
            return None
        return s["path"]

    def source_texts(self) -> List[str]:
        """The source lines as shown (cut in the middle when long)."""
        return [self.sources.item(i, "text") for i in self.sources.get_children()]

    def _fill_files(self) -> None:
        if self.data is None:
            return
        c = self.data["files"]
        n = len(c["kind"])
        keep = [i for i in range(n) if self.kind == "all" or _kind_group(c["kind"][i]) == self.kind]
        self._rows_idx = keep
        self.table.set_rows(ColumnSource([[KIND_LABELS.get(c["kind"][i], "Other") for i in keep],
                                          [c["name"][i] for i in keep], [c["folder"][i] for i in keep],
                                          [c["rows"][i] for i in keep], [c["wafers"][i] for i in keep],
                                          [self._status_of(i) for i in keep]]))
        self.table.fit_columns()            # "Other csv", "cannot be read": never cut while space is free

    def _status_of(self, i: int) -> str:
        c = self.data["files"]
        why = self.unreadable.get(c["dataset"][i]) if c["dataset"][i] is not None else None
        return "cannot be read" if why else c["status"][i]

    def _file_selected(self) -> None:
        cur = self.table.current()
        if cur is None or self.data is None:
            return
        i = self._rows_idx[cur]
        self.selected = i
        self._show_details(i)

    def _file(self, i: int) -> Dict[str, Any]:
        c = self.data["files"]
        return dict((k, c[k][i]) for k in c)

    def _show_details(self, i: Optional[int]) -> None:
        self._fill_details(i)
        self.details.paint(self.details_body)       # the new widgets take the card's white (D-24)

    def _fill_details(self, i: Optional[int]) -> None:
        for w in self.details_body.winfo_children():
            w.destroy()
        self.roles = []
        self.summary = ""
        body = self.details_body
        for k in range(6):          # the panes differ: no weight of the previous one stays behind
            body.rowconfigure(k, weight=0)
            body.columnconfigure(k, weight=0)
        if i is None:
            self.details_kind = None
            self.details.set_title("Details of the selected file")
            ttk.Label(body, text="Select a file to see its details.", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            return
        f = self._file(i)
        self.details_kind = f["kind"] if f["kind"] in ("sem_csv", "tem_csv", "image") else (
            "image" if f["kind"] == "image_unmatched" else "other")
        self.details.set_title("%s  -  %s" % (f["name"], f["path"]))
        why = self.unreadable.get(f["dataset"]) if f["dataset"] is not None else None
        if why:
            ttk.Label(body, text="This file cannot be read: %s" % why, style="Error.TLabel",
                      wraplength=theme.px(900), justify="left").grid(row=0, column=0, columnspan=2, sticky="w")
        elif f["kind"] == "sem_csv" and f["dataset"] is not None:
            body.columnconfigure(1, weight=1)
            body.rowconfigure(0, weight=1)
            self.roles_tree = ttk.Treeview(body, columns=("role",), show="tree headings", selectmode="browse", height=7)
            self.roles_tree.heading("#0", text="Column")
            self.roles_tree.heading("role", text="Role")
            self.roles_tree.grid(row=0, column=0, sticky="nsw")
            side = ttk.Frame(body, padding=(theme.px(12), 0, 0, 0))
            side.grid(row=0, column=1, sticky="nsew")
            side.columnconfigure(2, weight=1)
            ttk.Label(side, text="Role of the selected column").grid(row=0, column=0, sticky="w", padx=(0, theme.px(6)))
            self.role_var = tk.StringVar()
            rc = ttk.Combobox(side, textvariable=self.role_var, values=ROLE_NAMES, state="readonly", width=16)
            rc.grid(row=0, column=1, sticky="w")
            rc.bind("<<ComboboxSelected>>", lambda e: self._role_picked())
            ttk.Button(side, text="Apply roles", command=self.act_apply_roles).grid(row=0, column=2, sticky="w",
                                                                                    padx=theme.px(6))
            self.summary_label = ttk.Label(side, text="Reading the summary...", style="Muted.TLabel",
                                           wraplength=theme.px(640), justify="left")
            self.summary_label.grid(row=1, column=0, columnspan=3, sticky="nw", pady=(theme.px(8), 0))
            self.roles_tree.bind("<<TreeviewSelect>>", lambda e: self._role_row())
            self.submit(_sem_details, self.app.ws, f["dataset"], f["path"], name="Reading %s" % f["name"],
                        view="details", on_done=self._sem_details)
        elif f["kind"] in ("image", "image_unmatched"):
            self._image_pane(body, f)
        elif f["kind"] == "tem_csv":
            ttk.Button(body, text="Create TEM dataset...", style="Accent.TButton",
                       command=lambda: self.act_open_tem_dialog(f["name"])).grid(row=0, column=0, sticky="w")
            ttk.Label(body, text="The mapping (die, lot, wafer, structures) is guessed from the file and can be "
                      "changed in the dialog.", style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=6)
        else:
            text = "%s, %s" % (KIND_LABELS.get(f["kind"], f["kind"]), f["status"])
            if f.get("error"):
                text += ": " + f["error"]
            ttk.Label(body, text=text, style="Error.TLabel" if f["status"] == "error" else "Muted.TLabel",
                      wraplength=theme.px(900), justify="left").grid(row=0, column=0, sticky="w")

    def act_image_names(self) -> Any:
        """ui.md 3: the Image names dialog (semlab.ui.widgets.imagenames), the same as the Images tab's."""
        from semlab.ui.widgets.imagenames import open_image_names
        return open_image_names(self.app)

    def _image_pane(self, body: Any, f: Dict[str, Any]) -> None:
        """Images: folder -> Lot [v] Wafer [v] (guessed from the path / set by you) | counts per channel."""
        P = theme.px
        self.image_info = None      # type: Optional[Dict[str, Any]]
        row = ttk.Frame(body)
        row.grid(row=0, column=0, sticky="w")
        ttk.Label(row, text="Folder %s  ->" % f["folder_path"]).grid(row=0, column=0, sticky="w", padx=(0, P(8)))
        ttk.Label(row, text="Lot").grid(row=0, column=1, sticky="w", padx=(0, P(4)))
        self.img_lot = tk.StringVar()
        self.img_lot_combo = ttk.Combobox(row, textvariable=self.img_lot, width=14)
        self.img_lot_combo.grid(row=0, column=2, sticky="w", padx=(0, P(10)))
        ttk.Label(row, text="Wafer").grid(row=0, column=3, sticky="w", padx=(0, P(4)))
        self.img_wafer = tk.StringVar()
        self.img_wafer_combo = ttk.Combobox(row, textvariable=self.img_wafer, width=10)
        self.img_wafer_combo.grid(row=0, column=4, sticky="w", padx=(0, P(10)))
        ttk.Button(row, text="Set for the folder", command=lambda: self.act_set_folder_wafer()).grid(row=0, column=5)
        self.img_source = ttk.Label(body, text="Reading the folder...", style="Muted.TLabel")
        self.img_source.grid(row=1, column=0, sticky="w", pady=(P(6), 0))
        self.img_counts = ttk.Label(body, text="", style="Muted.TLabel", wraplength=P(900), justify="left")
        self.img_counts.grid(row=2, column=0, sticky="w", pady=(P(4), 0))
        if f["kind"] == "image_unmatched":
            ttk.Label(body, text="No image name pattern matches this file: its site and channel are unknown "
                      "until a pattern is added.", style="Muted.TLabel",
                      wraplength=P(900), justify="left").grid(row=3, column=0, sticky="w", pady=(P(4), 0))
            ttk.Button(body, text="Image names...", command=lambda: self.act_image_names(), width=-4).grid(
                row=4, column=0, sticky="w", pady=(P(4), 0))
        self.submit(_image_details, self.app.ws, f["folder_path"], name="Reading the image folder", view="details",
                    on_done=self._image_details)

    def _image_details(self, d: Dict[str, Any]) -> None:
        if self.details_kind != "image":
            return
        self.image_info = d
        self.img_lot_combo.configure(values=d["lots"])
        self.img_wafer_combo.configure(values=d["wafers"])
        self.img_lot.set(d["lot"])
        self.img_wafer.set(d["wafer"])
        src = {"path": "guessed from the path", "user": "set by you"}.get(d["source"], d["source"] or "not set")
        if not d["known"]:
            src = "no image of this folder is read yet"
        elif not d["lot"] and not d["wafer"]:
            src = "not known: pick them and press Set"
        self.img_source.configure(text="Lot and wafer: %s.   %d images" % (src, d["n_images"]))
        self.img_counts.configure(text="Per channel: " + (", ".join("%s %d" % c for c in d["channels"]) or "none"))

    def _sem_details(self, d: Dict[str, Any]) -> None:
        if self.details_kind != "sem_csv":
            return
        self.roles = list(d["roles"])
        self.summary = d["summary"]
        self.roles_tree.delete(*self.roles_tree.get_children())
        for k, (col, role) in enumerate(self.roles):
            self.roles_tree.insert("", "end", iid=str(k), text=col, values=(role,))
        ws = list(d["warnings"])
        if len(ws) > 4:     # a csv with many sparse features: the first ones and a count, not a wall of text
            ws = ws[:3] + ["... and %d more notes like these." % (len(ws) - 3)]
        self.summary_label.configure(text=self.summary + ("\n" + "\n".join(ws) if ws else ""))

    def _role_row(self) -> None:
        sel = self.roles_tree.selection()
        if sel:
            self.role_var.set(self.roles[int(sel[0])][1])

    def _role_picked(self) -> None:
        sel = self.roles_tree.selection()
        if sel:
            self.act_set_role(self.roles[int(sel[0])][0], self.role_var.get())

    def _selected_source(self) -> Optional[str]:
        sel = self.sources.selection()
        if not sel or self.data is None:
            return None
        return next((s["path"] for s in self.data["sources"] if str(s["id"]) == sel[0]), None)

    def _tem_by_name(self, name: str) -> Dict[str, Any]:
        for t in (self.data or {}).get("tem", []):
            if t["name"] == name:
                return t
        raise KeyError("no TEM dataset %r" % name)

    def _current_tem(self) -> Optional[Dict[str, Any]]:
        v = self.tem_var.get()
        for t in (self.data or {}).get("tem", []):
            if v.startswith(t["name"] + "  ("):
                return t
        return None

    def _say(self, text: str, kind: str = "info") -> None:
        self.message = text
        self.status(text, kind)

    # ------------------------------------------------------------------ commands

    def _on_command(self, name: str, args: Dict[str, Any]) -> None:
        if name == "add_folder":
            self._start_scan(args["paths"], True)
        elif name == "add_files":
            folders = sorted(set(os.path.dirname(os.path.abspath(p)) for p in args["paths"]))
            self._start_scan(folders, False)

    def _start_scan(self, paths: List[str], recursive: bool, source_ids: Optional[List[int]] = None) -> None:
        if self.app.ws is None:
            self.app.when_ready(lambda: self._start_scan(paths, recursive, source_ids))
            return
        self.scans += 1
        what = ", ".join(os.path.basename(p.rstrip("\\/")) or p for p in paths) or "sources"
        self._say("Scanning %s..." % what)
        self.app.jobs.submit(_scan, self.app.ws, list(paths), recursive, source_ids, name="Scanning %s" % what,
                             key=None, on_done=self._scanned, on_progress=lambda f, m: self._scan_progress(),
                             on_error=lambda exc, t: self._scan_ended("Scan failed: %s" % exc, "error"),
                             on_cancel=lambda: self._scan_ended("Scan cancelled"))

    def _scan_progress(self) -> None:
        self.debounce("files", FILES_REFRESH_MS, self.reload)

    def _scanned(self, summaries: List[Any]) -> None:
        n = sum(s.n_files for s in summaries)
        new = sum(s.n_new for s in summaries)
        errs = [e for s in summaries for e in s.errors]
        self._scan_ended("Scan finished: %s files, %d new%s" % ("{:,}".format(n), new,
                                                                ("; " + errs[0]) if errs else ""),
                         "warn" if errs else "ok")

    def _scan_ended(self, text: str, kind: str = "info") -> None:
        self.scans = max(0, self.scans - 1)
        self._say(text, kind)
        self.reload()
        self.app.bus.publish("datasets", kind="sem")

    def _remove_clicked(self) -> None:
        p = self._selected_source()
        if p:
            self.act_remove_source(p)

    def _edit_clicked(self) -> None:
        t = self._current_tem()
        if t:
            self.act_edit_tem(t["name"])

    def _delete_clicked(self) -> None:
        t = self._current_tem()
        if t:
            self.act_delete_tem(t["name"])

    # ------------------------------------------------------------------ SEM collections (D-25)

    def _fill_collections(self) -> None:
        colls = (self.data or {}).get("collections", [])
        keep = self.colls.selection()
        self.colls.delete(*self.colls.get_children())
        for c in colls:
            members = ", ".join(c["member_names"]) if not c["builtin"] else "every SEM csv (%d)" % len(c["members"])
            self.colls.insert("", "end", iid=str(c["id"]), text=c["name"] + (" (built in)" if c["builtin"] else ""),
                              values=(members, "" if c["n_wafers"] is None else c["n_wafers"],
                                      "" if c["n_dies"] is None else "{:,}".format(c["n_dies"])))
        keep = [k for k in keep if self.colls.exists(k)]
        if keep:
            self.colls.selection_set(keep)
        # W3-ui-tabs-f: as tall as its rows (2 to 5), so that Details above takes the free height
        h = max(1, min(len(colls), COLLS_MAX_ROWS))
        if int(self.colls.cget("height")) != h:
            self.colls.configure(height=h)
        self._collection_buttons()

    def _collection(self, name: Optional[str] = None) -> Optional[Dict[str, Any]]:
        colls = (self.data or {}).get("collections", [])
        if name is not None:
            for c in colls:
                if c["name"] == name:
                    return c
            raise KeyError("no SEM collection %r" % name)
        sel = self.colls.selection()
        return next((c for c in colls if str(c["id"]) == (sel[0] if sel else None)), None)

    def _collection_buttons(self) -> None:
        c = self._collection()
        st = ["!disabled"] if c is not None and not c["builtin"] else ["disabled"]
        for b in (self.rename_btn, self.members_btn, self.delcoll_btn):
            b.state(st)

    def _collection_tip(self, e: Any) -> Optional[str]:
        iid = self.colls.identify_row(e.y)
        c = next((c for c in (self.data or {}).get("collections", []) if str(c["id"]) == iid), None)
        if c is None:
            return None
        return "%s: %s" % (c["name"], ", ".join(c["member_names"]) or "no csv")

    def _use_collection(self) -> None:
        c = self._collection()
        if c is not None:
            from semlab.ui.project import collection_key
            self.app.state.set(sem_dataset=collection_key(c["id"]))

    def selected_sem_ids(self) -> List[int]:
        """The SEM csv rows selected in the Files table (dataset ids, in table order)."""
        if self.data is None:
            return []
        c = self.data["files"]
        out = []
        for r in self.table.selection():
            i = self._rows_idx[r] if r < len(self._rows_idx) else None
            if i is not None and c["kind"][i] == "sem_csv" and c["dataset"][i] is not None:
                out.append(int(c["dataset"][i]))
        return out

    def _collection_changed(self, what: str, done: str) -> Any:
        def ok(cid: Any) -> None:
            self.app.tables.drop(0)          # every collection's prepared table (and no csv's)
            self._say(done, "ok")
            self.reload()
            self.app.bus.publish("datasets", kind="sem")
        return ok

    def _submit_collection(self, what: str, cid: Optional[int], name: Optional[str], ids: Optional[List[int]],
                           done: str) -> None:
        self.submit(_collection_job, self.app.ws, what, cid, name, ids, name="SEM collection", view="collection",
                    on_done=self._collection_changed(what, done),
                    on_error=lambda exc, t: self._say("Not done: %s" % exc, "error"))

    def act_group_collection(self, name: Optional[str] = None, ids: Optional[Sequence[int]] = None) -> bool:
        """Group as collection...: the selected SEM csv rows under a name the user gives."""
        ids = list(ids) if ids is not None else self.selected_sem_ids()
        if len(ids) < 1:
            self._say("Select the SEM csv rows of the collection in Files first (Ctrl+click for several).", "warn")
            return False
        if name is None:
            name = self.app.ask_string("Group as collection", "Name of the collection of %d csv:" % len(ids))
        if not name or not str(name).strip():
            return False
        self._submit_collection("create", None, str(name).strip(), ids, "Collection %s made of %d csv" % (name, len(ids)))
        return True

    def act_rename_collection(self, name: Optional[str] = None, new: Optional[str] = None) -> bool:
        c = self._collection(name)
        if c is None or c["builtin"]:
            return False
        if new is None:
            new = self.app.ask_string("Rename collection", "New name:", c["name"])
        if not new or not str(new).strip():
            return False
        self._submit_collection("rename", c["id"], str(new).strip(), None, "Collection renamed to %s" % new)
        return True

    def act_set_collection_members(self, name: Optional[str] = None, ids: Optional[Sequence[int]] = None) -> bool:
        """Edit members: the collection takes the SEM csv rows selected in Files."""
        c = self._collection(name)
        if c is None or c["builtin"]:
            return False
        ids = list(ids) if ids is not None else self.selected_sem_ids()
        if not ids:
            self._say("Select the csv rows the collection should hold in Files, then Edit members.", "warn")
            return False
        self._submit_collection("members", c["id"], None, ids, "Collection %s now holds %d csv" % (c["name"], len(ids)))
        return True

    def act_delete_collection(self, name: Optional[str] = None, confirm: Optional[bool] = None) -> bool:
        c = self._collection(name)
        if c is None or c["builtin"]:
            return False
        if not self.app.confirm("Delete collection", "Delete the collection %s? Its csv files stay." % c["name"],
                                answer=confirm):
            return False
        if self.app.state.sem_dataset is not None:
            from semlab.ui.project import collection_key
            if self.app.state.sem_dataset == collection_key(c["id"]):
                self.app.state.set(sem_dataset=None)
        self._submit_collection("delete", c["id"], None, None, "Collection %s deleted" % c["name"])
        return True

    # ------------------------------------------------------------------ the test hook

    def test_state(self) -> Dict[str, Any]:
        d = self.data or {"sources": [], "files": {"kind": []}, "tem": []}
        kinds = {}   # type: Dict[str, int]
        for k in d["files"]["kind"]:
            kinds[k] = kinds.get(k, 0) + 1
        sel = self._file(self.selected)["name"] if self.selected is not None and self.data else None
        return {"empty": not d["sources"], "sources": [{"path": s["path"], "n_files": s["n_files"]} for s in d["sources"]],
                "scanning": self.scans > 0, "files": self.table.view_len(), "files_by_kind": kinds, "kind": self.kind,
                "selected": sel, "details": self.details_kind, "roles": list(self.roles), "summary": self.summary,
                "summary_text": str(self.summary_label.cget("text")) if hasattr(self, "summary_label") else "",
                "tem_datasets": list(d["tem"]), "message": self.message, "source_lines": self.source_texts(),
                "collections": [{"name": c["name"], "members": list(c["member_names"]), "builtin": c["builtin"],
                                 "n_wafers": c["n_wafers"]} for c in d.get("collections", [])],
                "image_folder": dict(self.image_info) if self.details_kind == "image" and
                getattr(self, "image_info", None) else None,
                "unreadable": {self._file(i)["name"]: self.unreadable[self._file(i)["dataset"]]
                               for i in range(len(d["files"]["kind"]))
                               if self.data and self._file(i)["dataset"] in self.unreadable},
                "mapping_dialog": self.dialog.state() if self.dialog is not None and self.dialog.alive() else None,
                "editor": self.editor.state() if self.editor is not None and self.editor.alive() else None}

    def act_set_folder_wafer(self, lot: Optional[str] = None, wafer: Optional[str] = None) -> bool:
        info = getattr(self, "image_info", None)
        if self.details_kind != "image" or not info:
            return False
        if lot is not None:
            self.img_lot.set(lot)
        if wafer is not None:
            self.img_wafer.set(wafer)
        lot, wafer = self.img_lot.get().strip(), self.img_wafer.get().strip()
        if not lot or not wafer:
            self._say("Pick both a lot and a wafer for the folder", "warn")
            return False
        folder = info["folder"]
        sel = self.selected

        def done(_: Any) -> None:
            self._say("Images of %s belong to %s / %s" % (os.path.basename(folder.rstrip("\\/")), lot, wafer), "ok")
            if self.selected == sel and sel is not None:
                self._show_details(sel)
            self.app.bus.publish("images", folder=folder)
        self.submit(_set_folder_wafer, self.app.ws, folder, lot, wafer, name="Setting the folder's wafer",
                    view="folder", on_done=done,
                    on_error=lambda exc, t: self._say("Not set: %s" % exc, "error"))
        return True

    def act_add_folder(self, path: str) -> None:
        self.app.ask_add_folder(answer=path)

    def act_add_files(self, paths: List[str]) -> None:
        self.app.ask_add_files(answer=list(paths))

    def act_rescan(self, path: Optional[str] = None) -> None:
        srcs = (self.data or {}).get("sources", [])
        ids = [s["id"] for s in srcs if path is None or s["path"] == path]
        if ids:
            self._start_scan([], True, ids)

    def act_cancel_scan(self) -> int:
        n = 0
        for h in self.app.jobs.active_jobs():
            if h.name.startswith("Scanning"):
                h.cancel()
                n += 1
        return n

    def act_remove_source(self, path: str, confirm: Optional[bool] = None) -> None:
        s = next((s for s in (self.data or {}).get("sources", []) if s["path"] == path), None)
        if s is None:
            raise KeyError(path)
        if not self.app.confirm("Remove source", "Remove %s and its %d files from the registry? "
                                "The files themselves are not touched." % (path, s["n_files"]), answer=confirm):
            return
        self.submit(_remove_source, self.app.ws, s["id"], name="Removing a source", view="remove",
                    on_done=lambda r: (self.reload(), self.app.bus.publish("datasets", kind="sem")))

    def act_set_kind(self, kind: str) -> None:
        self.kind = kind
        if self.kinds.value != kind:
            self.kinds.set(kind)
        self._fill_files()

    def act_set_filter(self, text: str) -> None:
        self.table.set_filter(text)

    def act_select_file(self, name: str) -> None:
        c = (self.data or {}).get("files", {}).get("name", [])
        if name not in c:
            raise KeyError(name)
        i = c.index(name)
        if i not in self._rows_idx:
            self.act_set_kind("all")
        pos = self._rows_idx.index(i)
        self.table.set_filter("")
        self.table.select([pos])
        self.selected = i
        self._show_details(i)

    def act_set_role(self, column: str, role: str) -> None:
        if role not in ROLE_NAMES:
            raise KeyError(role)
        self.roles = [(c, role if c == column else r) for c, r in self.roles]
        if hasattr(self, "roles_tree") and self.roles_tree.winfo_exists():
            for k, (c, r) in enumerate(self.roles):
                self.roles_tree.item(str(k), values=(r,))

    def act_apply_roles(self) -> None:
        if self.selected is None or not self.roles:
            return
        f = self._file(self.selected)
        ds = f["dataset"]
        self.app.tables.drop(ds)
        self.submit(_apply_roles, self.app.ws, ds, list(self.roles), name="Applying roles to %s" % f["name"],
                    view="roles", on_done=lambda r: (self._say("Roles of %s applied" % f["name"], "ok"),
                                                     self.app.tables.drop(ds),
                                                     self.app.bus.publish("datasets", kind="sem")),
                    on_error=lambda exc, t: self._say(str(exc), "error"))

    def act_open_tem_dialog(self, name: str) -> Any:
        from semlab.ui.dialogs import TemMappingDialog
        c = self.data["files"]
        i = c["name"].index(name)
        if self.dialog is not None:
            self.dialog.close()
        self.dialog = TemMappingDialog(self.app, c["path"][i], c["id"][i],
                                       on_created=lambda tid, n: self._say("TEM dataset %s created" % n, "ok"))
        return self.dialog

    def act_dialog_fields(self, **fields: Any) -> None:
        self.dialog.set_fields(**fields)

    def act_dialog_create(self) -> bool:
        if self.dialog is None or not self.dialog.ok:
            return False
        self.dialog.create()
        return True

    def act_create_tem_dataset(self, name: str, dataset_name: Optional[str] = None) -> bool:
        """The dialog path end to end with the guessed mapping (call wait_idle between steps)."""
        d = self.act_open_tem_dialog(name)
        if not self.app.wait_idle():
            return False
        if dataset_name:
            d.name_var.set(dataset_name)
        return self.act_dialog_create()

    def _seed_dies(self) -> List[Any]:
        p = self.app.tables.get((self.app.state.sem_dataset, self.app.state.carearea))
        if p is None:
            return []
        w = self.app.state.wafer
        return [d for d in p.dies if w is None or (d[0], d[1]) == tuple(w)]

    def act_new_tem_by_hand(self) -> Any:
        from semlab.ui.dialogs import TemEditor
        if self.editor is not None:
            self.editor.close()
        self.editor = TemEditor(self.app, None, seed_dies=self._seed_dies())
        return self.editor

    def act_edit_tem(self, name: str) -> Any:
        from semlab.ui.dialogs import TemEditor
        t = self._tem_by_name(name)
        if self.editor is not None:
            self.editor.close()
        self.editor = TemEditor(self.app, t["id"], seed_dies=self._seed_dies())
        return self.editor

    def act_editor_add_die(self, lot: str, wafer: str, x: int, y: int) -> bool:
        return self.editor.add_die(lot, wafer, x, y)

    def act_editor_add_structure(self, name: str) -> bool:
        return self.editor.add_structure(name)

    def act_editor_paste(self, text: str, row: int = 0, col: int = 0) -> Any:
        self.editor.grid.select(row, col)
        return self.editor.grid.paste_text(text)

    def act_editor_save(self) -> None:
        self.editor.save()

    def act_editor_close(self, confirm: Optional[bool] = None) -> bool:
        return self.editor.ask_close(answer=confirm)

    def act_delete_tem(self, name: str, confirm: Optional[bool] = None) -> None:
        t = self._tem_by_name(name)
        if not self.app.confirm("Delete TEM dataset", "Delete the TEM dataset %s and its alignments?" % name,
                                answer=confirm):
            return
        self.submit(_delete_tem, self.app.ws, t["id"], name="Deleting %s" % name, view="delete",
                    on_done=lambda r: (self.app.tem_cache.drop(t["id"]), self.app.bus.publish("datasets", kind="tem")))

    def destroy(self) -> None:
        for d in (self.dialog, self.editor):
            if d is not None:
                try:
                    d.close()
                except Exception:  # noqa: BLE001
                    pass
        super(Tab, self).destroy()
