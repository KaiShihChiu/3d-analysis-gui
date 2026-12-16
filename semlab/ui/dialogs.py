"""Shared dialogs: the TEM mapping dialog (a TEM dataset from a file) and the TEM editor (a TEM dataset
typed by hand or edited). Both hold 600 structures: the preview and the editor are GridEditors, which
draw only the cells on screen, and the mapping lists structures in a SearchList with Select all, Select
none and range checking (Shift+click a box).

Every file, database and pandas step is a thread job; the dialogs only hold plain lists.
`App.confirm` is the shared yes/no question (test mode: the answer the action was given).
"""
import os
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Tuple

from semlab.ui import theme
from semlab.ui.project import die_label
from semlab.ui.widgets.grideditor import GridEditor
from semlab.ui.widgets.searchlist import SearchList

NONE = "(none)"
TWO_COLUMNS = "(Die X and Die Y columns)"
CHECK_DELAY_MS = 150


# ------------------------------------------------------------------------------------ job functions

def _sniff_tem(ctx: Any, path: str) -> Dict[str, Any]:
    from semlab.data import sniff_tem_csv
    s = sniff_tem_csv(path, n_rows=50)
    prev = s.preview
    cols = [str(c) for c in prev.columns]
    vals = [[None if (v is None or (isinstance(v, float) and v != v)) else v for v in row]
            for row in prev.astype(object).itertuples(index=False)]
    return {"path": path, "columns": [str(c) for c in s.columns], "mapping": s.mapping, "reason": s.reason,
            "preview_cols": cols, "preview": [list(r) for r in vals]}


def _csv_base(name: str) -> str:
    n = str(name).strip().lower()
    return n[:-4] if n.endswith(".csv") else n


def csv_names_text(named: List[str], known: List[str]) -> Tuple[str, List[str]]:
    """The live count's csv part (ui.md 3, D-42): "names 6 csv, 5 of them registered" and the names no registered
    csv has (compared as `tem_for` compares them: the name, its case, without ".csv")."""
    base = set(_csv_base(k) for k in known)
    missing = [n for n in named if _csv_base(n) not in base]
    if not named:
        return "", []
    text = "names %d csv, %d of them registered" % (len(named), len(named) - len(missing))
    if missing:
        text += "; not registered: %s" % ", ".join(missing[:4]) + (" ..." if len(missing) > 4 else "")
    return text, missing


def _check_mapping(ctx: Any, path: str, mapping: Any, known: Optional[List[str]] = None) -> Dict[str, Any]:
    from semlab.data import load_tem_csv
    values = load_tem_csv(path, mapping)
    # E-394 (D-42): a die of one csv is not a die of another: count (csv, lot, wafer, die) when the rows name their
    # csv (a Dataset column, or the one csv assigned), else (lot, wafer, die)
    die_cols = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
    if "DATASET" in values.columns:
        die_cols = ["DATASET"] + die_cols
    keys = values[die_cols].drop_duplicates()
    named = []          # type: List[str]
    if "DATASET" in values.columns:
        named = sorted(set(str(x).strip() for x in values["DATASET"].astype(str)) - {""})
    csv_text, missing = csv_names_text(named, list(known or []))
    return {"values": values, "n_values": int(len(values)), "n_dies": int(len(keys)),
            "n_structures": int(values["STRUCTURE"].nunique()),
            "structures": list(values.attrs.get("structures") or sorted(values["STRUCTURE"].unique())),
            "warnings": list(values.attrs.get("warnings") or []), "csv_named": named, "csv_text": csv_text,
            "csv_missing": missing}


def _create_from_file(ctx: Any, ws: Any, name: str, path: str, mapping: Any, file_id: Optional[int]) -> int:
    from semlab.data import load_tem_csv
    values = load_tem_csv(path, mapping)
    structures = list(values.attrs.get("structures") or mapping.structures
                      or sorted(values["STRUCTURE"].unique()))
    # D-25: one TEM csv per wafer is as usual as one for all; the name of an existing dataset adds
    # this file's values to it (`append_tem_values`; a die already there is replaced)
    have = ws.tem_datasets()
    hit = have.loc[have["name"] == name] if len(have) else have
    if len(hit):
        tid = int(hit["id"].iloc[0])
        ws.append_tem_values(tid, values)
        return tid
    return ws.create_tem_dataset(name, values, structures, origin="file", file_id=file_id, mapping=mapping)


