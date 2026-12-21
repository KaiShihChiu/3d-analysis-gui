"""Project > Names... and Treat as SEM csv... (ui.md section 3 "Names that differ from the defaults";
contracts 1.2 `NameMap`, `preview_names`, 1.8 `Workspace.name_map`, `save_name_map`, `set_file_kind`;
decisions D-15, D-33, D-39; acceptance B9, B10).

NamesDialog: the project's name map in three pages.
    Columns    one line per key role: the standard header and the other headers that mean it
    Features   the rules (pattern, replacement; applied in order) and the exact aliases (name in the
               file after the rules -> name in the project); "Add from two files..." (PairDialog)
    Preview    every column of a chosen csv: its role, the name it will carry, why
The "Preview on" card stays under every page: its line says what the map does to the chosen csv, and
in red the columns that would end on one name. Such a collision, in the chosen csv or in any SEM csv
of the project, blocks Save, naming both columns. Save stores the map (a thread job); the datasets it
changes are summarised again as jobs (the Registry), and every tab reads its tables again
(`App.names_saved`): training, prediction one csv at a time and the cached member facts all read
through the workspace, whose table cache key holds the map's hash (contracts 1.2).

TreatAsSemDialog: on a csv listed as "Other csv". The column -> role list with the program's guess, in the
Registry's `RoleList` (W4-ui-budgets: a drop-down on each role, F / M / I, the lines changed from the guess
marked), "Remember these names for the project" ticked; Apply is disabled, with the missing roles named, until
X position, Y position, Die X and Die Y are each set.

PairDialog: the features of two csv side by side; the ones that end on one name under the rules are
paired, the rest are paired by hand and become exact aliases of the Names dialog (saved with it).

Every read is a thread job; `page_state()` and the `act_*` methods are the test hook. Each window goes
through `app.place_window` (cloaked under test, D-18) and is never larger than the main window.
"""
import json
import os
import re
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.widgets import hscroll
from semlab.ui.widgets.card import Card, grid_card
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.tooltip import Tooltip

# role (as NameMap names it), the label the owner reads, the standard header
KEY_ROLES = [("x", "X position", "WAFERXREL"), ("y", "Y position", "WAFERYREL"), ("xindex", "Die X", "XINDEX"),
             ("yindex", "Die Y", "YINDEX"), ("lot", "Lot", "LOTID"), ("wafer", "Wafer", "WAFERID"),
             ("site", "Site", "SITE"), ("radius", "Radius", "WAFERRADIUS"),
             ("relativeid", "Relative id", "RELATIVEID"), ("carearea", "Care area", "CAREAREA")]
REQUIRED = ("x", "y", "xindex", "yindex")
ROLE_LABEL = dict((r, lab) for r, lab, _c in KEY_ROLES)
LABEL_ROLE = dict((lab, r) for r, lab, _c in KEY_ROLES)
FEATURE = "Feature"
COLUMN = "Column of the file"         # D-33: kept in the output as it is, not a feature
IGNORE = "Ignore"
ROLE_CHOICES = [lab for _r, lab, _c in KEY_ROLES] + [FEATURE, COLUMN, IGNORE]
# Treat as SEM csv shows its roles in the Registry's RoleList, whose words for the two non-key roles are these
_TO_LIST = {COLUMN: "Metadata"}
_FROM_LIST = {"Metadata": COLUMN}
PREVIEW_DELAY_MS = 150
PAGES = [("columns", "Columns"), ("features", "Features"), ("preview", "Preview")]
RED = "#b42318"


def _norm(name: Any) -> str:
    """Header names compare without regard to case and blanks (contracts 1.2; D-37's spirit)."""
    return re.sub(r"\s+", "", str(name)).upper()


def empty_names() -> Dict[str, Any]:
    return {"key_aliases": {}, "feature_rules": [], "feature_aliases": {}}


def to_map(names: Dict[str, Any]) -> Any:
    from semlab.data import NameMap
    return NameMap.from_json(json.dumps(names or empty_names()))


def names_dict(nm: Any) -> Dict[str, Any]:
    d = json.loads(nm.to_json())
    return {"key_aliases": dict(d.get("key_aliases") or {}), "feature_rules": [list(r) for r in d.get("feature_rules") or []],
            "feature_aliases": dict(d.get("feature_aliases") or {})}


def rule_error(pattern: str, replacement: str) -> str:
    """'' when the rule can be used, else why (in the owner's words)."""
    try:
        re.compile(pattern).sub(replacement, "")
    except (re.error, IndexError) as e:
        return "This pattern cannot be used: %s" % e
    return ""


def window_size(app: Any, w: int, h: int) -> str:
    """`w` x `h` (px at 100 %) but never larger than the main window (1280x775 at 150 % included)."""
    P = theme.px
    # never update_idletasks here: a Toplevel made but not yet given to place_window would be mapped,
    # uncloaked, on the owner's screen (walk2: the watcher saw "Names" at 77,77; D-18)
    try:
        rw, rh = int(app.root.winfo_width()), int(app.root.winfo_height())
    except tk.TclError:
        rw, rh = 0, 0
    W, H = P(w), P(h)
    if rw > 200:
        W = min(W, rw - P(16))
    if rh > 200:
        H = min(H, rh - P(16))
    return "%dx%d" % (W, H)


# ------------------------------------------------------------------------------------ job functions

def load_job(ctx: Any, ws: Any) -> Dict[str, Any]:
    """The stored map and the project's csv files (SEM csv, Other csv and TEM csv)."""
    nm = ws.name_map()
    files = ws.files()
    sem = ws.sem_datasets()
    ds_of = {int(r.file_id): int(r.id) for r in sem.itertuples()} if len(sem) else {}
    ds_name = {int(r.id): str(r.name) for r in sem.itertuples()} if len(sem) else {}
    rows = []
    for r in files.itertuples():
        kind, path = str(r.kind), str(r.path)
        if kind not in ("sem_csv", "other_csv", "tem_csv") or not path.lower().endswith(".csv"):
            continue
        if str(r.status) == "missing":
            continue
        rows.append({"id": int(r.id), "name": str(r.name), "path": path, "kind": kind,
                     "folder": os.path.basename(str(r.folder).rstrip("\\/")), "dataset": ds_of.get(int(r.id)),
                     "dataset_name": ds_name.get(ds_of.get(int(r.id), -1), "")})
    names = [f["name"] for f in rows]
    for f in rows:
        f["label"] = f["name"] if names.count(f["name"]) == 1 else "%s  (%s)" % (f["name"], f["folder"])
    order = {"sem_csv": 0, "other_csv": 1, "tem_csv": 2}
    rows.sort(key=lambda f: (order.get(f["kind"], 3), f["label"].lower()))
    return {"names": names_dict(nm), "files": rows}


def head_job(ctx: Any, path: str) -> Dict[str, Any]:
    """The header and the first 50 rows of a csv, as read (no name map)."""
    from semlab.data import sniff_csv
    s = sniff_csv(path, n_rows=50)
    return {"path": path, "columns": [str(c) for c in s.columns], "sample": s.preview, "kind": s.kind,
            "reason": s.reason}


