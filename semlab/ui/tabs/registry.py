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
    label_edit       D-49: the csv (file name without .csv) whose Display name cell is open for typing, or None
    label_said       the refusal said beside that cell ("" when none); `display_names()` gives every cell (tests)

test_action(...) names:
    add_folder(path)                     Add folder (the folder dialog answers `path`), scan starts
    add_files(paths)                     Add files (each file's folder becomes a non-recursive source)
    rescan(path=None)                    Rescan one source, or all
    cancel_scan()                        Cancel the running scans
    remove_source(path, confirm=True)    Remove a source
    set_kind(kind) / set_filter(text)    The kind buttons and the filter box
    select_file(name)                    Click a file row
    set_role(column, role) / apply_roles()   Change a role in the details and press Apply roles
    set_roles(columns, role) / revert_roles()   D-44: several lines take one role at once / Revert
    select_collection(name)              a collection's line in the Collections card: its role list (D-44)
    select_role_lines(columns) / open_role_picker(column)   select lines / the drop-down in place on a role
                                         (its state: role_list["picker"]; the widget semlab.ui.widgets.rolelist)
    group_collection(name=None, ids=None) / set_collection_members(name, ids=None): without ids (or name) the
                                         dialog opens (semlab.ui.widgets.groupdialog; its page_state under
                                         "group_dialog"), every SEM csv with its folder's path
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
    set_wafer_by(value, name=None)       "A wafer is" of a collection: 'dataset' (Each csv, D-45) or 'ids' (Lot +
                                         Wafer id); the collection is read again as a job
    show_wafer_by(cid)                   the context line's Lot + Wafer id...: the collection selected, nothing set
    assign_tem(name=None, tem_id=None)   Assign to csv... (semlab.ui.widgets.temassign; page_state under
                                         "assign_dialog")
    add_tem_file(path=None, name=None)   Add file...: the mapping dialog adds a file to the dataset
    editor_add_die(..., csv=None) / editor_set_csv(rows, csv)   the editor's DATASET per die (D-42)

    edit_label(name=None, row=None) / type_label(text) / store_label() / cancel_label()   D-49: the Files table's
                                         Display name cell of a SEM csv opened in place (double click or F2), typed,
                                         Enter (Workspace.set_sem_label; a refusal stays beside the cell), Esc
    names(csv=None)                      Names... (Project menu, SEM csv details, Other csv details): the dialog
    treat_as_sem(name)                   Treat as SEM csv... on an Other csv: the column -> role dialog
                                         (its page_state under "treat_dialog"; the Names dialog's under
                                         "names_dialog"; both in semlab.ui.widgets.names)

test_state()["collections"]: [{"name", "members" (csv names), "builtin", "n_wafers", "wafer_by"}], "All SEM csv"
first; tem_datasets [{..., "assigned"}] ("-> csv", "N csv", "not assigned"); role_list["seen"] the whole lines
on screen (at least 6 at 1280x775 at 100 %, 12 at 2048x1152 at 125 %: `_roles_room`), files_seen the Files table's
whole rows on screen (at least 3 / 6), wide whether Details stands beside Files (a tab from WIDE_MIN px at 100 %);
role_list lines carry "proposed" (E-337: the scan's roles of a csv not read whole yet, "as scanned").
D-44 keys (the Path cells as drawn come from path_cells(), not test_state: the stall test polls
test_state every 2 ms and a cell per file cost 0.3 ms of each poll): role_list (RoleList.page_state of the details, a csv's
or a collection's), apply_enabled, roles_note, collection_details {"name", "read", "ms", "members"} (a
collection selected in the Collections card shows its members' columns), collection_result (the last
collection Apply: changed, left [(csv, why)], same).
"""
import os
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.project import WAFER_BY_WORDS
from semlab.ui.tabs.base import TabBase
from semlab.ui.tabs.folderpane import csv_choices, link_folders
from semlab.ui.widgets.card import Card, grid_card
from semlab.ui.widgets.hscroll import fit_tree, follow_height, host, seal
from semlab.ui.widgets.rolelist import KEY_NAMES, MIXED, REQUIRED_NAMES, ROLE_NAMES, RoleList
from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.splitter import Splitter
from semlab.ui.widgets.tooltip import Tooltip
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable

COLLS_MAX_ROWS = 5
DETAILS_MIN = 92         # px at 100 %: the Details card keeps its title and two rows of the role list
# px at 100 %: from this tab height the Collections card's layouts note stands whole (E-408); below it one line.
# Between the walk's tabs: 613 real px at 1280x775 at 125 % (short: 560 is 700 there) and 646 at 1280x775 at 100 %
COLL_NOTE_WHOLE_HEIGHT = 560
# W5-ui-meta-filter (main's reading of W5-ui-wafer-by walk2, which replaced walk6's 8 and 14 lines: the Files table
# had kept one row): with a SEM csv or a collection selected, at 1280x775 at 100 % Files keeps at least 3 rows and the
# role list shows at least 6 lines; at 2048x1152 at 125 % at least 6 rows and 12 lines (the tab is about 620 px high
# at 1280x775 and 100 %, 967 at 2048x1152 and 125 %: walk2 of W5-ui-wafer-by)
ROLES_LINES_SHORT = 6
ROLES_LINES_TALL = 12
FILES_ROWS_SHORT = 3
FILES_ROWS_TALL = 6
ROLES_TALL_TAB = 700     # px at 100 %: a tab at least this high is the tall one (walk1: 621 at 1280x775)
# a tab at least this wide (px at 100 %) lays Sources | Files | Details side by side over Collections and TEM
# datasets (1280 at 100 % is under it, 2048 at 125 %, 1,638 px at 100 %, over it)
WIDE_MIN = 1500
WIDE_SPLIT = [0.15, 0.55]   # Sources | Files | Details the first time the wide layout shows
LAYOUT_MS = 60
ROLES_ROOM_MS = 40
KINDS = [("all", "All"), ("sem_csv", "SEM csv"), ("tem_csv", "TEM csv"), ("image", "Images"), ("other", "Other")]
_ROLE_FIELDS = [("x", "X position"), ("y", "Y position"), ("xindex", "Die X"), ("yindex", "Die Y"),
                ("lot", "Lot"), ("wafer", "Wafer"), ("site", "Site"), ("radius", "Radius"),
                ("relativeid", "Relative id"), ("carearea", "Care area")]
_CANONICAL = {"X position": "WAFERXREL", "Y position": "WAFERYREL", "Die X": "XINDEX", "Die Y": "YINDEX",
              "Lot": "LOTID", "Wafer": "WAFERID", "Site": "SITE", "Radius": "WAFERRADIUS",
              "Relative id": "RELATIVEID", "Care area": "CAREAREA"}
PATH_MIN = 80            # px at 100 %: the Path column's narrowest; it takes the room the other columns leave
LABEL_COL = 2            # the Files table's Display name column (D-49)
PATH_COL = 4             # its Path column
FILES_REFRESH_MS = 500
KIND_LABELS = {"sem_csv": "SEM csv", "tem_csv": "TEM csv", "image": "Image", "image_unmatched": "Image (no pattern)",
               "other_csv": "Other csv"}


def link_words(did: Optional[int], src: str) -> str:
    """What an image folder's row says of its csv: "-> <csv>", "-> <csv> (guess)" when the path's, "-> no csv"."""
    if did is None:
        return "-> no csv"
    from semlab.ui.project import csv_label
    return "-> %s%s" % (csv_label(did), " (guess)" if src == "path" else "")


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
    rows_n, wafers_n, ids, labels = [], [], [], []
    for p in (files["path"] if len(files) else []):
        r = by_path.get(str(p))
        lab = getattr(r, "label", "") if r is not None else ""
        labels.append("" if lab is None or lab != lab else str(lab))      # D-49: the csv's display name
        rows_n.append(int(r.n_rows) if r is not None and r.n_rows == r.n_rows and r.n_rows is not None else None)
        wafers_n.append(int(r.n_wafers) if r is not None and r.n_wafers == r.n_wafers and r.n_wafers is not None
                        else None)
        ids.append(int(r.id) if r is not None else None)
    # W15 D: the csv each image folder is linked to (and how: 'none', 'path', 'user'), said in the folder's rows
    link = {}
    try:
        for r in ws.image_folders().itertuples(index=False):
            d = r[5] if len(r) > 5 else None
            link[str(r[0])] = (None if d is None or d != d else int(d), str(r[8] or "none") if len(r) > 8 else "none")
    except Exception:  # noqa: BLE001 - a workspace without the link columns lists its files without them
        link = {}
    fol = [str(x) for x in files["folder"]] if len(files) else []
    cols = {
        "link_did": [link.get(f, (None, "none"))[0] if k in ("image", "image_unmatched") else None
                     for f, k in zip(fol, kinds)],
        "link_src": [link.get(f, (None, "none"))[1] if k in ("image", "image_unmatched") else ""
                     for f, k in zip(fol, kinds)],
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
        "label": labels,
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
                      "wafer_by": str(getattr(r, "wafer_by", "dataset") or "dataset"),
                      "n_wafers": None if r.n_wafers is None or r.n_wafers != r.n_wafers else int(r.n_wafers),
                      "n_dies": None if r.n_dies is None or r.n_dies != r.n_dies else int(r.n_dies)})
    return {"csvs": [(int(r.id), str(r.name)) for r in sem.itertuples()],
            "collections": colls, "sources":[{"id": int(r.id), "path": str(r.path), "n_files": int(r.n_files or 0)}
                        for r in src.itertuples()],
            "files": cols,
            "tem": [{"id": int(r.id), "name": str(r.name), "origin": str(r.origin), "n_values": int(r.n_values or 0),
                     "n_dies": int(r.n_dies or 0), "n_structures": len(r.structures or []),
                     "assigned": _tem_assigned(ws, int(r.id))} for r in tem.itertuples()],
            "unsummarised": todo}


def _set_label(ctx: Any, ws: Any, dataset_id: int, text: str) -> str:
    """Thread job (D-49): store a csv's display name through `Workspace.set_sem_label` (a quick sqlite write; nothing
    is rebuilt or invalidated). Returns the stored text ('' when cleared); a refusal is a WorkspaceError whose words
    name the other csv."""
    return ws.set_sem_label(int(dataset_id), text)


def _collection_layouts(ctx: Any, ws: Any, collection_id: int, carearea: Any) -> str:
    """E-408: the layouts note of a collection's facts in a care area (contracts 1.3), or "". The facts are the
    ones the Alignment and Model tabs read (`Workspace.collection_facts`, cached in the workspace)."""
    from semlab.ui.project import layout_note_of
    facts = ws.collection_facts(int(collection_id), carearea=carearea, features="union", cancel=ctx.cancelled)
    return layout_note_of(facts.warnings or [])


def _tem_assigned(ws: Any, tem_id: int) -> str:
    """What a TEM dataset is assigned to (ui.md 3, D-42, D-46): "-> W07_LE500", "4 csv", or "not assigned"."""
    try:
        t = ws.tem_values(int(tem_id))
    except Exception:  # noqa: BLE001 - the listing goes on
        return ""
    if "DATASET" not in t.columns:
        return "not assigned"
    names = sorted(set(str(x).strip() for x in t["DATASET"].dropna().astype(str)) - {""})
    if not names:
        return "not assigned"
    return "-> %s" % names[0] if len(names) == 1 else "%d csv" % len(names)


def _scan(ctx: Any, ws: Any, paths: List[str], recursive: bool = True, source_ids: Optional[List[int]] = None) -> Any:
    ids = list(source_ids or [])
    for p in paths:
        ids.append(ws.add_source(p, recursive=recursive))
    out = []
    for k, sid in enumerate(ids):
        def prog(f: Any, m: str = "", k: int = k) -> None:
            ctx.progress((k + (f or 0.0)) / max(1, len(ids)), m)
        # W11 (E-568): the scan also takes SumEx of every site that has its four Topography images
        out.append(ws.scan_source(sid, cancel=ctx.cancelled, progress=prog, sum_external=True))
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


def role_names(roles: Any) -> Dict[str, str]:
    """column of the file -> role as the user reads it, for a ColumnRoles (a column it does not name: none)."""
    out = {}
    for field, name in _ROLE_FIELDS:
        v = getattr(roles, field)
        if v:
            out[v] = name
    for f in roles.features:
        out[f] = "Feature"
    for m in roles.meta:
        out[m] = "Metadata"
    return out


class MemberRoles(object):
    """One member's columns (its header, in order) and their roles, with the project name of each column
    (a key column: its standard name; another: the name map's feature rules), read once and kept by the
    Registry under `key` (the file's path, size and mtime and the name map)."""

    def __init__(self, key: Any, name: str, columns: List[str], role_of: Dict[str, str], line_of: Dict[str, str],
                 proposed: bool = False):
        self.key, self.name, self.columns, self.role_of, self.line_of = key, name, columns, role_of, line_of
        # E-337: roles the scan proposed (a csv never read whole yet); its first load may change them (D-33)
        self.proposed = proposed

    def role(self, column: str) -> str:
        return self.role_of.get(column, "Ignore")


def _member_roles(ctx: Any, ws: Any, did: int, name: str, path: str, key: Any, names: Any) -> MemberRoles:
    """A member's header (sniff_csv, 20 rows) and the roles its load settles (`ws.load_sem`: D-33, a scan's
    roles are decided again on the whole file). Apply on a collection reads a member whose list showed the scan's
    roles this way first; the list itself comes from `Workspace.sem_roles` (E-337, `_collection_roles`)."""
    from semlab.data import sniff_csv
    head = sniff_csv(path, n_rows=20, names=names)
    roles = ws.load_sem(did, cancel=ctx.cancelled).roles
    return _roles_of(key, name, [str(c) for c in head.columns], roles, names)


def _roles_of(key: Any, name: str, cols: List[str], roles: Any, names: Any, proposed: bool = False) -> MemberRoles:
    """A member's MemberRoles from its header columns and roles (no row read)."""
    from semlab.data import preview_names
    role_of = role_names(roles)
    # the line's name is the column's name after the project's name map (a key alias: its standard name; a
    # feature rule or alias: the project's name), whatever role the member gives it
    try:
        pn = preview_names(cols, names)
        renamed = dict((str(c), str(p)) for c, p in zip(pn["column"], pn["project_name"]) if p)
    except Exception:  # noqa: BLE001 - a map that does not apply here keeps the file's own names in the list
        renamed = {}
    line_of = dict((c, renamed.get(c, c)) for c in cols)
    if len(set(line_of.values())) < len(cols):     # two columns on one project name: the file's names
        line_of = dict((c, c) for c in cols)
    return MemberRoles(key, name, cols, role_of, line_of, proposed=proposed)


def _member_keys(ws: Any, member_ids: Sequence[int], settled: Optional[Dict[int, bool]] = None
                 ) -> List[Tuple[int, str, str, Any]]:
    """[(dataset id, name, path, key)] of the members: the key changes with the file and the name map.
    `settled` (filled when given): whether each member's roles are a load's (it has a summary, which a load wrote),
    not the scan's proposal."""
    sem = ws.sem_datasets()
    files = ws.files(kind="sem_csv")
    stamp = {str(r.path): (r.size, r.mtime) for r in files.itertuples()}
    names = ws.name_map().to_json()
    by = {int(r.id): r for r in sem.itertuples()}
    out = []
    for did in member_ids:
        r = by.get(int(did))
        if r is None:
            continue
        if settled is not None:
            n = getattr(r, "n_rows", None)
            settled[int(did)] = n is not None and n == n
        out.append((int(did), str(r.name), str(r.path), (str(r.path),) + tuple(stamp.get(str(r.path), (None, None)))
                    + (names,)))
    return out


def _collection_roles(ctx: Any, ws: Any, member_ids: List[int], kept: Dict[int, MemberRoles]) -> Dict[str, Any]:
    """The Details list of a collection (D-44): one line per column name over the members, with how many
    members have it and its role, or MIXED where they differ. `kept` (the Registry's, filled here) holds each
    member's MemberRoles while its file and the name map are unchanged.

    E-337: every member's header and stored roles come from one `Workspace.sem_roles` call, no row read (0.02 s on
    20 csv of 237,780 rows). A csv not read whole yet (no summary) holds the roles the scan proposed, which its
    first load may change (D-33): its lines say "as scanned" (`proposed`), it is kept only until it is settled, and
    the Registry's summary job, which loads it, settles it in the background."""
    names = ws.name_map()
    members, unread = [], []
    settled = {}       # type: Dict[int, bool]
    todo = _member_keys(ws, member_ids, settled)
    need = [did for did, _n, _p, key in todo
            if kept.get(did) is None or kept[did].key != key or kept[did].proposed]
    got_roles = ws.sem_roles(need) if need else {}
    for did, name, path, key in todo:
        ctx.check()
        got = kept.get(did)
        if did in got_roles:
            cols, roles = got_roles[did]
            if roles is None or not cols:
                unread.append((name, "its columns cannot be read now" if not cols else "it has no roles stored"))
                kept.pop(did, None)
                continue
            got = kept[did] = _roles_of(key, name, [str(c) for c in cols], roles, names,
                                        proposed=not settled.get(did, False))
        members.append((did, got))
    return {"lines": collection_lines(members), "n": len(members), "ids": [d for d, _ in members],
            "names": [m.name for _, m in members], "unread": unread,
            "proposed": [m.name for _, m in members if m.proposed]}


def collection_lines(members: Sequence[Tuple[int, MemberRoles]]) -> List[Dict[str, Any]]:
    """The lines of a collection's role list from its members' MemberRoles, in the order the columns first
    appear: {"column", "members" ("18 of 20"), "role" (or MIXED), "tip"}."""
    order, have = [], {}    # type: List[str], Dict[str, List[Tuple[str, str]]]
    for _did, m in members:
        for c in m.columns:
            line = m.line_of[c]
            if line not in have:
                have[line] = []
                order.append(line)
            have[line].append((m.name, m.role(c)))
    n = len(members)
    out = []
    for line in order:
        got = have[line]
        roles = sorted(set(r for _n, r in got))
        role = roles[0] if len(roles) == 1 else MIXED
        if role == MIXED:
            parts = []
            for r in roles:
                who = [nm for nm, rr in got if rr == r]
                parts.append("%s in %d (%s)" % (r, len(who), ", ".join(who[:4]) + (", ..." if len(who) > 4 else "")))
            tip = "%s: %s" % (line, "; ".join(parts))
        else:
            tip = "%s: %s in every member that has it" % (line, role)
        if len(got) < n:
            gone = sorted(set(m.name for _d, m in members) - set(nm for nm, _r in got))
            tip += "; not in %s" % ", ".join(gone[:6]) + (", ..." if len(gone) > 6 else "")
        scanned = [nm for nm in (m.name for _d, m in members if m.proposed) if nm in set(x for x, _r in got)]
        if scanned:
            tip += ("; as the scan proposed it in %s (read whole in the background: its role may change, and Apply "
                    "reads it first)" % (", ".join(scanned[:4]) + (", ..." if len(scanned) > 4 else "")))
        out.append({"column": line, "members": "%d of %d" % (len(got), n), "role": role, "tip": tip,
                    "proposed": bool(scanned)})
    return out


def member_change(m: MemberRoles, picks: Sequence[Tuple[str, str]]) -> Tuple[Optional[Dict[str, str]], str]:
    """The member's roles after the picks [(line, role)] (key roles last, so a key moves after the others
    are set): (column -> role, "") when they hold, (None, why) when a required role would be left empty
    or nothing changes ((None, "")."""
    role_of = dict((c, m.role(c)) for c in m.columns)
    col_of = dict((m.line_of[c], c) for c in m.columns)
    for line, role in sorted(picks, key=lambda p: p[1] in KEY_NAMES):
        c = col_of.get(line)
        if c is None:
            continue
        if role in KEY_NAMES:
            for other, r in role_of.items():
                if r == role and other != c:
                    role_of[other] = "Metadata"
        role_of[c] = role
    if all(role_of[c] == m.role(c) for c in m.columns):
        return None, ""
    held = set(role_of.values())
    lost = [r for r in REQUIRED_NAMES if r not in held]
    if lost:
        return None, "it would have no %s column" % " and no ".join(lost)
    return role_of, ""


def _apply_collection_roles(ctx: Any, ws: Any, member_ids: List[int], picks: List[Tuple[str, str]],
                            kept: Dict[int, MemberRoles]) -> Dict[str, Any]:
    """One job (D-44): the picked roles go to every member that has the column; a member where they cannot
    hold (a required role left empty) is left as it was and named. Each changed member is read again
    (its summary), with progress."""
    from semlab.data import ColumnRoles
    names = ws.name_map()
    todo = _member_keys(ws, member_ids)
    changed, left, same = [], [], 0
    plans = []
    for k, (did, name, path, key) in enumerate(todo):
        ctx.check()
        got = kept.get(did)
        if got is None or got.key != key or got.proposed:
            # a member that showed the scan's roles is read (settled, D-33) before the picks go to it (E-337)
            try:
                got = kept[did] = _member_roles(ctx, ws, did, name, path, key, names)
            except Exception as exc:  # noqa: BLE001 - a csv that cannot be read is left as it is, named
                if ctx.cancelled():
                    raise
                left.append((name, "it cannot be read: %s" % (str(exc) or type(exc).__name__)))
                continue
        role_of, why = member_change(got, picks)
        if role_of is None:
            if why:
                left.append((name, why))
            else:
                same += 1
            continue
        plans.append((did, name, role_of))
    for k, (did, name, role_of) in enumerate(plans):
        ctx.check()
        ctx.progress(k / max(1, len(plans)), "%s (%d of %d)" % (name, k + 1, len(plans)))
        by = dict((r, c) for c, r in role_of.items() if r in _CANONICAL)
        kw = dict((f, by[n]) for f, n in _ROLE_FIELDS if n in by)
        cols = kept[did].columns
        ws.set_sem_roles(did, ColumnRoles(features=[c for c in cols if role_of[c] == "Feature"],
                                          meta=[c for c in cols if role_of[c] == "Metadata"], **kw))
        kept.pop(did, None)
        changed.append((did, name))
    for k, (did, name) in enumerate(changed):
        ctx.check()
        ctx.progress(k / max(1, len(changed)), "Reading %s again (%d of %d)" % (name, k + 1, len(changed)))
        ws.summarise_sem(did, cancel=ctx.cancelled)
    return {"changed": [n for _d, n in changed], "ids": [d for d, _n in changed], "left": left, "same": same}


def _collection_job(ctx: Any, ws: Any, what: str, cid: Optional[int], name: Optional[str],
                    ids: Optional[List[int]], wafer_by: Optional[str] = None) -> Optional[int]:
    """Create, rename, set the members of, set what a wafer is (D-41, D-45) of, or delete a SEM collection
    (D-25)."""
    if what == "create":
        return ws.create_sem_collection(name, ids or [], wafer_by=wafer_by or "dataset")
    if what == "rename":
        ws.set_sem_collection(cid, name=name)
    elif what == "members":
        ws.set_sem_collection(cid, dataset_ids=ids or [], wafer_by=wafer_by)
    elif what == "wafer_by":
        ws.set_sem_collection(cid, wafer_by=wafer_by)
        # the collection is read again here, as the job the change is: its facts under the new rule
        try:
            ws.collection_careareas(cid)
        except Exception:  # noqa: BLE001 - the tabs read it again and say what fails
            pass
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
        self.scan_warnings = []      # type: List[str]   summary.warnings of the last scan (E-574)
        self.dialog = None          # type: Any
        self.editor = None          # type: Any
        self.treat = None           # type: Any   the open Treat as SEM csv dialog
        self.group_dialog = None    # type: Any   the open Group as collection / Edit members dialog
        self.unreadable = {}        # type: Dict[int, str]   SEM dataset id -> why its summary failed
        self.role_list = None       # type: Any   the "column -> role" list of the details (D-44)
        self.coll_shown = None      # type: Optional[Dict[str, Any]]   the collection whose details are shown
        self.layout_note = ""       # E-408: the shown collection's layouts note ("" for one layout)
        self.coll_info = None       # type: Optional[Dict[str, Any]]   its lines as read (_collection_roles)
        self.member_roles = {}      # type: Dict[int, MemberRoles]   kept per member while its file is unchanged
        self.roles_ms = None        # type: Optional[float]   how long the last collection list took (ms)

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
        top = self.top = Splitter(self.main, "registry.h", self.app.settings, orient="horizontal", default=[0.26])
        self.main.add(top, weight=3)
        # W5-ui-meta-filter (main's reading of walk2): two layouts. Narrow: Sources | Files over Details,
        # Collections and TEM datasets. Wide (a tab from WIDE_MIN): Sources | Files | Details over Collections and
        # TEM datasets, so Files and the role list are both as tall as the tab. The cards are children of the tab's
        # frame, made after the splitters (above them in the stacking order), so either layout can hold them.
        self.low = low = ttk.Frame(self.main)
        low.columnconfigure(0, weight=1)
        self.wide = False
        # every section is a Card (D-24); the splitters' sashes are the gaps between them
        self.cards = {}     # type: Dict[str, Card]
        # sources
        src_card = self.cards["sources"] = Card(f, "Sources")
        sf = src_card.body
        sf.columnconfigure(0, weight=1)
        sf.rowconfigure(1, weight=1)
        # W15 H: a long path is whole in the list and the bar under it scrolls (it was cut in its middle, the whole in a
        # tooltip); the list is built in a host that keeps the pane's size whatever the paths are
        sh = host(sf)
        self.sources = ttk.Treeview(sh, columns=("n",), show="tree", selectmode="browse", height=6)
        self.sources.column("#0", width=theme.px(200), stretch=True)
        self.sources.column("n", width=theme.px(60), anchor="e", stretch=False)
        seal(sh, self.sources)
        sh.grid(row=1, column=0, sticky="nsew")
        self.sources_host = sh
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
        files_card = self.cards["files"] = Card(f, "Files")
        ff = files_card.body
        ff.columnconfigure(0, weight=1)
        ff.rowconfigure(1, weight=1)
        self.kinds = Segmented(files_card.actions, KINDS, value="all", on_change=self.act_set_kind)
        self.kinds.pack(side="left")
        # ui.md 3: Image names... above the file table (the same dialog as in the Images tab)
        files_card.add_action("Image names...", lambda: self.act_image_names())
        P = theme.px
        # D-44: Path (the folder's full path) after Folder, cut in its middle when narrow, whole in the tooltip;
        # it takes the width the other columns leave, at least PATH_MIN
        # D-55 (W7-ui-layout-stable, item 8): the widths are set here and Path takes the rest from the table's width
        # (keep_filled), never from the rows: fitted on every fill, Status was cut to "S" at 2048 while Path kept its
        # need; Status keeps the room of "cannot be read"
        # D-49 (W7-ui-csv-label): "Display name" beside Name, edited in place (double click or F2, Enter stores, Esc
        # leaves it, empty clears); its room came from Name (160 -> 140) and Folder (90 -> 80), so the columns ask the
        # width they asked before plus 90 px, which Path (keep_filled) gives at 1280
        cols = [Column("Kind", width=P(66)), Column("Name", width=P(140)),
                Column("Display name", width=P(120), tip="the csv's name in charts, lists and the top bar (D-49): "
                       "double click or F2 to give one, Enter stores, Esc leaves it, empty clears"),
                Column("Folder", width=P(80)),
                Column("Path", width=P(PATH_MIN), cut="middle", minwidth=P(PATH_MIN),
                       tip="the full path of the file's folder; hover a cut one to read it whole"),
                Column("Rows", width=P(70), anchor="e", fmt=lambda v: "{:,}".format(v) if v is not None else ""), Column("Wafers", width=P(56), anchor="e"),
                Column("Status", width=P(100), minwidth=P(100))]
        # extended: several SEM csv rows are selected for "Group as collection..." (D-25)
        self.table = VirtualTable(ff, cols, jobs=self.app.jobs, on_select=self._file_selected,
                                  selectmode="extended", empty_text="No files", job_name="Files")
        self.table.grid(row=1, column=0, sticky="nsew")
        self.table.keep_filled("Path")
        self.files_tip = Tooltip(self.table.body, self._files_tip)
        self.label_edit = None      # type: Any   the Entry over a Display name cell while it is edited
        self.label_row = None       # type: Optional[int]   the files' row (data index) being edited
        self.label_said = ""        # the last refusal, said beside the cell
        self.label_note = ttk.Label(self.table.body, text="", style="Error.TLabel")
        self.table.body.bind("<Double-Button-1>", lambda e=None: self._label_double(e), add="+")
        self.table.body.bind("<F2>", lambda e=None: self._label_key(), add="+")
        for seq in ("<MouseWheel>", "<Configure>"):
            self.table.body.bind(seq, lambda e=None: self.act_cancel_label(), add="+")
        top.add(files_card, weight=3)
        # details and TEM datasets
        low.rowconfigure(0, weight=1, minsize=theme.px(DETAILS_MIN))   # grid shrinks a weighted row first
        self.details = self.cards["details"] = Card(f, "Details of the selected file")
        grid_card(self.details, 0, first_row=True, in_=low)
        self.details_body = self.details.body
        self.details_body.columnconfigure(0, weight=1)
        self.details_body.rowconfigure(0, weight=1)
        # SEM collections (D-25): several csv as one SEM data; "All SEM csv" is built in
        col_card = self.cards["collections"] = grid_card(Card(f, "Collections"), 1, sticky="ew", in_=low)
        # D-41, D-45: what a wafer of the selected collection is, a small choice on the title line
        wb = ttk.Frame(col_card.head)
        wb.pack(side="left", padx=(theme.px(12), 0))
        ttk.Label(wb, text="A wafer is", style="Muted.TLabel").pack(side="left", padx=(0, theme.px(4)))
        self.wafer_by_var = tk.StringVar()
        self.wafer_by_combo = ttk.Combobox(wb, textvariable=self.wafer_by_var, state="disabled", width=14,
                                           values=[WAFER_BY_WORDS["dataset"], WAFER_BY_WORDS["ids"]])
        self.wafer_by_combo.pack(side="left")
        self.wafer_by_combo.bind("<<ComboboxSelected>>", lambda e=None: self._wafer_by_picked(), add="+")
        col_card.add_action("Group as collection...", lambda: self.act_group_collection())
        self.rename_btn = col_card.add_action("Rename...", lambda: self.act_rename_collection())
        self.members_btn = col_card.add_action("Edit members", lambda: self.act_set_collection_members())
        self.delcoll_btn = col_card.add_action("Delete", lambda: self.act_delete_collection())
        cb = col_card.body
        cb.columnconfigure(0, weight=1)
        # W15 L: the bar under the table (a long member list is whole, the bar scrolls); built in a host that keeps the width
        self.colls_host = host(cb)
        self.colls = ttk.Treeview(self.colls_host, columns=("members", "wafer_by", "wafers", "dies"),
                                  show="tree headings", selectmode="browse", height=1)
        self.colls.heading("#0", text="Name", anchor="w")
        self.colls.heading("members", text="Members", anchor="w")
        self.colls.heading("wafer_by", text="A wafer is", anchor="w")
        self.colls.heading("wafers", text="Wafers", anchor="e")
        self.colls.heading("dies", text="Dies", anchor="e")
        self.colls.column("#0", width=theme.px(180), stretch=False)
        self.colls.column("members", width=theme.px(300), stretch=True)
        self.colls.column("wafer_by", width=theme.px(100), stretch=False)
        self.colls.column("wafers", width=theme.px(60), anchor="e", stretch=False)
        self.colls.column("dies", width=theme.px(60), anchor="e", stretch=False)
        seal(self.colls_host, self.colls)
        self.colls_host.grid(row=0, column=0, sticky="ew")
        # E-408 (contracts 1.3): the selected collection's notes line, red and whole, when its csv read different
        # grids; under the table, as wide as the window (the Details card is about 150 px high at 1280x775 and
        # its summary stood below the fold there, walk3 of W6-ui-small)
        # D-55 (item 9): a line of its own from the start, empty or not, cut with the whole note in the tooltip (gridded
        # with the note, one to three lines, it moved the sash and the cards under it)
        from semlab.ui.widgets.cutlabel import CutLabel
        self.coll_note = CutLabel(cb, text="", style="Error.TLabel")
        self.coll_note.grid(row=1, column=0, sticky="ew", pady=(theme.px(4), 0))
        self.coll_note_text = ""
        self.coll_note.tip.text_of = lambda w=None: self.layout_note or None
        self.coll_note_tip = self.coll_note.tip
        self.colls.bind("<<TreeviewSelect>>", lambda e=None: (self._collection_buttons(), self._collection_selected()),
                        add="+")
        self.colls.bind("<Double-1>", lambda e: self._use_collection(), add="+")
        self.coll_tip = Tooltip(self.colls, self._collection_tip)
        tem_card = self.cards["tem"] = grid_card(Card(f, "TEM datasets"), 2, sticky="ew", in_=low)
        self.tem_var = tk.StringVar()               # on the title line: the card is one line high
        self.tem_combo = ttk.Combobox(tem_card.head, textvariable=self.tem_var, state="readonly", width=60)
        self.tem_combo.pack(side="left", padx=(theme.px(8), 0))
        # ui.md 3 (D-42, D-46): the csv each dataset's rows belong to, and another file with its own csv
        tem_card.add_action("Assign to csv...", lambda: self.act_assign_tem())
        tem_card.add_action("Add file...", lambda: self.act_add_tem_file())
        tem_card.add_action("New by hand...", self.act_new_tem_by_hand)
        tem_card.add_action("Edit...", lambda: self._edit_clicked())
        tem_card.add_action("Delete", lambda: self._delete_clicked())
        self.main.add(low, weight=2)
        self.main.grid(row=0, column=0, sticky="nsew")
        self.frame.bind("<Configure>", lambda e=None: self.debounce("layout", LAYOUT_MS, self._fit_layout), add="+")
        self._show_details(None)
        self.subscribe("command", self._on_command)
        self.subscribe("datasets", lambda **kw: self.reload())
        self.subscribe("images", lambda **kw: self.reload())        # W15 D: a folder linked to a csv in the Folders pane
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
        self._fill_sources(d["sources"])
        self._fill_files()
        self._image_csv_shown()         # a folder's csv set in the Folders pane: the details say it too (W15 D)
        # the Collections card and the TEM list in a Tk slice of their own: the whole listing held Tk
        # 24-37 ms in one callback beside a tab switch (W3-ui-tabs-f probe_gaps)
        self.debounce("listed_rest", 1, lambda: self._listed_rest(d))
        # D-55 (W7-ui-layout-stable): the panels stand from the start; with no folder the note stands over them (it
        # replaced them, and every card took its place only when the first folder came)
        self.main.grid()
        if d["sources"]:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.3, anchor="center")
            self.empty.lift()
        todo = [i for i in d["unsummarised"] if i not in self.unreadable]
        if todo and not self.scans and not getattr(self, "_summarising", False):
            self._start_summary(todo)

    def _listed_rest(self, d: Dict[str, Any]) -> None:
        if self.data is not d:
            return
        self._fill_collections()
        names = [self._tem_label(t) for t in d["tem"]]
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
                # main's reading of walk6: said in the status line, which has the room, never in a toast over the
                # Collections and TEM datasets cards; a click on it lists the files and why (it fades after 6 s)
                text = "%d SEM csv file%s could not be read: see %s Status in the Files table" % (
                    n, "" if n == 1 else "s", "its" if n == 1 else "their")
                self.message = text
                names = {int(d): n_ for d, n_ in zip((self.data or {}).get("files", {}).get("dataset", []),
                                                     (self.data or {}).get("files", {}).get("name", []))
                         if d is not None}
                self.app.set_status(text, "warn", details=["%s: %s" % (names.get(int(d), d), why)
                                                           for d, why in r["failed"].items()],
                                    title="SEM csv that could not be read")
            if r["done"]:
                self.app.bus.publish("datasets", kind="sem")
        self.submit(_summarise, self.app.ws, todo, name="Summarising SEM datasets",
                    view="summary", on_done=ended,
                    on_error=lambda exc, t: (ended(None), self._say("Summary failed: %s" % exc, "error")),
                    on_cancel=lambda: ended(None))

    def _fill_sources(self, sources: Sequence[Dict[str, Any]]) -> None:
        """The sources, each path whole (W15 H: the column is as wide as the longest path and the bar under the list scrolls
        over it; it was cut in its middle to the column's width)."""
        self.sources.delete(*self.sources.get_children())
        counts = []
        for s in sources:
            counts.append("{:,}".format(s["n_files"]))
            self.sources.insert("", "end", iid=str(s["id"]), text=s["path"], values=(counts[-1],))
        fit_tree(self.sources, {"#0": [s["path"] for s in sources], "n": counts})

    def _source_tip(self, e: Any) -> Optional[str]:
        iid = self.sources.identify_row(e.y)
        if not iid or self.data is None:
            return None
        s = next((s for s in self.data["sources"] if str(s["id"]) == iid), None)
        if s is None or self.sources.item(iid, "text") == s["path"]:
            return None
        return s["path"]

    def source_texts(self) -> List[str]:
        """The source lines as shown (the whole paths)."""
        return [self.sources.item(i, "text") for i in self.sources.get_children()]

    def _fill_files(self) -> None:
        if self.data is None:
            return
        c = self.data["files"]
        n = len(c["kind"])
        keep = [i for i in range(n) if self.kind == "all" or _kind_group(c["kind"][i]) == self.kind]
        self._rows_idx = keep
        self.act_cancel_label()
        self.table.set_rows(ColumnSource([[KIND_LABELS.get(c["kind"][i], "Other") for i in keep],
                                          [c["name"][i] for i in keep], [self._label_cell(i) for i in keep],
                                          [c["folder"][i] for i in keep],
                                          [c["folder_path"][i] for i in keep],
                                          [c["rows"][i] for i in keep], [c["wafers"][i] for i in keep],
                                          [self._status_of(i) for i in keep]]))
        # D-55: no fit here (the widths are the build's; Path takes what the others leave, keep_filled); a fit on each
        # fill moved every column with the files listed

    def _label_cell(self, i: int) -> str:
        """The Display name cell of file `i`: a SEM csv's display name; an image file's folder says its csv (W15 D)."""
        c = self.data["files"]
        if c["kind"][i] in ("image", "image_unmatched"):
            return link_words(c["link_did"][i], c["link_src"][i])
        return c["label"][i]

    def relabel(self) -> None:
        """D-49: the csv named by its display name again (the image folders' rows say their csv): no table is read."""
        if self.built and self.data is not None:
            self._fill_files()
            if getattr(self, "details_kind", None) == "image":
                self._image_csv_shown()

    def _files_tip(self, e: Any) -> Optional[str]:
        """The whole folder path of a Path cell that is cut."""
        hit = self.table.cell_at(e.x, e.y)
        if hit is None:
            return None
        idx = getattr(self, "_rows_idx", None)
        if hit[1] == LABEL_COL and idx and self.data["files"]["kind"][idx[hit[0]]] in ("image", "image_unmatched"):
            fl = self.data["files"]
            src = fl["link_src"][idx[hit[0]]]
            return "%s\nThe csv this image folder is linked to%s (set it in the Details of the file)" % (
                self.table.rows[hit[0]][LABEL_COL], ", guessed from the folder's path" if src == "path" else "")
        if hit[1] == LABEL_COL:
            # D-49: a display name, cut or not, with the csv's own name it stands for
            text = self.table.rows[hit[0]][LABEL_COL]
            if not text:
                return None
            return "%s: csv %s" % (text, os.path.splitext(self.table.rows[hit[0]][1])[0])
        if hit[1] != PATH_COL:
            return None
        whole = self.table.rows[hit[0]][PATH_COL]
        return whole if self.table.cell_text(hit[0], "Path") != whole else None

    # ------------------------------------------------------------------ the display name, edited in place (D-49)

    def _label_double(self, e: Any = None) -> None:
        if e is None:
            return
        hit = self.table.cell_at(e.x, e.y)
        if hit is not None and hit[1] == LABEL_COL:
            self.act_edit_label(row=hit[0])

    def _label_key(self) -> str:
        cur = self.table.current()
        if cur is not None:
            self.act_edit_label(row=cur)
        return "break"

    def _label_dataset(self, row: int) -> Optional[int]:
        """The SEM dataset id of the table's data row `row`, None for a file that is not a SEM csv."""
        if self.data is None or not (0 <= row < len(getattr(self, "_rows_idx", []))):
            return None
        c = self.data["files"]
        i = self._rows_idx[row]
        return c["dataset"][i] if c["kind"][i] == "sem_csv" else None

    def _label_table_row(self, name: str) -> Optional[int]:
        c = (self.data or {}).get("files", {})
        for r, i in enumerate(getattr(self, "_rows_idx", [])):
            if name in (c["name"][i], os.path.splitext(c["name"][i])[0]) and c["kind"][i] == "sem_csv":
                return r
        return None

    def act_edit_label(self, name: Optional[str] = None, row: Optional[int] = None) -> bool:
        """Open the Display name cell of a SEM csv (by its file name, or the table's data row) for typing; False for
        a file that is not a SEM csv or a row scrolled away."""
        self.act_cancel_label()
        if name is not None:
            row = self._label_table_row(name)
        if row is None or self._label_dataset(row) is None:
            return False
        self.table.see(row)
        self.table.repaint()
        box = self.table.cell_box(row, LABEL_COL)
        if box is None:
            return False
        x, y, w, h = box
        var = tk.StringVar(value=str(self.table.rows[row][LABEL_COL] or ""))
        ent = ttk.Entry(self.table.body, textvariable=var)
        ent.place(x=x, y=y, width=max(w, theme.px(120)), height=h)
        ent.bind("<Return>", lambda e=None: self.act_store_label(), add="+")
        ent.bind("<KP_Enter>", lambda e=None: self.act_store_label(), add="+")
        ent.bind("<Escape>", lambda e=None: self.act_cancel_label(), add="+")
        ent.focus_set()
        ent.select_range(0, "end")
        self.label_edit, self.label_var, self.label_row = ent, var, row
        self._say_label("")
        return True

    def display_names(self) -> Dict[str, str]:
        """{csv name (the file's name without .csv): Display name cell} of the SEM csv listed (tests; kept out of
        test_state: one entry per file)."""
        src = self.table.rows
        return dict((os.path.splitext(src[r][1])[0], src[r][LABEL_COL]) for r in range(len(src))
                    if self._label_dataset(r) is not None)

    def act_type_label(self, text: str) -> None:
        """Tests: type `text` into the open Display name cell (replacing what it held)."""
        if self.label_edit is None:
            raise RuntimeError("no Display name cell is open")
        self.label_var.set(text)

    def act_store_label(self) -> None:
        """Enter: store the typed display name (a thread job, `Workspace.set_sem_label`); the cell stays open with the
        refusal beside it when it is refused."""
        if self.label_edit is None or self.label_row is None:
            return
        did = self._label_dataset(self.label_row)
        if did is None:
            self.act_cancel_label()
            return
        text = self.label_var.get()
        row = self.label_row
        self.submit(_set_label, self.app.ws, int(did), text, name="Storing the display name", view="label",
                    on_done=lambda stored, r=row, d=did: self._label_stored(r, d, stored),
                    on_error=lambda exc, t: self._label_refused(exc))

    def _label_stored(self, row: int, did: int, stored: str) -> None:
        c = (self.data or {}).get("files")
        if c is not None:
            for i, d in enumerate(c["dataset"]):
                if d == did:
                    c["label"][i] = stored
        src = self.table.rows
        if 0 <= row < len(src) and self._label_dataset(row) == did:
            src._cols[LABEL_COL][row] = stored
            self.table.refresh()
        self.act_cancel_label()
        name = os.path.splitext(self.table.rows[row][1])[0] if 0 <= row < len(src) else ""
        self.message = ("%s is shown as %s" % (name, stored)) if stored else ("%s is shown by its own name" % name)
        self.app.set_status(self.message, "ok")
        self.app.refresh_labels()           # every tab, the top bar and the lists name it now
        try:
            self.table.body.focus_set()
        except tk.TclError:
            pass

    def _label_refused(self, exc: BaseException) -> None:
        self._say_label(str(exc) or type(exc).__name__)
        self.message = self.label_said
        if self.label_edit is not None:
            try:
                self.label_edit.focus_set()
                self.label_edit.select_range(0, "end")
            except tk.TclError:
                pass

    def _say_label(self, text: str) -> None:
        """A refusal beside the cell: under it, as wide as the table's body, cut with the whole in the status."""
        self.label_said = text
        if not text or self.label_edit is None:
            self.label_note.place_forget()
            return
        info = self.label_edit.place_info()
        x, y = int(info.get("x", 0)), int(info.get("y", 0)) + int(info.get("height", 0))
        room = max(theme.px(160), self.table.body.winfo_width() - x - theme.px(4))
        from semlab.ui.widgets.tooltip import ellipsize_words
        self.label_note.configure(text=ellipsize_words(text, room - theme.px(8), more=" …"))
        self.label_note.place(x=x, y=y, width=room)
        self.label_note.lift()
        self.app.set_status(text, "error")

    def act_cancel_label(self) -> None:
        """Esc: the cell is left as it was."""
        ent, self.label_edit = getattr(self, "label_edit", None), None
        self.label_row = None
        if getattr(self, "label_said", ""):
            # the refusal goes with its cell: the status line does not keep saying it over the next tab
            self.app.set_status("Display name left as it was", "info")
            self.label_said = ""
        if ent is not None:
            try:
                ent.destroy()
            except tk.TclError:
                pass
        note = getattr(self, "label_note", None)
        if note is not None:
            note.place_forget()

    def path_cells(self) -> List[Tuple[str, str]]:
        """[(name, Path cell as drawn)] of the files listed now, in table order."""
        return [(self.table.rows[self.table.view_row(k)][1], self.table.cell_text(self.table.view_row(k), "Path"))
                for k in range(self.table.view_len())]

    def _status_of(self, i: int) -> str:
        c = self.data["files"]
        why = self.unreadable.get(c["dataset"][i]) if c["dataset"][i] is not None else None
        return "cannot be read" if why else c["status"][i]

    def _file_selected(self) -> None:
        cur = self.table.current()
        if cur is None or self.data is None or getattr(self, "_quiet_select", False):
            return
        i = self._rows_idx[cur]
        if self.selected == i and self.coll_shown is None and self.details_kind is not None:
            return                  # the same file (a Ctrl+click that adds a row): its details and changes stay
        self.selected = i
        self._drop_collection_selection()
        self._show_details(i)

    def _file(self, i: int) -> Dict[str, Any]:
        c = self.data["files"]
        return dict((k, c[k][i]) for k in c)

    def _show_details(self, i: Optional[int]) -> None:
        self._fill_details(i)
        self.details.paint(self.details_body)       # the new widgets take the card's white (D-24)
        self.debounce("roles_room", ROLES_ROOM_MS, self._roles_room)

    def _roles_want(self) -> int:
        """Lines the role list must show: 6 on the short window, 12 on a tall one (W5-ui-meta-filter)."""
        h = int(self.frame.winfo_height())
        return ROLES_LINES_TALL if h >= theme.px(ROLES_TALL_TAB) else ROLES_LINES_SHORT

    def _files_want(self) -> int:
        """Rows the Files table keeps whatever is selected: 3 on the short window, 6 on a tall one."""
        h = int(self.frame.winfo_height())
        return FILES_ROWS_TALL if h >= theme.px(ROLES_TALL_TAB) else FILES_ROWS_SHORT

    def _fit_layout(self) -> None:
        """Narrow or wide (WIDE_MIN): in the wide layout the Details card is the third pane beside Files, the role
        list's buttons, count and summary stand under it, and Collections and TEM datasets take their own height
        at the bottom. Each layout remembers its own sash places (`splitters.registry.h` / `registry.h.wide`,
        `registry.v` / `registry.v.roles` / `registry.v.wide`)."""
        try:
            w = int(self.frame.winfo_width())
        except tk.TclError:
            return
        if w <= 1:
            return
        wide = w >= theme.px(WIDE_MIN)
        self._show_layout_note()           # whole or one line, from the tab's height
        if wide == self.wide and getattr(self, "_laid", False):
            self._roles_room()             # a new height: the sash of this layout fits it again (not a user's place)
            return
        self._laid = True
        self.wide = wide
        top, low, d = self.top, self.low, self.details
        col, tem = self.cards["collections"], self.cards["tem"]
        try:
            if wide:
                d.grid_forget()
                top.add(d, weight=3)
                low.rowconfigure(0, weight=0, minsize=0)
                grid_card(col, 0, first_row=True, sticky="ew", in_=low)
                grid_card(tem, 1, sticky="ew", in_=low)
                top.name, top.default = "registry.h.wide", list(WIDE_SPLIT)
            else:
                if str(d) in [str(p) for p in top.panes()]:
                    top.forget(d)
                low.rowconfigure(0, weight=1, minsize=theme.px(DETAILS_MIN))
                grid_card(d, 0, first_row=True, in_=low)
                grid_card(col, 1, sticky="ew", in_=low)
                grid_card(tem, 2, sticky="ew", in_=low)
                top.name, top.default = "registry.h", [0.26]
        except tk.TclError:
            return
        self._place_side()
        self.update_idletasks_of(self.frame)
        fr = self.app.settings.get("splitters." + top.name)
        top.restore(fr if isinstance(fr, list) and len(fr) == len(top.panes()) - 1 else top.default)
        self.main.name = ""                # _roles_room places the vertical sash of this layout
        self._roles_room()

    def _low_fit(self) -> Optional[int]:
        """The vertical sash place that gives the bottom pane just its requested height (None: not measurable)."""
        try:
            self.update_idletasks_of(self.low)
            h = int(self.main.winfo_height())
            need = int(self.low.winfo_reqheight())
            if not self.wide:
                # D-55 (item 9): the Details card counts with its least height, not with what the selected file's
                # details ask (an image folder, "Select a file", nothing yet): the sash stays where it is when the
                # details change, and the details scroll or are cut in their card
                need += theme.px(DETAILS_MIN) - int(self.details.winfo_reqheight())
        except tk.TclError:
            return None
        if h <= 1:
            return None
        return max(int(h * 0.3), h - need - theme.px(6))

    def _roles_room(self) -> None:
        """The vertical sash. Wide layout: the bottom pane (Collections, TEM datasets) takes its own height, under
        `splitters.registry.v.wide`. Narrow: with a SEM csv or a collection's role list shown the Details card gets
        the room for its lines (`ROLES_LINES_*`) while Files keeps `FILES_ROWS_*` rows, under a sash place of its own
        the user's drag replaces (`splitters.registry.v.roles`); any other details go back to `registry.v`, whose
        first place leaves Files the room the details do not ask for (nothing selected: the Files table)."""
        main = self.main
        if not main.winfo_ismapped() or len(main.panes()) < 2:
            return
        roles = self.role_list is not None
        name = "registry.v.wide" if self.wide else ("registry.v.roles" if roles else "registry.v")
        stored = self.app.settings.get("splitters." + name)
        if main.name != name:
            main.name = name
            if isinstance(stored, list) and stored:
                main.restore(stored)
                return
        elif isinstance(stored, list) and stored:
            return                          # the user's place
        if self.wide or not roles:
            # the bottom pane takes the height it asks for (again at each details change: an image folder asks
            # more than "Select a file"), the rest goes to Files (and in the wide layout to the role list)
            pos = self._low_fit()
            try:
                if pos is not None and abs(int(main.sashpos(0)) - pos) > 2:
                    main.sashpos(0, pos)
            except tk.TclError:
                pass
            return
        try:
            tbl = self.role_list.table
            files = self.table
            for _ in range(3):         # a move can come out a line short (borders, the header): measure again
                self.update_idletasks_of(self.frame)
                have = tbl._full_rows()
                want = self._roles_want()
                pos = int(main.sashpos(0))
                if have < want:
                    # the Files table keeps its rows: the sash goes up at most by the rows it has over FILES_ROWS_*
                    spare = max(0, files._full_rows() - self._files_want()) * int(files.row_h)
                    new = pos - min(spare, (want - have) * int(tbl.row_h))
                elif have > want:
                    # more lines than asked: Files gets back the rows it lacks
                    lack = max(0, self._files_want() - files._full_rows()) * int(files.row_h)
                    new = pos + min(lack, (have - want) * int(tbl.row_h))
                else:
                    new = pos
                if new == pos:
                    break
                main.sashpos(0, new)
        except (tk.TclError, AttributeError):
            pass

    def update_idletasks_of(self, w: Any) -> None:
        """The geometry of `w` settled before it is measured (the role list's height after a sash move)."""
        try:
            w.update_idletasks()
        except tk.TclError:
            pass

    def _fill_details(self, i: Optional[int]) -> None:
        for w in self.details_body.winfo_children():
            w.destroy()
        self.roles = []
        self.summary = ""
        self.role_list = None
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
            side = self._role_pane(body, members=False)
            ttk.Button(side.buttons, text="Names...", width=-4, command=lambda: self.act_names(f["path"])).pack(
                side="left", padx=(theme.px(6), 0))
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
        if f["kind"] in ("other_csv", "tem_csv") and str(f["path"]).lower().endswith(".csv") and not why:
            # ui.md 3 (B9): a SEM csv whose key columns have other headers lists as "Other csv"
            row = 2 if f["kind"] == "tem_csv" else 1
            box = ttk.Frame(body)
            box.grid(row=row, column=0, sticky="w", pady=(theme.px(6), 0))
            ttk.Button(box, text="Treat as SEM csv...", width=-4,
                       style="Accent.TButton" if f["kind"] == "other_csv" else "TButton",
                       command=lambda: self.act_treat_as_sem(f["name"])).pack(side="left")
            ttk.Button(box, text="Names...", width=-4, command=lambda: self.act_names(f["path"])).pack(
                side="left", padx=(theme.px(6), 0))
            if f["kind"] == "other_csv":
                ttk.Label(box, text="If it holds SEM measurements with other headers, say which column is which.",
                          style="Muted.TLabel").pack(side="left", padx=(theme.px(8), 0))

    def act_names(self, csv: Optional[str] = None) -> Any:
        """Names... (ui.md 3): the project's name map, its preview on `csv` (a file name)."""
        return self.app.open_names(csv=csv)

    def act_treat_as_sem(self, name: str) -> Any:
        """Treat as SEM csv... on a csv listed as Other csv (or TEM csv): the column -> role dialog."""
        from semlab.ui.widgets.names import TreatAsSemDialog
        c = (self.data or {}).get("files", {})
        if name not in c.get("name", []):
            raise KeyError(name)
        i = c["name"].index(name)
        f = self._file(i)
        if self.treat is not None and self.treat.alive():
            self.treat.close()

        def done(r: Dict[str, Any]) -> None:
            self.app.tables.drop(r.get("dataset") or 0)
            self.member_roles.pop(int(r.get("dataset") or 0), None)
            self._say("%s is now a SEM csv" % f["name"], "ok")
            self.reload()
            self.app.bus.publish("datasets", kind="sem")
        self.treat = TreatAsSemDialog(self.app, f, on_done=done)
        return self.treat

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
        # W15 D: the folder's csv beside the words on its lot and wafer (the row that was there): the same choices and
        # the same job as the Folders pane (`folderpane.csv_choices`, `link_folders`)
        line = ttk.Frame(body)
        line.grid(row=1, column=0, sticky="w", pady=(P(6), 0))
        self.img_source = ttk.Label(line, text="Reading the folder...", style="Muted.TLabel")
        self.img_source.grid(row=0, column=0, sticky="w", padx=(0, P(14)))
        ttk.Label(line, text="csv").grid(row=0, column=1, sticky="w", padx=(0, P(4)))
        self.img_csv = tk.StringVar()
        self.img_csv_combo = ttk.Combobox(line, textvariable=self.img_csv, state="readonly", width=32)
        self.img_csv_combo.grid(row=0, column=2, sticky="w")
        self.img_csv_combo.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_folder_csv(self.img_csv.get()))
        self._img_csv_choices = [("none", None)]        # type: List[Any]
        self._img_folder = f["folder_path"]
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
        self._image_csv_shown()

    def _folder_link(self) -> Tuple[Optional[int], str]:
        """(csv id, how) of the folder in the details, from the listing the table shows (no job)."""
        c = (self.data or {}).get("files")
        folder = getattr(self, "_img_folder", None)
        if not c or folder is None:
            return None, "none"
        for i, p in enumerate(c["folder_path"]):
            if p == folder and c["kind"][i] in ("image", "image_unmatched"):
                return c["link_did"][i], c["link_src"][i]
        return None, "none"

    def _image_csv_shown(self) -> None:
        """The details' csv box from the listing: the same text the Folders pane shows for this folder."""
        if self.details_kind != "image" or not hasattr(self, "img_csv_combo"):
            return
        did, src = self._folder_link()
        choices, shown = csv_choices((self.data or {}).get("csvs", []), did, src)
        self._img_csv_choices = choices
        try:
            self.img_csv_combo.configure(values=[c for c, _v in choices])
            self.img_csv.set(shown)
        except tk.TclError:
            pass

    def _sem_details(self, d: Dict[str, Any]) -> None:
        if self.details_kind != "sem_csv":
            return
        self.summary = d["summary"]
        if self.role_list is not None:
            self.role_list.set_lines([{"column": c, "role": r} for c, r in d["roles"]])
        self.roles = list(d["roles"])
        ws = list(d["warnings"])
        if len(ws) > 4:     # a csv with many sparse features: the first ones and a count, not a wall of text
            ws = ws[:3] + ["... and %d more notes like these." % (len(ws) - 3)]
        self.summary_label.configure(text=self.summary + ("\n" + "\n".join(ws) if ws else ""))

    # ------------------------------------------------------------------ the role list (D-44)

    def _role_pane(self, body: Any, members: bool) -> Any:
        """The "column -> role" list on the left, and on the right Apply roles / Revert, the count per role,
        what Apply waits for, and the summary. Returns the right column (its `buttons` row takes more)."""
        P = theme.px
        # the list on the left takes the card's height for its lines; its filter box and the count per role
        # stand in the right column with the buttons (the details card is about 150 px high at 1280x775); in the
        # wide layout (Details beside Files) that column stands under the list (`_place_side`)
        side = ttk.Frame(body)
        side.columnconfigure(0, weight=1)
        self._side = side
        tools = ttk.Frame(side)                 # Apply roles, Revert, Names... and the filter box: one row
        tools.grid(row=0, column=0, sticky="ew")
        tools.columnconfigure(1, weight=1)
        side.buttons = ttk.Frame(tools)
        side.buttons.grid(row=0, column=0, sticky="w")
        bar = ttk.Frame(tools)
        bar.grid(row=0, column=1, sticky="ew", padx=(P(10), 0))
        counts = ttk.Frame(side)
        counts.grid(row=1, column=0, sticky="ew", pady=(P(4), 0))
        post = not (self.app.test_mode or getattr(self.app, "offscreen", False))
        self.role_list = RoleList(body, members=members, jobs=self.app.jobs, post=post,
                                  on_change=self._roles_changed, bar=bar, counts_bar=counts)
        self.role_list.grid(row=0, column=0, sticky="nsew")
        cols = self.role_list.table.columns
        cols[0].width = P(170)
        cols[-1].width = P(240 if members else 300)
        self.apply_btn = ttk.Button(side.buttons, text="Apply roles", style="Accent.TButton", width=-4,
                                    command=lambda: self.act_apply_roles())
        self.apply_btn.pack(side="left")
        self.revert_btn = ttk.Button(side.buttons, text="Revert", width=-4, command=lambda: self.act_revert_roles())
        self.revert_btn.pack(side="left", padx=(P(6), 0))
        self.roles_note = ttk.Label(side, text="", style="Muted.TLabel", wraplength=P(520), justify="left")
        self.roles_note.grid(row=2, column=0, sticky="nw", pady=(P(4), 0))
        self.summary_label = ttk.Label(side, text="Reading the summary..." if not members else "Reading the members...",
                                       style="Muted.TLabel", wraplength=P(520), justify="left")
        self.summary_label.grid(row=3, column=0, sticky="nw", pady=(P(4), 0))
        side.bind("<Configure>", lambda e=None: self._wrap_side(side), add="+")
        self._place_side()
        self._roles_changed()
        self.debounce("roles_room", ROLES_ROOM_MS, self._roles_room)
        return side

    def _place_side(self) -> None:
        """The role pane's buttons, count, note and summary: right of the list (narrow layout) or under it (wide,
        where the Details card is a third of the width and as tall as the tab)."""
        side = getattr(self, "_side", None)
        body = self.details_body
        try:
            if side is None or not side.winfo_exists() or self.role_list is None:
                return
            P = theme.px
            if self.wide:
                body.columnconfigure(0, weight=1, minsize=0)
                body.columnconfigure(1, weight=0, minsize=0)
                side.configure(padding=(0, P(6), 0, 0))
                side.grid(row=1, column=0, sticky="nsew")
            else:
                body.columnconfigure(0, weight=3, minsize=P(430))
                body.columnconfigure(1, weight=2)
                side.configure(padding=(P(12), 0, 0, 0))
                side.grid(row=0, column=1, sticky="nsew")
            body.rowconfigure(0, weight=1)
            body.rowconfigure(1, weight=0)
        except tk.TclError:
            pass

    def _wrap_side(self, side: Any) -> None:
        w = max(theme.px(160), int(side.winfo_width()) - theme.px(16))
        for lab in (self.roles_note, self.summary_label):
            try:
                if int(lab.cget("wraplength")) != w:
                    lab.configure(wraplength=w)
            except tk.TclError:
                pass

    def _roles_changed(self) -> None:
        """Apply is enabled when something changed and the required roles are held; the note says why not."""
        rl = self.role_list
        if rl is None:
            return
        self.roles = rl.roles() if rl.lines else self.roles
        changes, missing = rl.changes(), rl.missing()
        applying = getattr(self, "_applying", False)
        try:
            self.apply_btn.state(["!disabled"] if changes and not missing and not applying else ["disabled"])
            self.revert_btn.state(["!disabled"] if changes and not applying else ["disabled"])
            if applying:
                text = "Applying the roles..."
            elif missing:
                text = "Apply needs a column for %s." % ", ".join(missing)
            elif changes:
                text = "%d line%s changed (amber): Apply roles stores %s%s; Revert drops %s." % (
                    len(changes), "" if len(changes) == 1 else "s", "it" if len(changes) == 1 else "them",
                    " in every member that has the column" if rl.members else "",
                    "it" if len(changes) == 1 else "them")
            else:
                text = "Click a role to change it (several lines: Ctrl or Shift+click first); F, M or I sets " \
                       "Feature, Metadata or Ignore."
            self.roles_note.configure(text=text, style="Error.TLabel" if missing else "Muted.TLabel")
            self.details.paint(self.roles_note)     # a grey style set again takes the card's white (D-24)
        except tk.TclError:
            pass

    def act_set_roles(self, columns: Sequence[str], role: str) -> List[str]:
        """Give the lines of `columns` the role at once (a key role: the first only), not stored before Apply."""
        if self.role_list is None:
            return []
        return self.role_list.pick_columns(list(columns), role)

    def act_revert_roles(self) -> None:
        if self.role_list is not None:
            self.role_list.revert()

    def act_open_role_picker(self, column: str) -> bool:
        """The drop-down in place on the role of `column` (its line is selected first unless it is already)."""
        rl = self.role_list
        if rl is None:
            return False
        k = [d["column"] for d in rl.lines].index(column)
        if not rl.table.is_selected(k):
            rl.table.select([k])
        return rl.open_picker(k)

    def act_select_role_lines(self, columns: Sequence[str]) -> None:
        rl = self.role_list
        cols = [d["column"] for d in rl.lines]
        rl.table.select([cols.index(c) for c in columns])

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

    @staticmethod
    def _tem_label(t: Dict[str, Any]) -> str:
        """A TEM dataset in the card: what it is assigned to first (ui.md 3: "tem_w07 -> W07_LE500.csv", "4 csv",
        "not assigned"), then its counts."""
        a = t.get("assigned") or ""
        return "%s  (%s%s, %d values, %d dies, %d structures)" % (
            t["name"], (a + "; ") if a else "", t["origin"], t["n_values"], t["n_dies"], t["n_structures"])

    def act_assign_tem(self, name: Optional[str] = None, tem_id: Optional[int] = None) -> Any:
        """Assign to csv... (D-42, D-46): the dataset's rows grouped by what they say, each given a csv
        (semlab.ui.widgets.temassign; its page_state under "assign_dialog")."""
        t = None
        if tem_id is not None:
            t = next((x for x in (self.data or {}).get("tem", []) if x["id"] == int(tem_id)), None)
            if t is None:
                names = self.app.ws.tem_datasets() if self.app.ws is not None else None
                hit = names.loc[names["id"] == int(tem_id)] if names is not None else []
                t = {"id": int(tem_id), "name": str(hit["name"].iloc[0]) if len(hit) else str(tem_id)}
        elif name is not None:
            t = self._tem_by_name(name)
        else:
            t = self._current_tem()
        if t is None:
            self._say("Pick a TEM dataset in the card first.", "warn")
            return None
        from semlab.ui.widgets.temassign import TemAssignDialog
        if getattr(self, "assign_dialog", None) is not None and self.assign_dialog.alive():
            self.assign_dialog.close()
        self.assign_dialog = TemAssignDialog(self.app, t["id"], t["name"], self.sem_csv_list())
        return self.assign_dialog

    def act_add_tem_file(self, path: Optional[str] = None, name: Optional[str] = None) -> Any:
        """Add file... (ui.md 3, D-25, D-46): another TEM file into the dataset, with its own Csv line (the mapping
        dialog, named after the dataset: "Add to dataset")."""
        t = self._tem_by_name(name) if name is not None else self._current_tem()
        if t is None:
            self._say("Pick a TEM dataset in the card first.", "warn")
            return None
        if path is None:
            path = self.app.ask_open_file("Add a TEM file to %s" % t["name"])
        if not path:
            return None
        from semlab.ui.dialogs import TemMappingDialog
        self.dialog = TemMappingDialog(self.app, path, name=t["name"], csvs=self.sem_csv_list(),
                                       proposed=self._proposed_csv())
        return self.dialog

    def _proposed_csv(self) -> Optional[str]:
        """The csv of the context bar when it is one csv (ui.md 3: that csv is proposed)."""
        key = self.app.state.sem_dataset
        from semlab.ui.project import is_collection
        if key is None or is_collection(key):
            return None
        hit = next((c for c in self.sem_csv_list() if c["id"] == int(key)), None)
        return hit["name"] if hit else None

    def act_show_wafer_by(self, cid: int) -> bool:
        """The context line's Lot + Wafer id...: the Collections card with that collection selected and its "A
        wafer is" choice in view (never focused: D-18); nothing changes until the user picks."""
        c = next((x for x in (self.data or {}).get("collections", []) if x["id"] == int(cid)), None)
        if c is None:
            return False
        self.act_select_collection(c["name"])
        self.colls.see(str(c["id"]))
        self._say("%s: A wafer is %s now; pick Lot + Wafer id beside the card's title to match TEM by its lot and "
                  "wafer ids" % (c["name"], WAFER_BY_WORDS.get(c.get("wafer_by", "dataset"), "")), "info")
        return True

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
                             key=None, on_done=self._scanned, on_progress=lambda f, m, w=what: self._scan_progress(w, m),
                             on_error=lambda exc, t: self._scan_ended("Scan failed: %s" % exc, "error"),
                             on_cancel=lambda: self._scan_ended("Scan cancelled"))

    def _scan_progress(self, what: str = "", message: str = "") -> None:
        if message and "SumEx" in message and self.scans:      # the progress says so (E-568)
            self._say("Scanning %s: making %s" % (what, message))
        self.debounce("files", FILES_REFRESH_MS, self.reload)

    def _scanned(self, summaries: List[Any]) -> None:
        n = sum(s.n_files for s in summaries)
        new = sum(s.n_new for s in summaries)
        errs = [e for s in summaries for e in s.errors]
        warns = [w for s in summaries for w in (getattr(s, "warnings", None) or [])]
        sumex = [s.sum_external for s in summaries if getattr(s, "sum_external", None)]
        made = sum(int(x.get("computed", 0)) for x in sumex)
        if any(getattr(s, "n_changed", 0) for s in summaries):
            self.app.tables.clear()      # a csv read again holds other rows (E-508; collections: App._on_datasets)
        text = "Scan finished: %s files, %d new" % ("{:,}".format(n), new)
        if sumex:
            text += "; SumEx made for %d site%s" % (made, "" if made == 1 else "s")
        if errs:
            text += "; " + errs[0]
        elif warns:
            text += "; %s%s" % (warns[0], " (and %d more)" % (len(warns) - 1) if len(warns) > 1 else "")
        self.scan_warnings = warns
        self._scan_ended(text, "warn" if errs or warns else "ok")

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
                              values=(members, WAFER_BY_WORDS.get(c.get("wafer_by", "dataset"), ""),
                                      "" if c["n_wafers"] is None else c["n_wafers"],
                                      "" if c["n_dies"] is None else "{:,}".format(c["n_dies"])))
        keep = [k for k in keep if self.colls.exists(k)]
        if keep:
            self.colls.selection_set(keep)
        # W3-ui-tabs-f: as tall as its rows (2 to 5), so that Details above takes the free height
        h = max(1, min(len(colls), COLLS_MAX_ROWS))
        if int(self.colls.cget("height")) != h:
            self.colls.configure(height=h)
            follow_height(self.colls_host, self.colls)
        fit_tree(self.colls, {"#0": [self.colls.item(i, "text") for i in self.colls.get_children()],
                              "members": [self.colls.set(i, "members") for i in self.colls.get_children()],
                              "wafer_by": [WAFER_BY_WORDS.get(c.get("wafer_by", "dataset"), "") for c in colls],
                              "wafers": [c["n_wafers"] for c in colls if c["n_wafers"] is not None],
                              "dies": [c["n_dies"] for c in colls if c["n_dies"] is not None]}, grow="members")
        self._collection_buttons()
        shown = self.coll_shown
        if shown is not None:
            now = next((c for c in colls if c["id"] == shown["id"]), None)
            if now is None:
                self._drop_collection_selection()
                self._show_details(None)
            elif now["members"] != shown["members"] or now["name"] != shown["name"]:
                self._show_collection(now)      # Edit members or Rename: the list follows
            elif (self.coll_info or {}).get("proposed") and self.role_list is not None and \
                    not self.role_list.changes():
                self._relist_collection(now)    # E-337: a summary settled roles the list showed as scanned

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
        # "A wafer is" of the selected collection; "All SEM csv" has the choice too (ui.md 2)
        if c is None:
            self.wafer_by_var.set("")
            self.wafer_by_combo.configure(state="disabled")
        else:
            self.wafer_by_var.set(WAFER_BY_WORDS.get(c.get("wafer_by", "dataset"), ""))
            self.wafer_by_combo.configure(state="readonly")

    def _wafer_by_picked(self) -> None:
        text = self.wafer_by_var.get()
        value = next((k for k, v in WAFER_BY_WORDS.items() if v == text), None)
        if value is not None:
            self.act_set_wafer_by(value)

    def _collection_selected(self) -> None:
        c = self._collection()
        if c is None:
            return
        if self.coll_shown is not None and self.coll_shown["id"] == c["id"]:
            return                      # the listing selected it again: its list and its changes stay
        self._show_collection(c)

    def act_select_collection(self, name: str) -> None:
        """A click on the collection's line in the Collections card: its details (D-44)."""
        c = self._collection(name)
        self.colls.selection_set(str(c["id"]))
        self._collection_buttons()
        self._collection_selected()

    def _drop_collection_selection(self) -> None:
        self.coll_shown = None
        self.coll_info = None
        self.layout_note = ""
        self._show_layout_note()
        sel = self.colls.selection()
        if sel:
            self.colls.selection_remove(*sel)

    def _show_collection(self, c: Dict[str, Any], force: bool = False) -> None:
        """Details, collection (D-44): the members' columns together, each with how many members have it and
        its role or `mixed`; a role picked goes to every member that has the column."""
        self.selected = None
        self._quiet_select = True           # clearing the Files selection must not show a file again
        try:
            self.table.clear_selection()
        finally:
            self._quiet_select = False
        self.coll_shown = c
        self.coll_info = None
        self.layout_note = ""
        self._show_layout_note()
        self._fill_details(None)
        body = self.details_body
        for w in body.winfo_children():
            w.destroy()
        self.details_kind = "collection"
        self.details.set_title("Collection %s  -  %d csv%s" % (c["name"], len(c["members"]),
                                                               " (built in)" if c["builtin"] else ""))
        side = self._role_pane(body, members=True)
        ttk.Button(side.buttons, text="Names...", width=-4, command=lambda: self.act_names(None)).pack(
            side="left", padx=(theme.px(6), 0))
        self.details.paint(body)
        self._relist_collection(c)

    def _relist_collection(self, c: Dict[str, Any]) -> None:
        """The shown collection's role list read (again): every member's columns and stored roles at once
        (`Workspace.sem_roles`, E-337); a member not read whole yet is marked "as scanned" until its summary,
        which the Registry runs in the background, settles it and the listing reads the list again."""
        t0 = time.perf_counter()
        cid = c["id"]

        def listed(d: Dict[str, Any]) -> None:
            if self.coll_shown is None or self.coll_shown["id"] != cid or self.role_list is None:
                return
            if self.coll_info is not None and self.role_list.changes():
                return                       # the owner's changes stay; Apply reads such a member first
            self.coll_info = d
            self.role_list.set_lines(d["lines"])
            self.roles_ms = (time.perf_counter() - t0) * 1000.0
            self.summary_label.configure(text=self._collection_summary(c, d))
            self._read_layouts(c)
        self.submit(_collection_roles, self.app.ws, list(c["members"]), self.member_roles,
                    name="Reading the columns of %s" % c["name"], view="details", on_done=listed,
                    on_error=lambda exc, t: self._say("The columns of %s cannot be read: %s" % (c["name"], exc),
                                                      "error"))

    def _show_layout_note(self) -> None:
        """The Collections card's notes line: the shown collection's layouts note, or nothing. Whole on a tab of
        COLL_NOTE_WHOLE_HEIGHT or more; below it (1280x775 at 125 %: three lines pushed the TEM datasets card out
        of the tab, walk4) one line that names the layouts, the whole note on hover."""
        note = self.layout_note if self.coll_shown is not None else ""
        text = note[:1].upper() + note[1:]
        try:
            if note and self.frame.winfo_height() < theme.px(COLL_NOTE_WHOLE_HEIGHT):
                from semlab.ui.project import layout_words
                w = layout_words(note)
                text = w[:1].upper() + w[1:] + ". Hover for the csv of each."
            self.coll_note_text = text if note else ""
            self.coll_note.configure(text=text if note else "")      # its line stays (D-55)
        except tk.TclError:
            pass

    def _read_layouts(self, c: Dict[str, Any]) -> None:
        """E-408: the layouts note of the shown collection (its facts in the context's care area, kept in the
        workspace's cache once the Alignment or Model tab read them), under the summary; nothing for one layout
        or a collection of one csv."""
        cid = c["id"]
        if len(c["members"]) < 2:
            return

        def got(note: str) -> None:
            if self.coll_shown is None or self.coll_shown["id"] != cid or self.role_list is None:
                return
            self.layout_note = note
            self._show_layout_note()
        self.submit(_collection_layouts, self.app.ws, int(cid), self.app.state.carearea,
                    name="Reading the layouts of %s" % c["name"], view="layouts", on_done=got,
                    on_error=lambda exc, t: None)       # the details stand without it; Alignment says its own

    def _collection_summary(self, c: Dict[str, Any], d: Dict[str, Any]) -> str:
        """Rows, wafers, dies and sites summed over the members' summaries, and the features of the list."""
        c_files = (self.data or {}).get("files", {})
        by = {}
        for k, did in enumerate(c_files.get("dataset", [])):
            if did is not None:
                by[int(did)] = (c_files["rows"][k], c_files["wafers"][k])
        rows = [by.get(int(m), (None, None))[0] for m in c["members"]]
        wafers = [by.get(int(m), (None, None))[1] for m in c["members"]]
        n_mixed = sum(1 for ln in d["lines"] if ln["role"] == MIXED)
        known = [r for r in rows if r is not None]
        text = "%d csv: %s rows, %s wafers%s" % (
            len(c["members"]), "{:,}".format(sum(known)), "{:,}".format(sum(w for w in wafers if w is not None)),
            "" if len(known) == len(rows) else " in the %d csv summarised" % len(known))
        if n_mixed:
            text += "; %d column%s differ%s between members (hover the role)" % (
                n_mixed, "" if n_mixed == 1 else "s", "s" if n_mixed == 1 else "")
        sc = d.get("proposed") or []
        if sc:      # E-337: settled by the summary the Registry runs in the background
            text += "; %d csv not read whole yet: their roles are as the scan proposed them (being read)" % len(sc)
        un = d.get("unread") or []
        if un:      # the reason is in the file's Status and details
            text += ". Not listed (cannot be read): %s" % ", ".join(u[0] for u in un[:4])
            if len(un) > 4:
                text += " and %d more" % (len(un) - 4)
        return text + "."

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
            if what == "wafer_by":
                # "All SEM csv"'s rule is also every single csv's (W5-data-single-csv): every table is read again
                self.app.tables.clear()
            else:
                self.app.tables.drop(0)          # every collection's prepared table (and no csv's)
            self._say(done, "ok")
            self.reload()
            self.app.bus.publish("datasets", kind="sem")
        return ok

    def _submit_collection(self, what: str, cid: Optional[int], name: Optional[str], ids: Optional[List[int]],
                           done: str, wafer_by: Optional[str] = None) -> None:
        self.submit(_collection_job, self.app.ws, what, cid, name, ids, wafer_by,
                    name="Reading the collection again" if what == "wafer_by" else "SEM collection", view="collection",
                    on_done=self._collection_changed(what, done),
                    on_error=lambda exc, t: self._say("Not done: %s" % exc, "error"))

    def act_group_collection(self, name: Optional[str] = None, ids: Optional[Sequence[int]] = None,
                             wafer_by: str = "dataset") -> bool:
        """Group as collection...: the selected SEM csv rows under a name the user gives; "A wafer is" Each csv
        (the default, D-45) or Lot + Wafer id."""
        if name is None or ids is None:
            # the dialog lists every SEM csv with its folder's path (D-44); the Files selection comes chosen
            chosen = list(ids) if ids is not None else self.selected_sem_ids()
            self._open_group_dialog(chosen, name, None, lambda n, i, w: self.act_group_collection(n, i, w))
            return True
        ids = list(ids)
        if len(ids) < 1:
            self._say("Select the SEM csv rows of the collection in Files first (Ctrl+click for several).", "warn")
            return False
        if not name or not str(name).strip():
            return False
        self._submit_collection("create", None, str(name).strip(), ids, "Collection %s made of %d csv" % (name, len(ids)),
                                wafer_by=wafer_by)
        return True

    def sem_csv_list(self) -> List[Dict[str, Any]]:
        """Every SEM csv of the Files table: {"id" (dataset), "name", "path" (its folder), "rows"}."""
        c = (self.data or {}).get("files", {})
        return [{"id": int(c["dataset"][i]), "name": c["name"][i], "path": c["folder_path"][i], "rows": c["rows"][i]}
                for i in range(len(c.get("kind", []))) if c["kind"][i] == "sem_csv" and c["dataset"][i] is not None]

    def _open_group_dialog(self, chosen: Sequence[int], name: Optional[str], edit: Optional[str],
                           on_ok: Any, wafer_by: str = "dataset") -> Any:
        from semlab.ui.widgets.groupdialog import GroupDialog
        if self.group_dialog is not None and self.group_dialog.alive():
            self.group_dialog.close()
        self.group_dialog = GroupDialog(self.app, self.sem_csv_list(), chosen, on_ok, name=name, edit=edit,
                                        wafer_by=wafer_by)
        return self.group_dialog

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

    def act_set_collection_members(self, name: Optional[str] = None, ids: Optional[Sequence[int]] = None,
                                   wafer_by: Optional[str] = None) -> bool:
        """Edit members: the collection takes the SEM csv rows selected in Files (and the dialog's "A wafer
        is")."""
        c = self._collection(name)
        if c is None or c["builtin"]:
            return False
        if ids is None:
            cname = c["name"]
            self._open_group_dialog(list(c["members"]), None, cname,
                                    lambda n, i, w: self.act_set_collection_members(cname, i, w),
                                    wafer_by=c.get("wafer_by", "dataset"))
            return True
        ids = list(ids)
        if not ids:
            self._say("Select the csv rows the collection should hold in Files, then Edit members.", "warn")
            return False
        if wafer_by == c.get("wafer_by"):
            wafer_by = None
        self._submit_collection("members", c["id"], None, ids, "Collection %s now holds %d csv" % (c["name"], len(ids)),
                                wafer_by=wafer_by)
        return True

    def act_set_wafer_by(self, value: str, name: Optional[str] = None) -> bool:
        """The Collections card's "A wafer is" (D-41, D-45): 'dataset' (Each csv) or 'ids' (Lot + Wafer id) for
        the selected collection (`name`: that one), "All SEM csv" too. The collection is read again as a job;
        every tab's Wafer list then names its wafers the new way."""
        c = self._collection(name)
        if c is None or value not in WAFER_BY_WORDS:
            return False
        if c.get("wafer_by") == value:
            return True
        self._submit_collection("wafer_by", c["id"], None, None, "%s: a wafer is %s" % (
            c["name"], WAFER_BY_WORDS[value].lower()), wafer_by=value)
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
                # D-49: the Display name cell open for typing (its file name) and the refusal said beside it
                "label_edit": (os.path.splitext(self.table.rows[self.label_row][1])[0] if self.label_edit is not None and
                               self.label_row is not None and self.label_row < len(self.table.rows) else None),
                "label_said": self.label_said,
                "collections": [{"name": c["name"], "members": list(c["member_names"]), "builtin": c["builtin"],
                                 "n_wafers": c["n_wafers"], "wafer_by": c.get("wafer_by", "dataset")}
                                for c in d.get("collections", [])],
                "image_folder": dict(self.image_info) if self.details_kind == "image" and
                getattr(self, "image_info", None) else None,
                "image_folder_csv": None if self.details_kind != "image" or not hasattr(self, "img_csv") else {
                    "shown": self.img_csv.get(), "choices": [c for c, _v in self._img_csv_choices]},
                "unreadable": {self._file(i)["name"]: self.unreadable[self._file(i)["dataset"]]
                               for i in range(len(d["files"]["kind"]))
                               if self.data and self._file(i)["dataset"] in self.unreadable},
                "mapping_dialog": self.dialog.state() if self.dialog is not None and self.dialog.alive() else None,
                "editor": self.editor.state() if self.editor is not None and self.editor.alive() else None,
                "treat_dialog": self.treat.page_state() if self.treat is not None and self.treat.alive() else None,
                "group_dialog": self.group_dialog.page_state()
                if self.group_dialog is not None and self.group_dialog.alive() else None,
                "role_list": self.role_list.page_state() if self.role_list is not None else None,
                "apply_enabled": "disabled" not in self.apply_btn.state()
                if self.role_list is not None else False,
                "roles_note": str(self.roles_note.cget("text")) if self.role_list is not None else "",
                "collection_details": None if self.coll_shown is None else {
                    "name": self.coll_shown["name"], "read": self.coll_info is not None, "ms": self.roles_ms,
                    "members": list((self.coll_info or {}).get("names", [])), "layout_note": self.layout_note,
                    "layout_note_shown": bool(self.layout_note and self.coll_note.winfo_ismapped())},
                "collection_result": getattr(self, "coll_result", None),
                "wide": self.wide, "files_seen": self.table._full_rows() if self.table.winfo_ismapped() else 0,
                "names_dialog": self.app.names_dialog.page_state()
                if getattr(self.app, "names_dialog", None) is not None and self.app.names_dialog.alive() else None}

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

    def act_set_folder_csv(self, choice: Any) -> bool:
        """The image folder in the details linked to a csv: its shown text or dataset id, "none", or the path's guess
        (the Folders pane's job and choices). The listing is read again when it is done (the bus event "images")."""
        if self.details_kind != "image" or not hasattr(self, "_img_folder"):
            return False
        return link_folders(self.app, self, [self._img_folder], self._img_csv_choices, choice)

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
        self.act_set_roles([column], role)

    def act_apply_roles(self) -> bool:
        """Apply roles: a csv's list stores its roles and reloads it; a collection's sends each changed line's
        role to every member that has the column, in one job (D-44)."""
        rl = self.role_list
        if rl is None or not rl.changes() or rl.missing() or getattr(self, "_applying", False):
            return False
        if self.coll_shown is not None:
            return self._apply_collection()
        if self.selected is None:
            return False
        f = self._file(self.selected)
        ds = f["dataset"]
        sel = self.selected
        self.app.tables.drop(ds)
        self._applying = True
        self._roles_changed()

        def done(r: Any) -> None:
            self._applying = False
            self._say("Roles of %s applied" % f["name"], "ok")
            self.app.tables.drop(ds)
            self.member_roles.pop(int(ds), None)
            self.app.bus.publish("datasets", kind="roles")
            if self.selected == sel and self.coll_shown is None:
                self._show_details(sel)         # the list read again: nothing is marked changed now

        def failed(exc: Any, t: str) -> None:
            self._applying = False
            self._roles_changed()
            self._say(str(exc), "error")
        self.submit(_apply_roles, self.app.ws, ds, rl.roles(), name="Applying roles to %s" % f["name"],
                    view="roles", on_done=done, on_error=failed)
        return True

    def _apply_collection(self) -> bool:
        c, rl = self.coll_shown, self.role_list
        picks = [(col, new) for col, _old, new in rl.changes()]
        self._applying = True
        self._roles_changed()
        cid = c["id"]

        def done(r: Dict[str, Any]) -> None:
            self._applying = False
            for did in r["ids"]:
                self.app.tables.drop(did)
            self.app.tables.drop(0)
            words = "%d of %d csv of %s took the roles" % (len(r["changed"]), len(c["members"]), c["name"])
            if r["left"]:
                words += "; left as they were: %s" % "; ".join("%s (%s)" % lw for lw in r["left"])
            self.coll_result = r
            self._say(words, "warn" if r["left"] else "ok")
            self.app.bus.publish("datasets", kind="roles")
            if self.coll_shown is not None and self.coll_shown["id"] == cid:
                self._show_collection(self.coll_shown, force=True)

        def failed(exc: Any, t: str) -> None:
            self._applying = False
            self._roles_changed()
            self._say("Roles not applied: %s" % exc, "error")
        self.submit(_apply_collection_roles, self.app.ws, list(c["members"]), picks, self.member_roles,
                    name="Applying roles to the members of %s" % c["name"], view="roles", on_done=done,
                    on_error=failed, on_cancel=lambda: failed("cancelled", ""))
        return True

    def act_open_tem_dialog(self, name: str) -> Any:
        from semlab.ui.dialogs import TemMappingDialog
        c = self.data["files"]
        i = c["name"].index(name)
        if self.dialog is not None:
            self.dialog.close()
        self.dialog = TemMappingDialog(self.app, c["path"][i], c["id"][i],
                                       on_created=lambda tid, n: self._say("TEM dataset %s created" % n, "ok"),
                                       csvs=self.sem_csv_list(), proposed=self._proposed_csv())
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
        """The current wafer's dies for the TEM editor, as TEM writes them: the csv's own lot and wafer and the
        csv they come from (D-42: a wafer named by its csv is not a TEM wafer id)."""
        p = self.app.tables.get((self.app.state.sem_dataset, self.app.state.carearea))
        if p is None:
            return []
        from semlab.ui.project import csv_wafer
        w = self.app.state.wafer
        src = getattr(p, "wafer_source", {}) or {}
        out = []
        for d in p.dies:
            if w is not None and (d[0], d[1]) != tuple(w):
                continue
            own = csv_wafer(p, (d[0], d[1]))
            out.append((own[0], own[1], d[2], d[3], src.get((d[0], d[1]), (None, ""))[1]))
        return out

    def act_new_tem_by_hand(self) -> Any:
        from semlab.ui.dialogs import TemEditor
        if self.editor is not None:
            self.editor.close()
        self.editor = TemEditor(self.app, None, seed_dies=self._seed_dies(),
                                csvs=[c["name"] for c in self.sem_csv_list()])
        return self.editor

    def act_edit_tem(self, name: str) -> Any:
        from semlab.ui.dialogs import TemEditor
        t = self._tem_by_name(name)
        if self.editor is not None:
            self.editor.close()
        self.editor = TemEditor(self.app, t["id"], seed_dies=self._seed_dies(),
                                csvs=[c["name"] for c in self.sem_csv_list()])
        return self.editor

    def act_editor_add_die(self, lot: str, wafer: str, x: int, y: int, csv: Optional[str] = None) -> bool:
        return self.editor.add_die(lot, wafer, x, y, csv=csv)

    def act_editor_set_csv(self, rows: Sequence[int], csv: Optional[str]) -> int:
        """The editor's DATASET drop-down on the dies of `rows` (D-42)."""
        self.editor.grid.select(min(rows), 0)
        if len(rows) > 1:
            self.editor.grid.select(max(rows), 0, extend=True)
        return self.editor.set_csv_of_selected(csv or "")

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
        for d in (self.dialog, self.editor, self.treat, self.group_dialog, getattr(self, "assign_dialog", None),
                  getattr(self.app, "names_dialog", None)):
            if d is not None:
                try:
                    d.close()
                except Exception:  # noqa: BLE001
                    pass
        super(Tab, self).destroy()