def _load_tem_grid(ctx: Any, ws: Any, tem_id: int) -> Dict[str, Any]:
    from semlab.data import tem_long_to_grid
    long = ws.tem_values(int(tem_id))
    row = ws.tem_datasets()
    row = row.loc[row["id"] == tem_id].iloc[0]
    structures = [str(s) for s in (row["structures"] or [])]
    grid = tem_long_to_grid(long, structures)
    keys = [(str(a), str(b), int(c), int(d)) for a, b, c, d in
            grid[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].itertuples(index=False)]
    # D-42: the csv each die belongs to ("" when the row names none); the grid has DATASET only when one does
    datasets = [("" if v is None or v != v else str(v)) for v in grid["DATASET"]] if "DATASET" in grid.columns \
        else [""] * len(keys)
    structures = [c for c in grid.columns if c not in ("LOTID", "WAFERID", "XINDEX", "YINDEX", "DATASET")]
    vals = grid[structures].astype(float).to_numpy()
    values = [[None if v != v else float(v) for v in r] for r in vals.tolist()]
    return {"name": str(row["name"]), "keys": keys, "datasets": datasets, "structures": structures, "values": values}


def _save_tem_grid(ctx: Any, ws: Any, tem_id: Optional[int], name: str, keys: List[Tuple[str, str, int, int]],
                   structures: List[str], values: List[List[Any]], datasets: Optional[List[str]] = None) -> int:
    import numpy as np
    import pandas as pd
    from semlab.data import tem_grid_to_long
    keys_df = pd.DataFrame(keys, columns=["LOTID", "WAFERID", "XINDEX", "YINDEX"])
    if datasets and any(str(d).strip() for d in datasets):        # D-42: a die of one csv is not one of another
        keys_df["DATASET"] = [str(d or "") for d in datasets]
    arr = np.array([[np.nan if v is None else float(v) for v in r] for r in values], dtype=float) \
        if values else np.zeros((0, len(structures)))
    grid = pd.concat([keys_df, pd.DataFrame(arr.reshape(len(keys), len(structures)), columns=list(structures))],
                     axis=1)
    long = tem_grid_to_long(grid, structures)
    if tem_id is None:
        return ws.create_tem_dataset(name, long, structures, origin="manual")
    ws.replace_tem_values(int(tem_id), long, structures)
    current = ws.tem_datasets()
    if str(current.loc[current["id"] == tem_id, "name"].iloc[0]) != name:
        ws.rename_tem_dataset(int(tem_id), name)
    return int(tem_id)


# ------------------------------------------------------------------------------------ the mapping dialog