def preview_rows(columns: Sequence[str], sample: Any, names: Dict[str, Any]) -> Dict[str, Any]:
    """What the map makes of a csv's columns: rows (column, role label, project name, why), the
    collisions [(name, [columns])], the key roles found, the required ones missing. Reads no file."""
    from semlab.data import preview_names
    try:
        df = preview_names(list(columns), to_map(names), sample)
    except Exception as exc:  # noqa: BLE001 - a bad rule is said in the dialog
        return {"error": str(exc), "rows": [], "collisions": [], "keys": {}, "missing": list(REQUIRED),
                "n_features": 0, "n_renamed": 0, "n_columns": 0}
    rows, by_name, keys = [], {}, {}
    n_feat = n_ren = n_col = 0
    for column, role, project, note in df.itertuples(index=False, name=None):
        column, role, project, note = str(column), str(role or ""), str(project), str(note or "")
        if role:
            keys[role] = column
            why = "the standard name" if not note else "another name for this key"
            rows.append([column, ROLE_LABEL.get(role, role), project, why])
            continue
        if note.startswith("not numeric"):
            n_col += 1
            rows.append([column, COLUMN, column, "text: kept as it is, no feature (D-33)"])
            continue
        n_feat += 1
        by_name.setdefault(project, []).append(column)
        if project != column:
            n_ren += 1
        why = note
        if note.startswith("collision"):
            why = ""
        elif note:
            why = note.replace("alias", "exact alias")
        rows.append([column, FEATURE, project, why])
    collisions = [(n, cols) for n, cols in by_name.items() if len(cols) > 1]
    clash = dict((c, n) for n, cols in collisions for c in cols)
    for r in rows:
        if r[0] in clash:
            others = [c for c in by_name[clash[r[0]]] if c != r[0]]
            r[3] = "same name as %s: change a rule or an alias" % ", ".join(others)
    return {"error": "", "rows": rows, "collisions": collisions, "keys": keys,
            "missing": [k for k in REQUIRED if k not in keys], "n_features": n_feat, "n_renamed": n_ren,
            "n_columns": n_col}


def preview_job(ctx: Any, columns: Sequence[str], sample: Any, names: Dict[str, Any]) -> Dict[str, Any]:
    return preview_rows(columns, sample, names)


def collision_words(name: str, cols: Sequence[str], where: str = "") -> str:
    both = " and ".join(cols) if len(cols) == 2 else ", ".join(cols[:-1]) + " and " + cols[-1]
    return "%s%s would all be called %s" % (where + ": " if where else "", both, name) if len(cols) > 2 else \
        "%s%s would both be called %s" % (where + ": " if where else "", both, name)