class TemMappingDialog(object):
    """"Create TEM dataset from file": preview on top, the mapping below, a live count, Create."""

    def __init__(self, app: Any, path: str, file_id: Optional[int] = None,
                 on_created: Optional[Callable[[int, str], None]] = None, name: Optional[str] = None,
                 csvs: Optional[List[Dict[str, Any]]] = None, proposed: Optional[str] = None) -> None:
        self.app = app
        self.path = path
        self.file_id = file_id
        self.on_created = on_created
        # D-42, D-46: the registered SEM csv (name, path) a file's rows may belong to; `proposed` the context's csv
        self.csvs = list(csvs or [])
        self.proposed = proposed
        self.csv_labels = {"%s   %s" % (c["name"], c.get("path") or ""): str(c["name"]) for c in self.csvs}
        self.csv_text = ""
        self.ok = False
        self.count_text = "Reading the file..."
        self.created_id = None      # type: Optional[int]
        self.columns = []           # type: List[str]
        self._order = []            # type: List[str]
        self.top = top = tk.Toplevel(app.root)
        top.title("Create TEM dataset from file")
        top.transient(app.root)
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, "%dx%d" % (theme.px(1000), theme.px(640)))
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        f = ttk.Frame(top, padding=theme.px(12))
        f.grid(row=0, column=0, sticky="nsew")
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        ttk.Label(f, text=os.path.basename(path), style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self.preview = GridEditor(f, editable=False, label_width=40)
        self.preview.grid(row=1, column=0, sticky="nsew", pady=(theme.px(6), theme.px(8)))
        form = ttk.Frame(f)
        form.grid(row=2, column=0, sticky="nsew")
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=2, minsize=theme.px(330))
        self.vars = {}              # type: Dict[str, tk.StringVar]
        self.combos = {}            # type: Dict[str, ttk.Combobox]
        rows = [("layout", "Layout"), ("die", "Die column"), ("xindex", "Die X column"),
                ("yindex", "Die Y column"), ("lot", "Lot column"), ("wafer", "Wafer column"),
                ("dataset", "Csv: Dataset column"),
                ("structure", "Structure column (long)"), ("value", "Value column (long)")]
        for i, (key, label) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=1)
            var = tk.StringVar()
            cb = ttk.Combobox(form, textvariable=var, state="readonly", width=26)
            cb.grid(row=i, column=1, sticky="w", pady=1, padx=(theme.px(6), theme.px(12)))
            cb.bind("<<ComboboxSelected>>", lambda e: self._changed())
            self.vars[key], self.combos[key] = var, cb
        self.combos["layout"].configure(values=["Wide", "Long"])
        for i, key in ((4, "default_lot"), (5, "default_wafer")):
            var = tk.StringVar()
            box = ttk.Frame(form)
            box.grid(row=i, column=2, sticky="w")
            ttk.Label(box, text="or fixed").grid(row=0, column=0, padx=(0, theme.px(4)))
            ttk.Entry(box, textvariable=var, width=12).grid(row=0, column=1)
            var.trace_add("write", lambda *a: self._changed())
            self.vars[key] = var
        # D-42 / D-46: the csv every row without a Dataset cell belongs to: one registered SEM csv (its folder's
        # path beside the name), or none
        box = ttk.Frame(form)
        box.grid(row=6, column=2, sticky="w")
        ttk.Label(box, text="or one csv").grid(row=0, column=0, padx=(0, theme.px(4)))
        self.vars["default_dataset"] = tk.StringVar(value=NONE)
        self.csv_combo = ttk.Combobox(box, textvariable=self.vars["default_dataset"], state="readonly", width=24,
                                      values=[NONE] + list(self.csv_labels))
        self.csv_combo.grid(row=0, column=1)
        self.csv_combo.bind("<<ComboboxSelected>>", lambda e: self._changed())
        sf = ttk.Frame(form)
        sf.grid(row=0, column=3, rowspan=9, sticky="nsew", padx=(theme.px(12), 0))
        sf.columnconfigure(0, weight=1)
        ttk.Label(sf, text="Structures, in order (wide)").grid(row=0, column=0, sticky="w")
        self.structs = SearchList(sf, checkable=True, height=7, on_checked=lambda keys: self._changed())
        self.structs.grid(row=1, column=0, columnspan=4, sticky="nsew")
        self.structs.tree.bind("<Alt-Up>", lambda e: self.move_structure(-1))
        self.structs.tree.bind("<Alt-Down>", lambda e: self.move_structure(1))
        ttk.Button(sf, text="Select all", command=lambda: self.structs.check_visible(True)).grid(row=2, column=0, sticky="w")
        ttk.Button(sf, text="Select none", command=lambda: self.structs.check_visible(False)).grid(row=2, column=1)
        ttk.Label(sf, text="Shift+click: a range.  Alt+Up/Down: reorder.", style="Muted.TLabel").grid(
            row=3, column=0, columnspan=3, sticky="w")
        bottom = ttk.Frame(f)
        bottom.grid(row=3, column=0, sticky="ew", pady=(theme.px(10), 0))
        bottom.columnconfigure(2, weight=1)
        ttk.Label(bottom, text="Name").grid(row=0, column=0)
        self.name_var = tk.StringVar(value=name or os.path.splitext(os.path.basename(path))[0])
        names = [str(n) for n in getattr(app, "tem_names", lambda: [])()]
        # a combobox: type a new name, or pick an existing dataset to add this file to it (D-25)
        ttk.Combobox(bottom, textvariable=self.name_var, values=names, width=24).grid(
            row=0, column=1, padx=(theme.px(6), theme.px(12)))
        self.name_var.trace_add("write", lambda *a: self._name_changed(names))
        # wraps: "names 7 csv, 6 of them registered; not registered: ..." ran under Create at 1280 (walk1)
        self.count = ttk.Label(bottom, text=self.count_text, wraplength=theme.px(380), justify="left")
        self.count.grid(row=0, column=2, sticky="w")
        self.create_btn = ttk.Button(bottom, text="Create", style="Accent.TButton", command=self.create,
                                     state="disabled")
        self.create_btn.grid(row=0, column=3, padx=(theme.px(8), 0))
        self._name_changed(names)          # Add file... opens on the dataset's own name: "Add to dataset"
        ttk.Button(bottom, text="Cancel", command=self.close).grid(row=0, column=4, padx=(theme.px(8), 0))
        self._loading = True
        app.jobs.submit(_sniff_tem, path, name="Reading %s" % os.path.basename(path), key="dialog.tem.sniff",
                        on_done=self._sniffed, on_error=lambda exc, t: self._bad("Cannot read the file: %s" % exc))

    # -- filling
    def _sniffed(self, s: Dict[str, Any]) -> None:
        if not self.alive():
            return
        self.columns = s["columns"]
        self.preview.set_data([str(i + 1) for i in range(len(s["preview"]))], s["preview_cols"], s["preview"])
        cols = [NONE] + self.columns
        for key in ("die", "xindex", "yindex", "lot", "wafer", "dataset", "structure", "value"):
            self.combos[key].configure(values=([TWO_COLUMNS] + self.columns) if key == "die" else cols)
        m = s["mapping"]
        if m is None:
            self.vars["layout"].set("Wide")
            self.vars["die"].set(TWO_COLUMNS)
            for key in ("xindex", "yindex", "lot", "wafer", "dataset", "structure", "value"):
                self.vars[key].set(NONE)
            self._order = list(self.columns)
            self.structs.set_items([(c, c) for c in self._order], keep_state=False)
        else:
            self.apply_mapping(m)
            # ui.md 3 (D-46): a file of die and value columns only, with the context bar on one csv: that csv
            if not (getattr(m, "dataset", None) or m.lot or m.wafer) and self.proposed:
                self.vars["default_dataset"].set(self._csv_label(self.proposed))
        self._loading = False
        self._changed()

    def _csv_label(self, name: Optional[str]) -> str:
        """The csv drop-down's line of a csv name (the first of that name), or "(none)"."""
        if not name:
            return NONE
        return next((lab for lab, n in self.csv_labels.items() if n == name), NONE)

    def apply_mapping(self, m: Any) -> None:
        self.vars["layout"].set("Long" if m.layout == "long" else "Wide")
        self.vars["die"].set(m.die or TWO_COLUMNS)
        for key in ("xindex", "yindex", "lot", "wafer", "dataset", "structure", "value"):
            self.vars[key].set(getattr(m, key, None) or NONE)
        self.vars["default_lot"].set(m.default_lot or "")
        self.vars["default_wafer"].set(m.default_wafer or "")
        self.vars["default_dataset"].set(self._csv_label(getattr(m, "default_dataset", "") or ""))
        used = {m.die, m.xindex, m.yindex, m.lot, m.wafer, getattr(m, "dataset", None), m.structure, m.value}
        rest = [c for c in self.columns if c not in used and c not in m.structures]
        self._order = list(m.structures) + rest
        self.structs.set_items([(c, c) for c in self._order], keep_state=False)
        self.structs.set_checked(m.structures)

    def set_fields(self, **kw: Any) -> None:
        """Test hook and keyboard path: set fields by name (layout, die, xindex, lot, default_wafer...,
        structures=[...])."""
        for key, value in kw.items():
            if key == "structures":
                self.structs.set_checked(value, notify=False)
            elif key == "default_dataset":           # a csv name (or its line), or None
                self.vars[key].set(value if value in self.csv_labels else self._csv_label(value))
            else:
                self.vars[key].set(NONE if value is None else value)
        self._changed()

    def move_structure(self, step: int) -> str:
        key = self.structs.current()
        if key is None or key not in self._order:
            return "break"
        i = self._order.index(key)
        j = max(0, min(len(self._order) - 1, i + step))
        self._order.insert(j, self._order.pop(i))
        self.structs.set_items([(c, c) for c in self._order], keep_state=True)
        self.structs.set_current(key)
        self._changed()
        return "break"

    def mapping(self) -> Any:
        from semlab.data import TemMapping

        def col(key: str) -> Optional[str]:
            v = self.vars[key].get()
            return None if v in ("", NONE, TWO_COLUMNS) else v
        checked = set(self.structs.checked())
        long = self.vars["layout"].get() == "Long"
        return TemMapping(layout="long" if long else "wide", die=col("die"), xindex=col("xindex"),
                          yindex=col("yindex"), lot=col("lot"), wafer=col("wafer"),
                          default_lot=self.vars["default_lot"].get().strip(),
                          default_wafer=self.vars["default_wafer"].get().strip(),
                          dataset=col("dataset"),
                          default_dataset=self.csv_labels.get(self.vars["default_dataset"].get(), ""),
                          structures=[] if long else [c for c in self._order if c in checked],
                          structure=col("structure") if long else None, value=col("value") if long else None)

    def _changed(self) -> None:
        if self._loading or not self.alive():
            return
        self.create_btn.configure(state="disabled")
        self.ok = False
        key = "dialog.tem.check"
        old = getattr(self, "_after", None)
        if old is not None:
            self.top.after_cancel(old)
        self._after = self.top.after(CHECK_DELAY_MS, self._check)
        self.app.hold(key, self._after)

    def _check(self) -> None:
        self._after = None
        self.app.release("dialog.tem.check")
        if not self.alive():
            return
        try:
            m = self.mapping()
        except Exception as exc:  # noqa: BLE001
            self._bad(str(exc))
            return
        self.app.jobs.submit(_check_mapping, self.path, m, [str(c["name"]) for c in self.csvs],
                             name="Checking the TEM mapping", key="dialog.tem.check",
                             on_done=self._checked, on_error=lambda exc, t: self._bad(str(exc)))

    def _checked(self, r: Dict[str, Any]) -> None:
        if not self.alive():
            return
        self.ok = True
        self.count_text = "%d values, %d dies, %d structures" % (r["n_values"], r["n_dies"], r["n_structures"])
        self.csv_text = r.get("csv_text") or ""
        if self.csv_text:              # D-42: "names 6 csv, 5 of them registered; not registered: ..."
            self.count_text += "; " + self.csv_text
        if r["warnings"]:
            self.count_text += "  (%d dies listed twice: their mean is kept)" % len(r["warnings"])
        self.count.configure(text=self.count_text, foreground=theme.COLORS["ok"])
        self.create_btn.configure(state="normal")

    def _bad(self, text: str) -> None:
        if not self.alive():
            return
        self.ok = False
        self.count_text = text.strip().splitlines()[0] if text.strip() else "The mapping does not load"
        self.count.configure(text=self.count_text, foreground=theme.COLORS["error"])
        self.create_btn.configure(state="disabled")

    def _name_changed(self, names: List[str]) -> None:
        try:
            self.create_btn.configure(text="Add to dataset" if self.name_var.get().strip() in names else "Create")
        except (tk.TclError, AttributeError):
            pass

    def create(self) -> None:
        if not self.ok:
            return
        name = self.name_var.get().strip() or "TEM"
        self.create_btn.configure(state="disabled")
        self.count.configure(text="Creating %s..." % name, foreground=theme.COLORS["muted"])
        self.app.jobs.submit(_create_from_file, self.app.ws, name, self.path, self.mapping(), self.file_id,
                             name="Creating TEM dataset %s" % name, key="dialog.tem.create",
                             on_done=lambda tid: self._created(tid, name),
                             on_error=lambda exc, t: self._bad(str(exc)))

    def _created(self, tem_id: int, name: str) -> None:
        self.created_id = tem_id
        self.app.tem_cache.drop(tem_id)
        self.app.bus.publish("datasets", kind="tem")
        self.app.set_status("TEM dataset %s created" % name, "ok")
        if self.on_created is not None:
            self.on_created(tem_id, name)
        self.close()

    def state(self) -> Dict[str, Any]:
        return {"ok": self.ok, "count": self.count_text, "csv_text": self.csv_text,
                "dataset": self.vars["dataset"].get(), "default_dataset": self.vars["default_dataset"].get(),
                "csv_choices": list(self.csv_labels), "name": self.name_var.get(),
                "n_structures_listed": len(self._order),
                "checked": len(self.structs.checked()) if self.alive() else 0,
                "preview_cells_drawn": self.preview.visible_cells() if self.alive() else (0, 0)}

    def alive(self) -> bool:
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        old = getattr(self, "_after", None)
        if old is not None:
            try:
                self.top.after_cancel(old)
            except tk.TclError:
                pass
        self.app.release("dialog.tem.check")
        if self.alive():
            self.top.destroy()