def save_job(ctx: Any, ws: Any, names: Dict[str, Any], files: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Store the map unless it makes two columns of a SEM csv end on one name (then nothing is stored
    and `blocked` names them). Returns the csv the map registers and those it marks for reload."""
    from semlab.data import DataError, sniff_csv
    nm = to_map(names)
    try:
        nm.check()
    except DataError as e:
        return {"blocked": [str(e)], "registered": [], "reload": []}
    blocked = []
    for k, f in enumerate(files):
        if f["kind"] == "tem_csv":
            continue
        ctx.check()
        ctx.progress(0.6 * k / max(1, len(files)), "Checking %s" % f["name"])
        s = sniff_csv(f["path"], n_rows=50, names=nm)
        if f["kind"] != "sem_csv" and s.kind != "sem_csv":
            continue          # not read as a SEM csv: its columns are never features
        p = preview_rows(s.columns, s.preview, names)
        if p["error"]:
            return {"blocked": [p["error"]], "registered": [], "reload": []}
        blocked += [collision_words(n, cols, f["label"]) for n, cols in p["collisions"]]
    if blocked:
        return {"blocked": blocked, "registered": [], "reload": []}
    before = ws.files()
    kinds = {int(r.id): str(r.kind) for r in before.itertuples()}
    sem = ws.sem_datasets()
    had = {int(r.id) for r in sem.itertuples() if r.n_rows is not None and r.n_rows == r.n_rows}
    ctx.progress(0.7, "Storing the names")
    ws.save_name_map(nm)
    after = ws.files()
    registered = [str(r.name) for r in after.itertuples()
                  if str(r.kind) == "sem_csv" and kinds.get(int(r.id)) not in (None, "sem_csv")]
    sem2 = ws.sem_datasets()
    reload = [str(r.name) for r in sem2.itertuples() if int(r.id) in had and (r.n_rows is None or r.n_rows != r.n_rows)]
    return {"blocked": [], "registered": registered, "reload": reload}


def save_words(r: Dict[str, Any]) -> str:
    parts = []
    if r["registered"]:
        n = len(r["registered"])
        parts.append("%d csv now read as SEM csv (%s)" % (n, ", ".join(r["registered"][:3]) + (", ..." if n > 3 else "")))
    if r["reload"]:
        n = len(r["reload"])
        parts.append("%d SEM csv read again with the new names (%s)" % (
            n, ", ".join(r["reload"][:3]) + (", ..." if n > 3 else "")))
    return "Names saved" + (": " + "; ".join(parts) if parts else "; no csv changes its names") + "."


# ------------------------------------------------------------------------------------ the Names dialog

class NamesDialog(object):
    def __init__(self, app: Any, csv: Optional[str] = None) -> None:
        self.app = app
        self.data = None                  # type: Optional[Dict[str, Any]]
        self.names = empty_names()        # the map being edited (not stored until Save)
        self.stored = empty_names()
        self.files = []                   # type: List[Dict[str, Any]]
        self.want_csv = csv
        self.head = None                  # type: Optional[Dict[str, Any]]
        self.preview = None               # type: Optional[Dict[str, Any]]
        self.page = "columns"
        self.message = ""
        self.blocked = []                 # type: List[str]
        self.saved = None                 # type: Optional[Dict[str, Any]]
        self.saving = False
        self.pair = None                  # type: Optional[PairDialog]
        self._after = None                # type: Any
        P = theme.px
        size = window_size(app, 900, 600)           # before the Toplevel exists (D-18)
        top = self.top = tk.Toplevel(app.root)
        top.title("Names")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(1, weight=1)
        pad = P(8)
        bar = ttk.Frame(top)
        bar.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        self.pages = Segmented(bar, PAGES, value="columns", on_change=self.act_set_page)
        self.pages.pack(side="left")
        self.intro = ttk.Label(bar, text="Told once for the project; every csv is then read with these names.",
                               style="Muted.TLabel")
        self.intro.pack(side="left", padx=(P(10), 0))
        self.body = ttk.Frame(top)
        self.body.grid(row=1, column=0, sticky="nsew", padx=pad, pady=(theme.px(theme.CARD_GAP), 0))
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(0, weight=1)
        self._build_columns()
        self._build_features()
        # the preview card: under every page (its one line), the whole table on the Preview page
        pv = self.pv_card = Card(top, "Preview on")
        pv.grid(row=2, column=0, sticky="nsew", padx=pad, pady=(theme.px(theme.CARD_GAP), 0))
        self.csv_var = tk.StringVar()
        self.csv_cb = ttk.Combobox(pv.head, textvariable=self.csv_var, state="readonly", width=34)
        self.csv_cb.pack(side="left", padx=(P(8), 0))
        self.csv_cb.bind("<<ComboboxSelected>>", lambda e: self.act_preview_on(self.csv_var.get()))
        pv.body.columnconfigure(0, weight=1)
        self.pv_line = ttk.Label(pv.body, text="Reading the project's csv files...", justify="left")
        self.pv_line.grid(row=0, column=0, sticky="ew")
        self._wrap(self.pv_line, pv.body)
        self.pv_host = hscroll.host(pv.body)        # W15 L: the bar under every list of the dialog
        self.pv_tree = ttk.Treeview(self.pv_host, columns=("role", "name", "why"), show="tree headings", height=6,
                                    selectmode="browse")
        # sums to 630 so every column shows at 1280x775 and 150 % (walk3 c2 cut "Why" at 770)
        for c, t, w in (("#0", "Column in the file", 140), ("role", "Role", 110), ("name", "Name in the project", 150),
                        ("why", "Why", 230)):
            self.pv_tree.heading(c, text=t, anchor="w")
            self.pv_tree.column(c, width=P(w), stretch=(c == "why"))
        self.pv_tree.tag_configure("clash", foreground=RED)
        self.pv_tree.tag_configure("renamed", foreground="#1d4ed8")
        hscroll.seal(self.pv_host, self.pv_tree)
        self.pv_scroll = ttk.Scrollbar(pv.body, orient="vertical", command=self.pv_tree.yview)
        self.pv_tree.configure(yscrollcommand=self.pv_scroll.set)
        self.pv_tip = Tooltip(self.pv_tree, self._pv_tip)
        low = ttk.Frame(top)
        low.grid(row=3, column=0, sticky="ew", padx=pad, pady=(P(6), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text="", style="Muted.TLabel", justify="left")
        self.msg.grid(row=0, column=0, sticky="ew")
        self._wrap(self.msg, low, less=P(200))
        self.save_btn = ttk.Button(low, text="Save", style="Accent.TButton", command=self.act_save, width=-4)
        self.save_btn.grid(row=0, column=1, sticky="e", padx=(P(6), 0))
        ttk.Button(low, text="Close", command=self.close, width=-4).grid(row=0, column=2, sticky="e", padx=(P(4), 0))
        self._show_page()
        self.app.jobs.submit(load_job, app.ws, name="Reading the project's names", key="names.load",
                             on_done=self._loaded, on_error=lambda exc, t: self._say(str(exc), True))

    # ------------------------------------------------------------------ layout
    def _wrap(self, label: Any, host: Any, less: int = 0) -> None:
        def fit(e: Any = None) -> None:
            w = max(theme.px(160), int(host.winfo_width()) - less - theme.px(4))
            if abs(w - int(getattr(label, "_wrapped", 0))) > 4:
                label._wrapped = w
                label.configure(wraplength=w)
        host.bind("<Configure>", fit, add="+")

    def _build_columns(self) -> None:
        P = theme.px
        c = self.col_card = Card(self.body, "Key columns: other header names that mean each key")
        b = c.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(0, weight=1)
        self.key_host = hscroll.host(b)
        self.key_tree = ttk.Treeview(self.key_host, columns=("std", "other"), show="tree headings", height=10,
                                     selectmode="browse")
        for col, t, w, st in (("#0", "Key", 120, False), ("std", "Standard header", 130, False),
                              ("other", "Other headers in your files (any case)", 300, True)):
            self.key_tree.heading(col, text=t, anchor="w")
            self.key_tree.column(col, width=P(w), stretch=st)
        hscroll.seal(self.key_host, self.key_tree)
        self.key_host.grid(row=0, column=0, columnspan=4, sticky="nsew")
        self.key_tree.bind("<<TreeviewSelect>>", lambda e: self._key_picked())
        self.key_of_label = ttk.Label(b, text="Other headers of the key picked above")
        self.key_of_label.grid(row=1, column=0, sticky="w", pady=(P(6), 0))
        self.key_var = tk.StringVar()
        self.key_entry = ttk.Entry(b, textvariable=self.key_var)
        self.key_entry.grid(row=2, column=0, sticky="ew")
        self.key_entry.bind("<Return>", lambda e: self.act_set_key_aliases())
        ttk.Button(b, text="Set", command=lambda: self.act_set_key_aliases(), width=-4).grid(row=2, column=1, padx=(P(4), 0))
        self.key_hint = ttk.Label(b, text="Pick a key above; separate several names with commas.", style="Muted.TLabel")
        self.key_hint.grid(row=3, column=0, columnspan=4, sticky="w")

    def _build_features(self) -> None:
        P = theme.px
        f = self.feat_frame = ttk.Frame(self.body)
        f.columnconfigure(0, weight=3)
        f.columnconfigure(1, weight=2)
        f.rowconfigure(0, weight=1)
        rc = self.rule_card = grid_card(Card(f, "Rules, in order (then the aliases)"), 0, 0, first_row=True)
        rc.add_action("Add from two files...", lambda: self.act_pair())
        b = rc.body
        b.columnconfigure(1, weight=1)
        b.rowconfigure(0, weight=1)
        self.rule_host = hscroll.host(b)
        self.rule_tree = ttk.Treeview(self.rule_host, columns=("rep",), show="tree headings", height=4,
                                      selectmode="browse")
        self.rule_tree.heading("#0", text="Pattern (regular expression)", anchor="w")
        self.rule_tree.heading("rep", text="Replaced by", anchor="w")
        self.rule_tree.column("#0", width=P(200), stretch=True)
        self.rule_tree.column("rep", width=P(110), stretch=True)
        hscroll.seal(self.rule_host, self.rule_tree)
        self.rule_host.grid(row=0, column=0, columnspan=3, sticky="nsew")
        self.rule_tree.bind("<<TreeviewSelect>>", lambda e: self._rule_picked())
        self.pat_var, self.rep_var = tk.StringVar(), tk.StringVar()
        ttk.Label(b, text="Pattern").grid(row=1, column=0, sticky="w", pady=(P(4), 0))
        ttk.Entry(b, textvariable=self.pat_var).grid(row=1, column=1, columnspan=2, sticky="ew", pady=(P(4), 0))
        ttk.Label(b, text="Replaced by").grid(row=2, column=0, sticky="w", padx=(0, P(6)))
        ttk.Entry(b, textvariable=self.rep_var).grid(row=2, column=1, columnspan=2, sticky="ew")
        rb = ttk.Frame(b)
        rb.grid(row=3, column=0, columnspan=3, sticky="w", pady=(P(4), 0))
        for k, (t, fn) in enumerate((("Add", lambda: self.act_add_rule()), ("Remove", lambda: self.act_remove_rule()),
                                     ("Up", lambda: self.act_move_rule(-1)))):
            ttk.Button(rb, text=t, command=fn, width=-4).grid(row=0, column=k, padx=(0, P(4)))
        # one line at 150 % (walk3 c2: two-line hints left the lists one row high)
        self.rule_why = ttk.Label(b, text="Example: ^M1_ replaced by nothing drops that prefix.",
                                  style="Muted.TLabel", justify="left")
        self.rule_why.grid(row=4, column=0, columnspan=3, sticky="ew")
        self._wrap(self.rule_why, b)
        ac = self.alias_card = grid_card(Card(f, "Exact aliases"), 0, 1, first_row=True, first_col=False)
        b = ac.body
        b.columnconfigure(1, weight=1)
        b.rowconfigure(0, weight=1)
        self.alias_host = hscroll.host(b)
        self.alias_tree = ttk.Treeview(self.alias_host, columns=("to",), show="tree headings", height=4,
                                       selectmode="browse")
        self.alias_tree.heading("#0", text="In the file", anchor="w")
        self.alias_tree.heading("to", text="In the project", anchor="w")
        self.alias_tree.column("#0", width=P(120), stretch=True)
        self.alias_tree.column("to", width=P(120), stretch=True)
        hscroll.seal(self.alias_host, self.alias_tree)
        self.alias_host.grid(row=0, column=0, columnspan=2, sticky="nsew")
        self.alias_tree.bind("<<TreeviewSelect>>", lambda e: self._alias_picked())
        self.from_var, self.to_var = tk.StringVar(), tk.StringVar()
        ttk.Label(b, text="In the file").grid(row=1, column=0, sticky="w", pady=(P(4), 0), padx=(0, P(6)))
        ttk.Entry(b, textvariable=self.from_var).grid(row=1, column=1, sticky="ew", pady=(P(4), 0))
        ttk.Label(b, text="In the project").grid(row=2, column=0, sticky="w", padx=(0, P(6)))
        ttk.Entry(b, textvariable=self.to_var).grid(row=2, column=1, sticky="ew")
        ab = ttk.Frame(b)
        ab.grid(row=3, column=0, columnspan=2, sticky="w", pady=(P(4), 0))
        ttk.Button(ab, text="Add", command=lambda: self.act_add_alias(), width=-4).grid(row=0, column=0, padx=(0, P(4)))
        ttk.Button(ab, text="Remove", command=lambda: self.act_remove_alias(), width=-4).grid(row=0, column=1)
        self.alias_why = ttk.Label(b, text="Matched after the rules.", style="Muted.TLabel",
                                   justify="left")
        self.alias_why.grid(row=4, column=0, columnspan=2, sticky="ew")
        self._wrap(self.alias_why, b)

    def _show_page(self) -> None:
        for w in (self.col_card, self.feat_frame):
            w.grid_remove()
        big = self.page == "preview"
        if self.page == "columns":
            self.col_card.grid(row=0, column=0, sticky="nsew")
        elif self.page == "features":
            self.feat_frame.grid(row=0, column=0, sticky="nsew")
        if big:
            self.body.grid_remove()
            self.top.rowconfigure(1, weight=0)
            self.top.rowconfigure(2, weight=1)
            self.pv_card.body.rowconfigure(1, weight=1)
            self.pv_host.grid(row=1, column=0, sticky="nsew", pady=(theme.px(6), 0))
            self.pv_scroll.grid(row=1, column=1, sticky="ns", pady=(theme.px(6), 0))
        else:
            self.body.grid()
            self.top.rowconfigure(1, weight=1)
            self.top.rowconfigure(2, weight=0)
            self.pv_card.body.rowconfigure(1, weight=0)
            self.pv_host.grid_remove()
            self.pv_scroll.grid_remove()

    # ------------------------------------------------------------------ data
    def _loaded(self, d: Dict[str, Any]) -> None:
        self.data = d
        self.names = json.loads(json.dumps(d["names"]))
        self.stored = json.loads(json.dumps(d["names"]))
        self.files = [f for f in d["files"] if f["kind"] != "tem_csv"] + [f for f in d["files"] if f["kind"] == "tem_csv"]
        self.csv_cb.configure(values=[f["label"] for f in self.files])
        self._fill_keys()
        self._fill_rules()
        self._fill_aliases()
        pick = self._wanted(self.want_csv)
        if pick is None:   # the first csv the project cannot read as it stands, else the first SEM csv
            pick = next((f for f in self.files if f["kind"] == "other_csv"), None) or (self.files[0] if self.files else None)
        if pick is not None:
            self.act_preview_on(pick["label"])
        else:
            self.pv_line.configure(text="The project has no csv file yet.")

    def _fill_keys(self) -> None:
        sel = self.key_tree.selection()
        self.key_tree.delete(*self.key_tree.get_children())
        ka = self.names["key_aliases"]
        shown = []
        for r, lab, canon in KEY_ROLES:
            vals = (canon, ", ".join(ka.get(r, [])))
            self.key_tree.insert("", "end", iid=r, text=lab + (" *" if r in REQUIRED else ""), values=vals)
            shown.append((lab + " *", vals))
        hscroll.reset(self.key_tree)
        hscroll.fit_items(self.key_tree, shown, grow="other")
        if sel and self.key_tree.exists(sel[0]):
            self.key_tree.selection_set(sel)

    def _fill_rules(self) -> None:
        self.rule_tree.delete(*self.rule_tree.get_children())
        shown = []
        for k, (p, r) in enumerate(self.names["feature_rules"]):
            self.rule_tree.insert("", "end", iid=str(k), text=p, values=(r if r else "(nothing)",))
            shown.append((p, (r if r else "(nothing)",)))
        hscroll.reset(self.rule_tree)
        hscroll.fit_items(self.rule_tree, shown, grow="rep")

    def _fill_aliases(self) -> None:
        self.alias_tree.delete(*self.alias_tree.get_children())
        shown = []
        for a, b in sorted(self.names["feature_aliases"].items()):
            self.alias_tree.insert("", "end", iid="a:" + a, text=a, values=(b,))
            shown.append((a, (b,)))
        hscroll.reset(self.alias_tree)
        hscroll.fit_items(self.alias_tree, shown, grow="to")

    def _key_picked(self) -> None:
        sel = self.key_tree.selection()
        if sel:
            self.key_of_label.configure(text="Other headers of %s (%s)" % (ROLE_LABEL[sel[0]], dict(
                (r, c) for r, _l, c in KEY_ROLES)[sel[0]]))
            self.key_var.set(", ".join(self.names["key_aliases"].get(sel[0], [])))

    def _rule_picked(self) -> None:
        sel = self.rule_tree.selection()
        if sel:
            p, r = self.names["feature_rules"][int(sel[0])]
            self.pat_var.set(p)
            self.rep_var.set(r)

    def _alias_picked(self) -> None:
        sel = self.alias_tree.selection()
        if sel:
            a = sel[0][2:]
            self.from_var.set(a)
            self.to_var.set(self.names["feature_aliases"].get(a, ""))

    def _file(self, label: str) -> Optional[Dict[str, Any]]:
        return next((f for f in self.files if f["label"] == label or f["name"] == label), None)

    def _wanted(self, csv: Any) -> Optional[Dict[str, Any]]:
        """The file `csv` names: a SEM dataset id, a path, a dataset name, a label or a file name."""
        if csv is None or csv == "":
            return None
        if isinstance(csv, int):
            return next((f for f in self.files if f["dataset"] == csv), None)
        c = str(csv)
        for test in (lambda f: os.path.normcase(f["path"]) == os.path.normcase(c), lambda f: f["dataset_name"] == c,
                     lambda f: f["label"] == c, lambda f: f["name"] == c):
            hit = next((f for f in self.files if test(f)), None)
            if hit is not None:
                return hit
        return None

    def _changed(self) -> None:
        """An edit: the preview follows after a short pause (one job; the latest wins)."""
        self.saved = None
        self.blocked = []
        if self._after is not None:
            try:
                self.top.after_cancel(self._after)
            except tk.TclError:
                pass
            self.app.release("names.preview")
        self._after = self.top.after(PREVIEW_DELAY_MS, self._run_preview)
        self.app.hold("names.preview", self._after)
        self._say("Not saved yet." if self.names != self.stored else "")

    def _run_preview(self) -> None:
        self._after = None
        self.app.release("names.preview")
        if self.head is None:
            return
        self.app.jobs.submit(preview_job, self.head["columns"], self.head["sample"],
                             json.loads(json.dumps(self.names)), name="Previewing the names",
                             key="names.preview_job", on_done=self._previewed)

    def _headed(self, h: Dict[str, Any]) -> None:
        self.head = h
        self._run_preview()

    def _previewed(self, p: Dict[str, Any]) -> None:
        self.preview = p
        try:
            self.pv_tree.delete(*self.pv_tree.get_children())
        except tk.TclError:
            return
        clash = {c for _n, cols in p["collisions"] for c in cols}
        shown = []
        for k, (col, role, name, why) in enumerate(p["rows"]):
            tags = ("clash",) if col in clash else (("renamed",) if role == FEATURE and name != col else ())
            self.pv_tree.insert("", "end", iid=str(k), text=col, values=(role, name, why), tags=tags)
            shown.append((col, (role, name, why)))
        hscroll.reset(self.pv_tree)
        hscroll.fit_items(self.pv_tree, shown, grow="why")
        self.pv_line.configure(text=self.preview_text(), style="CardError.TLabel" if self._red() else "Card.TLabel")
        self._buttons()

    def _red(self) -> bool:
        p = self.preview or {}
        return bool(p.get("error") or p.get("collisions") or self.blocked)

    def preview_text(self) -> str:
        p = self.preview
        if p is None:
            return ""
        if p["error"]:
            return p["error"]
        f = self._file(self.csv_var.get())
        name = f["label"] if f else "this csv"
        if p["collisions"]:
            words = [collision_words(n, cols) for n, cols in p["collisions"]]
            return "%s: %s. Save is blocked until each column has a name of its own." % (name, "; ".join(words))
        keys = "the four required keys found" if not p["missing"] else \
            "not a SEM csv yet: no column for %s" % ", ".join(ROLE_LABEL[k] for k in p["missing"])
        renamed = "%d of %d features renamed" % (p["n_renamed"], p["n_features"])
        cols = "; %d column%s of the file kept as %s" % (p["n_columns"], "" if p["n_columns"] == 1 else "s",
                                                        "it is" if p["n_columns"] == 1 else "they are") \
            if p["n_columns"] else ""
        return "%s: %s; %s%s." % (name, keys, renamed, cols)

    def _pv_tip(self, e: Any) -> Optional[str]:
        iid = self.pv_tree.identify_row(e.y)
        if not iid or self.preview is None:
            return None
        col, role, name, why = self.preview["rows"][int(iid)]
        return "%s -> %s (%s)%s" % (col, name, role, (": " + why) if why else "")

    def _buttons(self) -> None:
        ok = not self._red() and not self.saving and self.data is not None
        try:
            self.save_btn.state(["!disabled"] if ok else ["disabled"])
        except tk.TclError:
            pass

    def _say(self, text: str, error: bool = False) -> None:
        self.message = text
        try:
            self.msg.configure(text=text, style="Error.TLabel" if error else "Muted.TLabel")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ actions (the test hook)
    def act_set_page(self, page: str) -> None:
        self.page = page
        if self.pages.value != page:
            self.pages.set(page)
        self._show_page()

    def act_preview_on(self, csv: Any) -> bool:
        f = self._wanted(csv)
        if f is None:
            return False
        self.csv_var.set(f["label"])
        self.head = None
        self.pv_line.configure(text="Reading %s..." % f["label"], style="Card.TLabel")
        self.app.jobs.submit(head_job, f["path"], name="Reading the header of %s" % f["name"], key="names.head",
                             on_done=self._headed, on_error=lambda exc, t: self.pv_line.configure(text=str(exc)))
        return True

    def act_set_key_aliases(self, role: Optional[str] = None, text: Optional[str] = None) -> bool:
        if role is None:
            sel = self.key_tree.selection()
            if not sel:
                self._say("Pick a key in the list first.", True)
                return False
            role = sel[0]
        role = LABEL_ROLE.get(role, role)
        if text is None:
            text = self.key_var.get()
        canon = dict((r, c) for r, _l, c in KEY_ROLES)[role]
        seen, out = set(), []
        for part in str(text).split(","):
            n = part.strip()
            if not n or _norm(n) == _norm(canon) or _norm(n) in seen:
                continue          # the standard name is always known; one name whatever its case
            seen.add(_norm(n))
            out.append(n)
        taken = [(r, n) for r, ns in self.names["key_aliases"].items() if r != role for n in ns if _norm(n) in seen]
        if taken:
            self._say("%s already means %s." % (taken[0][1], ROLE_LABEL.get(taken[0][0], taken[0][0])), True)
            return False
        if out:
            self.names["key_aliases"][role] = out
        else:
            self.names["key_aliases"].pop(role, None)
        self._fill_keys()
        self._changed()
        return True

    def act_add_rule(self, pattern: Optional[str] = None, replacement: Optional[str] = None) -> bool:
        p = self.pat_var.get() if pattern is None else pattern
        r = self.rep_var.get() if replacement is None else replacement
        if not p:
            self._say("Type a pattern first.", True)
            return False
        why = rule_error(p, r)
        if why:
            self._say(why, True)
            return False
        self.names["feature_rules"].append([p, r])
        self.pat_var.set("")
        self.rep_var.set("")
        self._fill_rules()
        self._changed()
        return True

    def act_remove_rule(self, index: Optional[int] = None) -> bool:
        if index is None:
            sel = self.rule_tree.selection()
            if not sel:
                return False
            index = int(sel[0])
        if 0 <= index < len(self.names["feature_rules"]):
            del self.names["feature_rules"][index]
            self._fill_rules()
            self._changed()
            return True
        return False

    def act_move_rule(self, step: int, index: Optional[int] = None) -> bool:
        if index is None:
            sel = self.rule_tree.selection()
            if not sel:
                return False
            index = int(sel[0])
        j = index + step
        rules = self.names["feature_rules"]
        if not (0 <= index < len(rules) and 0 <= j < len(rules)):
            return False
        rules[index], rules[j] = rules[j], rules[index]
        self._fill_rules()
        self.rule_tree.selection_set(str(j))
        self._changed()
        return True

    def act_add_alias(self, name: Optional[str] = None, to: Optional[str] = None) -> bool:
        a = (self.from_var.get() if name is None else name).strip()
        b = (self.to_var.get() if to is None else to).strip()
        if not a or not b:
            self._say("Type both names: the one in the file (after the rules) and the project's.", True)
            return False
        if a == b:
            self._say("The two names are the same: nothing to tell.", True)
            return False
        self.names["feature_aliases"][a] = b
        self.from_var.set("")
        self.to_var.set("")
        self._fill_aliases()
        self._changed()
        return True

    def act_remove_alias(self, name: Optional[str] = None) -> bool:
        if name is None:
            sel = self.alias_tree.selection()
            if not sel:
                return False
            name = sel[0][2:]
        if self.names["feature_aliases"].pop(name, None) is None:
            return False
        self._fill_aliases()
        self._changed()
        return True

    def add_aliases(self, pairs: Sequence[Tuple[str, str]]) -> int:
        n = 0
        for a, b in pairs:
            if a and b and a != b:
                self.names["feature_aliases"][a] = b
                n += 1
        if n:
            self._fill_aliases()
            self._changed()
            self._say("%d alias%s added from two files: not saved yet." % (n, "" if n == 1 else "es"))
        return n

    def act_pair(self) -> Any:
        """Add from two files...: the PairDialog over this dialog's unsaved names."""
        if self.pair is not None and self.pair.alive():
            return self.pair
        self.pair = PairDialog(self.app, self)
        return self.pair

    def act_save(self) -> bool:
        if self.saving or self.data is None:
            return False
        if self._red():
            self._say("Save is blocked: %s" % self.preview_text(), True)
            return False
        self.saving = True
        self._buttons()
        self._say("Checking every SEM csv and saving the names...")
        names = json.loads(json.dumps(self.names))

        def done(r: Dict[str, Any]) -> None:
            self.saving = False
            if r["blocked"]:
                self.blocked = list(r["blocked"])
                self._say("Not saved: %s. Give each column a name of its own." % "; ".join(r["blocked"][:3]), True)
                self._buttons()
                return
            self.saved = r
            self.stored = names
            text = save_words(r)
            self._say(text)
            self._buttons()
            self.app.names_saved(text)

        def failed(exc: Any, text: str) -> None:
            self.saving = False
            self._say("Not saved: %s" % exc, True)
            self._buttons()

        self.app.jobs.submit(save_job, self.app.ws, names, [f for f in self.files], name="Saving the project's names",
                             key="names.save", on_done=done, on_error=failed)
        return True

    def page_state(self) -> Dict[str, Any]:
        p = self.preview or {}
        return {"names": json.loads(json.dumps(self.names)), "stored": json.loads(json.dumps(self.stored)),
                "page": self.page, "files": [f["label"] for f in self.files], "preview_on": self.csv_var.get(),
                "preview": [list(r) for r in p.get("rows", [])], "collisions": list(p.get("collisions", [])),
                "missing": list(p.get("missing", [])), "preview_text": self.preview_text(),
                "save_enabled": "disabled" not in self.save_btn.state(), "message": self.message,
                "blocked": list(self.blocked), "saved": self.saved, "geometry": self.top.winfo_geometry(),
                "pair": self.pair.page_state() if self.pair is not None and self.pair.alive() else None}

    def alive(self) -> bool:
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        if self.pair is not None:
            self.pair.close()
        if self._after is not None:
            try:
                self.top.after_cancel(self._after)
            except tk.TclError:
                pass
            self.app.release("names.preview")
            self._after = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        if getattr(self.app, "names_dialog", None) is self:
            self.app.names_dialog = None


def open_names(app: Any, csv: Optional[str] = None) -> Optional[NamesDialog]:
    """One Names dialog at a time; `csv` (a file name) is the one the preview shows."""
    if app.ws is None:
        app.set_status("The project is not open yet.", "warn")
        return None
    old = getattr(app, "names_dialog", None)
    if old is not None and old.alive():
        if csv:
            old.act_preview_on(csv)
        return old
    app.names_dialog = NamesDialog(app, csv=csv)
    return app.names_dialog


# ------------------------------------------------------------------------------------ Add from two files

def features_of(columns: Sequence[str], sample: Any, names: Dict[str, Any]) -> List[Tuple[str, str, str]]:
    """(source, name after the rules alone, name in the project) of each feature of a csv."""
    rules_only = {"key_aliases": names.get("key_aliases") or {}, "feature_rules": names.get("feature_rules") or [],
                  "feature_aliases": {}}
    a = preview_rows(columns, sample, rules_only)
    b = preview_rows(columns, sample, names)
    proj = dict((r[0], r[2]) for r in b["rows"] if r[1] == FEATURE)
    return [(r[0], r[2], proj.get(r[0], r[2])) for r in a["rows"] if r[1] == FEATURE]


def pair_job(ctx: Any, path_a: str, path_b: str, names: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    for side, path in (("a", path_a), ("b", path_b)):
        h = head_job(ctx, path)
        ctx.check()
        out[side] = features_of(h["columns"], h["sample"], names)
    return out


class PairDialog(object):
    """The features of two csv side by side (ui.md 3 "Add from two files..."): A carries the project's
    names, B the other ones. A row is a pair "by the rules" when both end on one name, "by you" when
    paired here; the rest stand alone. "Add the pairs as aliases" gives the Names dialog an exact alias
    (B's name after the rules -> A's name) for each pair made here."""

    def __init__(self, app: Any, owner: NamesDialog) -> None:
        self.app = app
        self.owner = owner
        self.got = None             # type: Optional[Dict[str, Any]]
        self.hand = []              # type: List[Tuple[str, str]]   (B after the rules, A's project name)
        self.rows = []              # type: List[Dict[str, Any]]
        P = theme.px
        size = window_size(app, 760, 520)           # before the Toplevel exists (D-18)
        top = self.top = tk.Toplevel(app.root)
        top.title("Add from two files")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(1, weight=1)
        pad = P(8)
        fc = Card(top, "Two files")
        fc.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0))
        fc.body.columnconfigure(1, weight=1)
        labels = [f["label"] for f in owner.files if f["kind"] != "tem_csv"]
        self.a_var, self.b_var = tk.StringVar(), tk.StringVar()
        for k, (t, var) in enumerate((("Names as in", self.a_var), ("Other names in", self.b_var))):
            ttk.Label(fc.body, text=t).grid(row=k, column=0, sticky="w", padx=(0, P(6)))
            cb = ttk.Combobox(fc.body, textvariable=var, values=labels, state="readonly", width=40)
            cb.grid(row=k, column=1, sticky="ew", pady=1)
            cb.bind("<<ComboboxSelected>>", lambda e: self._read())
        sem = [f["label"] for f in owner.files if f["kind"] == "sem_csv"]
        other = [f["label"] for f in owner.files if f["kind"] == "other_csv"] or sem[1:]
        if sem:
            self.a_var.set(sem[0])
        cur = owner.csv_var.get()
        self.b_var.set(cur if cur and cur != self.a_var.get() else (other[0] if other else ""))
        pc = self.pc = Card(top, "Features side by side")
        pc.grid(row=1, column=0, sticky="nsew", padx=pad, pady=(theme.px(theme.CARD_GAP), 0))
        pc.add_action("Pair the two selected", lambda: self.act_pair_selected())
        pc.add_action("Unpair", lambda: self.act_unpair())
        b = pc.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(0, weight=1)
        self.tree_host = hscroll.host(b)
        self.tree = ttk.Treeview(self.tree_host, columns=("b", "how"), show="tree headings", height=8,
                                 selectmode="extended")
        self.tree.heading("#0", text="Names as in (A)", anchor="w")
        self.tree.heading("b", text="Other names (B)", anchor="w")
        self.tree.heading("how", text="Paired", anchor="w")
        self.tree.column("#0", width=P(200), stretch=True)
        self.tree.column("b", width=P(200), stretch=True)
        self.tree.column("how", width=P(120), stretch=False)
        self.tree.tag_configure("alone", foreground="#6b7280")
        self.tree.tag_configure("hand", foreground="#1d4ed8")
        hscroll.seal(self.tree_host, self.tree)
        self.tree_host.grid(row=0, column=0, sticky="nsew")
        sc =ttk.Scrollbar(b, orient="vertical", command=self.tree.yview)
        sc.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sc.set)
        low = ttk.Frame(top)
        low.grid(row=2, column=0, sticky="ew", padx=pad, pady=(P(6), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text="Select one name of A alone and one of B alone, then Pair.", style="Muted.TLabel")
        self.msg.grid(row=0, column=0, sticky="w")
        self.add_btn = ttk.Button(low, text="Add the pairs as aliases", style="Accent.TButton", width=-4,
                                  command=lambda: self.act_add())
        self.add_btn.grid(row=0, column=1, padx=(P(6), 0))
        ttk.Button(low, text="Close", command=self.close, width=-4).grid(row=0, column=2, padx=(P(4), 0))
        self._read()

    def _path(self, label: str) -> Optional[str]:
        f = self.owner._file(label)
        return f["path"] if f else None

    def _read(self) -> None:
        a, b = self._path(self.a_var.get()), self._path(self.b_var.get())
        if not a or not b:
            return
        self.app.jobs.submit(pair_job, a, b, json.loads(json.dumps(self.owner.names)), name="Reading two feature lists",
                             key="names.pair", on_done=self._got)

    def _got(self, d: Dict[str, Any]) -> None:
        self.got = d
        self.hand = []
        self._fill()

    def _fill(self) -> None:
        d = self.got or {"a": [], "b": []}
        hand_b = dict((bn, an) for bn, an in self.hand)
        rows = []
        b_used = set()
        for _s, _r, an in d["a"]:
            hit = next((x for x in d["b"] if x[2] == an), None)
            if hit is not None:
                rows.append({"a": an, "b": hit[0], "b_rule": hit[1], "how": "by the rules"})
                b_used.add(hit[0])
                continue
            byhand = next((x for x in d["b"] if hand_b.get(x[1]) == an), None)
            if byhand is not None:
                rows.append({"a": an, "b": byhand[0], "b_rule": byhand[1], "how": "by you"})
                b_used.add(byhand[0])
            else:
                rows.append({"a": an, "b": "", "b_rule": "", "how": "only in A"})
        for src, rule, proj in d["b"]:
            if src not in b_used:
                rows.append({"a": "", "b": src, "b_rule": rule, "how": "only in B"})
        self.rows = rows
        try:
            self.tree.delete(*self.tree.get_children())
        except tk.TclError:
            return
        for k, r in enumerate(rows):
            tag = "hand" if r["how"] == "by you" else ("alone" if r["how"].startswith("only") else "")
            self.tree.insert("", "end", iid=str(k), text=r["a"], values=(r["b"], r["how"]), tags=(tag,) if tag else ())
        hscroll.reset(self.tree)
        hscroll.fit_items(self.tree, [(r["a"], (r["b"], r["how"])) for r in rows], grow="b")
        n_rule = sum(1 for r in rows if r["how"] == "by the rules")
        n_a = sum(1 for r in rows if r["how"] == "only in A")
        n_b = sum(1 for r in rows if r["how"] == "only in B")
        self.msg.configure(text="%d paired by the rules, %d by you; %d alone in A, %d alone in B." % (
            n_rule, len(self.hand), n_a, n_b))

    def act_pair(self, a: str, b: str) -> bool:
        """Pair A's name `a` with B's column `b` (both standing alone)."""
        ra = next((r for r in self.rows if r["a"] == a and r["how"] == "only in A"), None)
        rb = next((r for r in self.rows if r["b"] == b and r["how"] == "only in B"), None)
        if ra is None or rb is None:
            self.msg.configure(text="Pick one name of A alone and one of B alone.")
            return False
        self.hand.append((rb["b_rule"], a))
        self._fill()
        return True

    def act_pair_selected(self) -> bool:
        sel = [self.rows[int(i)] for i in self.tree.selection()]
        a = [r for r in sel if r["how"] == "only in A"]
        b = [r for r in sel if r["how"] == "only in B"]
        if len(a) != 1 or len(b) != 1:
            self.msg.configure(text="Select exactly one name of A alone and one of B alone (Ctrl+click).")
            return False
        return self.act_pair(a[0]["a"], b[0]["b"])

    def act_unpair(self) -> bool:
        sel = [self.rows[int(i)] for i in self.tree.selection()]
        drop = {(r["b_rule"], r["a"]) for r in sel if r["how"] == "by you"}
        if not drop:
            return False
        self.hand = [p for p in self.hand if p not in drop]
        self._fill()
        return True

    def act_add(self) -> int:
        n = self.owner.add_aliases(list(self.hand))
        self.close()
        return n

    def page_state(self) -> Dict[str, Any]:
        return {"a": self.a_var.get(), "b": self.b_var.get(), "rows": [dict(r) for r in self.rows],
                "hand": list(self.hand), "message": str(self.msg.cget("text"))}

    def alive(self) -> bool:
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        if self.owner.pair is self:
            self.owner.pair = None


# ------------------------------------------------------------------------------------ Treat as SEM csv

_GUESS = [   # (role, header tokens without blanks, upper case; first match wins, one column per role)
    ("xindex", ("XINDEX", "DIEX", "DIE_X", "COLINDEX", "XIDX", "DIECOL", "DIECOLUMN")),
    ("yindex", ("YINDEX", "DIEY", "DIE_Y", "ROWINDEX", "YIDX", "DIEROW")),
    ("x", ("WAFERXREL", "XREL", "X_REL", "XRELATIVE", "XPOS", "WAFERX", "X_WAFER")),
    ("y", ("WAFERYREL", "YREL", "Y_REL", "YRELATIVE", "YPOS", "WAFERY", "Y_WAFER")),
    ("lot", ("LOTID", "LOT", "LOT_ID", "LOTNAME")),
    ("wafer", ("WAFERID", "WAFER", "WAFER_ID", "WAFERNO", "WAFER_NO", "WAFERNUMBER", "SLOT")),
    ("site", ("SITE", "SITEID", "FOV", "FOVID", "SITE_ID")),
    ("radius", ("WAFERRADIUS", "RADIUS", "R_WAFER", "RWAFER", "R")),
    ("relativeid", ("RELATIVEID", "POSID", "POS_ID", "RELID")),
    ("carearea", ("CAREAREA", "CARE_AREA", "LANDING", "AREA", "CA")),
]


def guess_roles(columns: Sequence[str], found: Dict[str, str], numeric: Dict[str, bool]) -> List[List[str]]:
    """[column, role label] per column: the roles the project's names find, then the header words above,
    then Feature for a column of numbers and Column of the file for one of text (D-33)."""
    role_of = dict((c, r) for r, c in found.items())
    used = set(found)
    for role, words in _GUESS:
        if role in used:
            continue
        hit = next((c for c in columns if c not in role_of and _norm(c).replace("_", "") in
                    {w.replace("_", "") for w in words}), None)
        if hit is not None:
            role_of[hit] = role
            used.add(role)
    out = []
    for c in columns:
        if c in role_of:
            out.append([c, ROLE_LABEL[role_of[c]]])
        else:
            out.append([c, FEATURE if numeric.get(c, True) else COLUMN])
    return out


def treat_read_job(ctx: Any, ws: Any, path: str) -> Dict[str, Any]:
    from semlab.data import preview_names
    h = head_job(ctx, path)
    df = preview_names(h["columns"], ws.name_map(), h["sample"])
    found, numeric = {}, {}
    for column, role, _p, note in df.itertuples(index=False, name=None):
        if role:
            found[str(role)] = str(column)
        numeric[str(column)] = not str(note or "").startswith("not numeric")
    rows = guess_roles(h["columns"], found, numeric)
    return {"path": path, "columns": h["columns"], "rows": rows, "guess": [list(r) for r in rows],
            "from_names": sorted(found)}


def roles_of(rows: Sequence[Sequence[str]]) -> Tuple[Dict[str, str], List[str], List[str], List[str]]:
    """(role -> column, features, columns of the file, the problems) of a column -> role list."""
    keys, feats, meta, why = {}, [], [], []
    for col, lab in rows:
        if lab == FEATURE:
            feats.append(col)
        elif lab == COLUMN:
            meta.append(col)
        elif lab in LABEL_ROLE:
            r = LABEL_ROLE[lab]
            if r in keys:
                why.append("%s and %s are both %s" % (keys[r], col, lab))
            else:
                keys[r] = col
    return keys, feats, meta, why


def treat_apply_job(ctx: Any, ws: Any, file_id: int, rows: List[List[str]], guess: List[List[str]],
                    remember: bool) -> Dict[str, Any]:
    """Register the csv as a SEM dataset with these roles; with `remember`, each key header that is not
    the standard name joins the project's names first, so the scan recognises the next such csv."""
    from semlab.data import ColumnRoles
    keys, feats, meta, why = roles_of(rows)
    if why:
        raise ValueError("; ".join(why))
    added = []
    if remember:
        nm = ws.name_map()
        canon = dict((r, c) for r, _l, c in KEY_ROLES)
        for role, col in keys.items():
            if _norm(col) == _norm(canon[role]):
                continue
            have = nm.key_aliases.setdefault(role, [])
            if _norm(col) not in {_norm(a) for a in have}:
                have.append(col)
                added.append("%s = %s" % (col, ROLE_LABEL[role]))
        if added:
            ws.save_name_map(nm)
    # D-33: columns the user left as the program guessed them are decided by the load over the whole
    # file; a role changed by hand is kept as given
    own = [list(r) for r in rows] != [list(r) for r in guess] or not remember
    roles = ColumnRoles(features=feats, meta=meta, **keys) if own else None
    ws.set_file_kind(int(file_id), "sem_csv", roles=roles)
    sem = ws.sem_datasets()
    hit = sem.loc[sem["file_id"] == int(file_id)]
    did = int(hit["id"].iloc[0]) if len(hit) else None
    if did is not None:
        ctx.progress(0.5, "Reading the csv")
        ws.summarise_sem(did, cancel=ctx.cancelled)
    return {"dataset": did, "name": str(hit["name"].iloc[0]) if len(hit) else "", "remembered": added,
            "by_hand": own}


class TreatAsSemDialog(object):
    def __init__(self, app: Any, file: Dict[str, Any], on_done: Optional[Callable[[Dict[str, Any]], None]] = None) -> None:
        self.app = app
        self.file = dict(file)
        self.on_done = on_done
        self.rows = []              # type: List[List[str]]
        self.guess = []             # type: List[List[str]]
        self.result = None          # type: Optional[Dict[str, Any]]
        self.message = ""
        self.applying = False
        P = theme.px
        size = window_size(app, 620, 560)           # before the Toplevel exists (D-18)
        top = self.top = tk.Toplevel(app.root)
        top.title("Treat as SEM csv")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        pad = P(8)
        c = self.card = Card(top, "Columns of %s and their roles" % file["name"])
        c.grid(row=0, column=0, sticky="nsew", padx=pad, pady=(pad, 0))
        b = c.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(1, weight=1)
        self.intro = ttk.Label(b, text="The program's guess; click a role to pick another (F, M, I: Feature, "
                                       "Metadata, Ignore). X position, Y position, Die X and Die Y are needed.",
                               style="Muted.TLabel", justify="left")
        self.intro.grid(row=0, column=0, columnspan=2, sticky="ew")
        # the Registry's column -> role list (D-44): a drop-down on each role, F / M / I, the count per role and
        # the lines changed from the guess marked; "Metadata" there is "Column of the file" here (D-33)
        from semlab.ui.widgets.rolelist import RoleList
        post = not (app.test_mode or getattr(app, "offscreen", False))
        self.role_list = RoleList(b, members=False, jobs=app.jobs, post=post, on_change=self._roles_changed)
        self.role_list.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(P(4), 0))
        self.role_list.table.columns[0].width = P(220)
        self.remember = tk.BooleanVar(value=True)
        ttk.Checkbutton(b, text="Remember these names for the project", variable=self.remember).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(P(6), 0))
        self.remember_hint = ttk.Label(b, text="The scan then reads the next csv with these headers as a SEM csv, "
                                               "with no question asked.", style="Muted.TLabel", justify="left")
        self.remember_hint.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.wrap_host = b
        low = ttk.Frame(top)
        low.grid(row=1, column=0, sticky="ew", padx=pad, pady=(P(6), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text="Reading the csv...", style="Muted.TLabel", justify="left")
        self.msg.grid(row=0, column=0, sticky="ew")
        self.apply_btn = ttk.Button(low, text="Apply roles", style="Accent.TButton", width=-4,
                                    command=lambda: self.act_apply())
        self.apply_btn.grid(row=0, column=1, padx=(P(6), 0))
        self.apply_btn.state(["disabled"])
        ttk.Button(low, text="Cancel", command=self.close, width=-4).grid(row=0, column=2, padx=(P(4), 0))

        def fit(e: Any = None) -> None:
            w = max(P(200), int(low.winfo_width()) - P(180))
            self.msg.configure(wraplength=w)
            self.intro.configure(wraplength=max(P(200), int(b.winfo_width()) - P(8)))
            self.remember_hint.configure(wraplength=max(P(200), int(b.winfo_width()) - P(8)))
        low.bind("<Configure>", fit, add="+")
        self.app.jobs.submit(treat_read_job, app.ws, file["path"], name="Reading %s" % file["name"], key="names.treat",
                             on_done=self._read, on_error=lambda exc, t: self._say(str(exc), True))

    def _read(self, d: Dict[str, Any]) -> None:
        self.rows = [list(r) for r in d["rows"]]
        self.guess = [list(r) for r in d["guess"]]
        self.role_list.set_lines([{"column": col, "role": _TO_LIST.get(lab, lab)} for col, lab in self.rows])

    def _roles_changed(self) -> None:
        """The list changed (a pick, a letter key, the guess read): the rows in this dialog's words, checked."""
        self.rows = [[col, _FROM_LIST.get(role, role)] for col, role in self.role_list.roles()]
        if hasattr(self, "apply_btn"):
            self._check()

    def missing(self) -> List[str]:
        keys, _f, _m, _w = roles_of(self.rows)
        return [ROLE_LABEL[r] for r in REQUIRED if r not in keys]

    def _check(self) -> None:
        keys, _f, _m, why = roles_of(self.rows)
        miss = self.missing()
        if why:
            self._say("%s: give one of them another role." % "; ".join(why), True)
        elif miss:
            self._say("Apply needs a column for %s." % ", ".join(miss), True)
        else:
            n_f = sum(1 for _c, lab in self.rows if lab == FEATURE)
            self._say("Ready: %d features; the key columns are %s." % (
                n_f, ", ".join("%s = %s" % (keys[r], ROLE_LABEL[r]) for r in REQUIRED)))
        ok = not why and not miss and not self.applying
        self.apply_btn.state(["!disabled"] if ok else ["disabled"])

    def _say(self, text: str, error: bool = False) -> None:
        self.message = text
        try:
            self.msg.configure(text=text, style="Error.TLabel" if error else "Muted.TLabel")
        except tk.TclError:
            pass

    def act_set_role(self, column: str, role: str) -> bool:
        """Give `column` the role (a label of ROLE_CHOICES or a NameMap role) as a pick in the list does; a key
        role taken by another column moves here, and that column becomes a Column of the file (the list's
        Metadata), its line saying so."""
        role = ROLE_LABEL.get(role, role)
        if role not in ROLE_CHOICES:
            raise KeyError(role)
        self.role_list.pick_columns([column], _TO_LIST.get(role, role))
        return True

    def act_set_remember(self, on: bool) -> None:
        self.remember.set(bool(on))

    def act_apply(self) -> bool:
        if self.applying or self.missing() or roles_of(self.rows)[3]:
            return False
        self.applying = True
        self._check()
        self._say("Registering %s as a SEM csv..." % self.file["name"])

        def done(r: Dict[str, Any]) -> None:
            self.applying = False
            self.result = r
            words = "%s is now a SEM csv" % self.file["name"]
            if r["remembered"]:
                words += "; the project now knows %s" % ", ".join(r["remembered"])
            self.app.set_status(words + ".", "ok")
            if r["remembered"]:
                self.app.names_saved(words + ".")
            if self.on_done is not None:
                self.on_done(r)
            self.close()

        def failed(exc: Any, text: str) -> None:
            self.applying = False
            self._say("Not applied: %s" % exc, True)
            self._check()

        self.app.jobs.submit(treat_apply_job, self.app.ws, int(self.file["id"]), [list(r) for r in self.rows],
                             [list(r) for r in self.guess], bool(self.remember.get()),
                             name="Registering %s as a SEM csv" % self.file["name"], key="names.treat_apply",
                             on_done=done, on_error=failed)
        return True

    def page_state(self) -> Dict[str, Any]:
        return {"file": self.file["name"], "rows": [list(r) for r in self.rows], "missing": self.missing(),
                "list": self.role_list.page_state(),
                "apply_enabled": "disabled" not in self.apply_btn.state(), "remember": bool(self.remember.get()),
                "message": self.message, "result": self.result, "geometry": self.top.winfo_geometry()}

    def alive(self) -> bool:
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        try:
            self.top.destroy()
        except tk.TclError:
            pass