# ------------------------------------------------------------------------------------ the TEM editor

class TemEditor(object):
    """New by hand / Edit: one row per die, one column per structure; Save writes in a thread job."""

    def __init__(self, app: Any, tem_id: Optional[int] = None, seed_dies: Optional[List[Tuple[Any, ...]]] = None,
                 on_saved: Optional[Callable[[int], None]] = None, csvs: Optional[List[str]] = None) -> None:
        self.app = app
        self.tem_id = tem_id
        self.on_saved = on_saved
        self.keys = []              # type: List[Tuple[str, str, int, int]]
        self.datasets = []          # type: List[str]   D-42: the csv of each die ("" none), beside self.keys
        self.csvs = [str(c) for c in (csvs or [])]
        # (lot, wafer, x, y) or (lot, wafer, x, y, csv): the current wafer's dies as TEM writes them
        self.seed = [tuple(d) + ("",) * (5 - len(d)) for d in (seed_dies or [])]
        self.message = ""
        self.top = top = tk.Toplevel(app.root)
        top.title("TEM editor")
        top.transient(app.root)
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, "%dx%d" % (theme.px(1000), theme.px(620)))
        top.protocol("WM_DELETE_WINDOW", self.ask_close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        f = ttk.Frame(top, padding=theme.px(12))
        f.grid(row=0, column=0, sticky="nsew")
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        bar = ttk.Frame(f)
        bar.grid(row=0, column=0, sticky="ew")
        ttk.Label(bar, text="Name").grid(row=0, column=0)
        self.name_var = tk.StringVar(value="TEM by hand")
        ttk.Entry(bar, textvariable=self.name_var, width=22).grid(row=0, column=1, padx=(theme.px(6), theme.px(16)))
        self.die_vars = [tk.StringVar() for _ in range(4)]
        for i, (lab, var) in enumerate(zip(("Lot", "Wafer", "X", "Y"), self.die_vars)):
            ttk.Label(bar, text=lab).grid(row=0, column=2 + 2 * i, padx=(theme.px(4), 2))
            ttk.Entry(bar, textvariable=var, width=7 if i < 2 else 4).grid(row=0, column=3 + 2 * i)
        # D-42: DATASET, the csv of the dies, as a drop-down of the registered SEM csv (for Add die and the selection)
        ttk.Label(bar, text="Csv").grid(row=0, column=10, padx=(theme.px(8), 2))
        self.csv_var = tk.StringVar(value=NONE)
        self.csv_combo = ttk.Combobox(bar, textvariable=self.csv_var, state="readonly", width=16,
                                      values=[NONE] + self.csvs)
        self.csv_combo.grid(row=0, column=11)
        ttk.Button(bar, text="Add die", command=self.add_die).grid(row=0, column=12, padx=(theme.px(6), 0))
        self.struct_var = tk.StringVar()
        bar2 = ttk.Frame(f)
        bar2.grid(row=1, column=0, sticky="ew", pady=(theme.px(6), theme.px(6)))
        ttk.Entry(bar2, textvariable=self.struct_var, width=10).grid(row=0, column=0)
        ttk.Button(bar2, text="Add structure", command=self.add_structure).grid(row=0, column=1, padx=(theme.px(6), 0))
        ttk.Button(bar2, text="Seed dies from the current wafer", command=self.seed_dies,
                   state="normal" if self.seed else "disabled").grid(row=0, column=2, padx=(theme.px(12), 0))
        ttk.Button(bar2, text="Delete selected dies", command=self.delete_dies).grid(row=0, column=3, padx=(theme.px(12), 0))
        ttk.Button(bar2, text="Csv of selected dies", command=lambda: self.set_csv_of_selected()).grid(
            row=0, column=4, padx=(theme.px(12), 0))
        # the hint has its own line: beside the buttons it was cut by the window's edge (walk, 2048x1100)
        ttk.Label(f, text="Ctrl+V pastes a block from a spreadsheet at the current cell; Ctrl+C copies.",
                  style="Muted.TLabel").grid(row=4, column=0, sticky="w", pady=(theme.px(4), 0))
        self.grid = GridEditor(f, editable=True, on_change=self._changed)
        self.grid.grid(row=2, column=0, sticky="nsew")
        bottom = ttk.Frame(f)
        bottom.grid(row=3, column=0, sticky="ew", pady=(theme.px(8), 0))
        bottom.columnconfigure(0, weight=1)
        self.msg = ttk.Label(bottom, text="", style="Muted.TLabel")
        self.msg.grid(row=0, column=0, sticky="w")
        self.save_btn = ttk.Button(bottom, text="Save", style="Accent.TButton", command=self.save)
        self.save_btn.grid(row=0, column=1)
        ttk.Button(bottom, text="Close", command=self.ask_close).grid(row=0, column=2, padx=(theme.px(8), 0))
        if tem_id is not None:
            self._say("Loading...")
            app.jobs.submit(_load_tem_grid, app.ws, tem_id, name="Loading TEM values", key="dialog.tem.editor",
                            on_done=self._loaded, on_error=lambda exc, t: self._say(str(exc), "error"))
        else:
            self.grid.set_data([], [], [])

    def _loaded(self, d: Dict[str, Any]) -> None:
        if not self.alive():
            return
        self.name_var.set(d["name"])
        self.keys = list(d["keys"])
        self.datasets = list(d.get("datasets") or [""] * len(self.keys))
        named = [x for x in self.datasets if x and x not in self.csvs]
        if named:                  # a csv the file names that is not registered stays offered for its rows
            self.csvs += sorted(set(named))
            self.csv_combo.configure(values=[NONE] + self.csvs)
        self.grid.set_data([self._label(k, s) for k, s in zip(self.keys, self.datasets)], d["structures"],
                           d["values"])
        self._say("%d dies, %d structures" % (len(self.keys), len(d["structures"])))

    @staticmethod
    def _label(k: Tuple[str, str, int, int], csv: str = "") -> str:
        # "LOT01 / W01 (3, -1)" (D-23); "LOT01_grid: LOT01 / W01 (3, -1)" when the die names its csv (D-42)
        return ("%s: %s" % (csv, die_label(k))) if csv else die_label(k)

    def _csv(self) -> str:
        v = self.csv_var.get()
        return "" if v in ("", NONE) else v

    def set_csv_of_selected(self, csv: Optional[str] = None) -> int:
        """The dies of the selected rows take the csv of the drop-down (or `csv`; "" or "(none)": none)."""
        if csv is not None:
            self.csv_var.set(csv or NONE)
        name = self._csv()
        r0, _, r1, _ = self.grid.block()
        rows = [r for r in range(r0, r1 + 1) if 0 <= r < len(self.keys)]
        for r in rows:
            k = (self.keys[r], name)
            if any((self.keys[i], self.datasets[i]) == k for i in range(len(self.keys)) if i != r):
                self._say("Die %s is already listed" % self._label(*k), "error")
                return 0
        for r in rows:
            self.datasets[r] = name
            self.grid.rows[r] = self._label(self.keys[r], name)
        if rows:
            self.grid._changed()
        return len(rows)

    def _say(self, text: str, kind: str = "muted") -> None:
        self.message = text
        if self.alive():
            self.msg.configure(text=text, foreground=theme.COLORS.get(kind, theme.COLORS["muted"]))

    def _changed(self) -> None:
        self._say(self.grid.message or "Unsaved changes")
        self.grid.message = ""

    def add_die(self, lot: Optional[str] = None, wafer: Optional[str] = None, x: Optional[int] = None,
                y: Optional[int] = None, csv: Optional[str] = None) -> bool:
        vals = [lot, wafer, x, y]
        got = [v.get().strip() if vals[i] is None else str(vals[i]) for i, v in enumerate(self.die_vars)]
        try:
            key = (got[0], got[1], int(got[2]), int(got[3]))
        except ValueError:
            self._say("Die X and Die Y must be whole numbers", "error")
            return False
        name = self._csv() if csv is None else str(csv or "")
        if any(k == key and s == name for k, s in zip(self.keys, self.datasets)):
            self._say("Die %s is already listed" % self._label(key, name), "error")
            return False
        self.keys.append(key)
        self.datasets.append(name)
        self.grid.add_row(self._label(key, name))
        return True

    def add_structure(self, name: Optional[str] = None) -> bool:
        s = (self.struct_var.get() if name is None else name).strip()
        if not s or s in self.grid.cols:
            self._say("Give a new structure name", "error")
            return False
        self.grid.add_col(s)
        self.struct_var.set("")
        return True

    def seed_dies(self) -> int:
        n = 0
        have = set(zip(self.keys, self.datasets))
        for s in self.seed:
            k, name = tuple(s[:4]), str(s[4] or "")
            if (k, name) not in have:
                have.add((k, name))
                self.keys.append(k)
                self.datasets.append(name)
                self.grid.rows.append(self._label(k, name))
                self.grid.values.append([None] * len(self.grid.cols))
                n += 1
        self.grid._changed()
        return n

    def delete_dies(self) -> None:
        r0, _, r1, _ = self.grid.block()
        rows = list(range(r0, r1 + 1))
        self.keys = [k for i, k in enumerate(self.keys) if i not in rows]
        self.datasets = [k for i, k in enumerate(self.datasets) if i not in rows]
        self.grid.delete_rows(rows)

    def save(self) -> None:
        if not self.grid.commit_edit():
            return
        name = self.name_var.get().strip()
        if not name:
            self._say("Give the dataset a name", "error")
            return
        self.save_btn.configure(state="disabled")
        self._say("Saving...")
        values = [list(r) for r in self.grid.values]
        self.app.jobs.submit(_save_tem_grid, self.app.ws, self.tem_id, name, list(self.keys), list(self.grid.cols),
                             values, list(self.datasets), name="Saving TEM dataset %s" % name, key="dialog.tem.save",
                             on_done=self._saved, on_error=self._save_failed)

    def _saved(self, tem_id: int) -> None:
        self.tem_id = tem_id
        self.app.tem_cache.drop(tem_id)
        self.app.bus.publish("datasets", kind="tem")
        if self.alive():
            self.grid.dirty = False
            self.save_btn.configure(state="normal")
            self._say("Saved", "ok")
        if self.on_saved is not None:
            self.on_saved(tem_id)

    def _save_failed(self, exc: BaseException, text: str) -> None:
        if self.alive():
            self.save_btn.configure(state="normal")
        self._say("Not saved: %s" % exc, "error")

    def state(self) -> Dict[str, Any]:
        return {"name": self.name_var.get(), "dies": len(self.grid.rows), "structures": len(self.grid.cols),
                "datasets": sorted(set(self.datasets)), "csv_choices": [NONE] + list(self.csvs),
                "dirty": self.grid.dirty, "message": self.message, "cells_drawn": self.grid.visible_cells()}

    def alive(self) -> bool:
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def ask_close(self, answer: Optional[bool] = None) -> bool:
        if self.grid.dirty and not self.app.confirm("Unsaved changes", "Close the TEM editor without saving?",
                                                    answer=answer):
            return False
        self.close()
        return True

    def close(self) -> None:
        if self.alive():
            self.top.destroy()
