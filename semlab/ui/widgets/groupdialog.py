"""Group as collection... and Edit members (ui.md section 3, D-25, D-44): the SEM csv files listed with the
full path of their folder, so that two csv of one name in two folders are told apart; the members are
the selected lines (Ctrl+click adds or removes one, Shift+click a range).

    GroupDialog(app, csvs, chosen, on_ok, name=None, edit=None)

`csvs`: [{"id", "name", "path" (the folder), "rows"}]; `chosen`: the dataset ids selected at open;
`on_ok(name, ids, wafer_by)`; `edit`: the collection's name when its members are edited (no name field then);
`wafer_by` (D-41, D-45): "A wafer is" Each csv ('dataset', the default) or Lot + Wafer id ('ids').
The Toplevel is placed by `app.place_window` (cloaked under test, D-18). `page_state()` keys: wafer_by, lines
[(name, path)], path_cells (the Path cells as drawn), chosen (names), name, ok_enabled, message.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence

from semlab.ui import theme
from semlab.ui.widgets.card import Card
from semlab.ui.widgets.tooltip import Tooltip
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable


class GroupDialog(object):
    def __init__(self, app: Any, csvs: Sequence[Dict[str, Any]], chosen: Sequence[int],
                 on_ok: Callable[[str, List[int], str], None], name: Optional[str] = None,
                 edit: Optional[str] = None, wafer_by: str = "dataset") -> None:
        from semlab.ui.widgets.names import window_size
        self.app = app
        self.csvs = list(csvs)
        self.on_ok = on_ok
        self.edit = edit
        self.message = ""
        P = theme.px
        size = window_size(app, 760, 520)            # before the Toplevel exists (D-18)
        self.top = top = tk.Toplevel(app.root)
        top.title("Members of %s" % edit if edit else "Group as collection")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        pad = P(8)
        c = self.card = Card(top, "Members of the collection %s" % edit if edit else "A new collection of SEM csv")
        c.grid(row=0, column=0, sticky="nsew", padx=pad, pady=(pad, 0))
        b = c.body
        b.columnconfigure(1, weight=1)
        b.rowconfigure(3, weight=1)
        self.name_var = tk.StringVar(value=name or "")
        if not edit:
            ttk.Label(b, text="Name").grid(row=0, column=0, sticky="w", padx=(0, P(6)))
            e = ttk.Entry(b, textvariable=self.name_var)
            e.grid(row=0, column=1, sticky="ew")
            self.name_var.trace_add("write", lambda *a: self._check())
        # D-41, D-45: what a wafer of the collection is; Each csv by default, a small choice on the second line
        self.wafer_by = tk.StringVar(value=wafer_by if wafer_by in ("dataset", "ids") else "dataset")
        wb = ttk.Frame(b)
        wb.grid(row=1, column=0, columnspan=2, sticky="w", pady=(P(4), 0))
        ttk.Label(wb, text="A wafer is", style="Muted.TLabel").pack(side="left", padx=(0, P(6)))
        for value, text in (("dataset", "Each csv"), ("ids", "Lot + Wafer id")):
            ttk.Radiobutton(wb, text=text, value=value, variable=self.wafer_by).pack(side="left", padx=(0, P(8)))
        ttk.Label(b, text="The selected lines are the members: Ctrl+click adds or removes a csv, Shift+click a "
                          "range. Path is the folder of each file.", style="Muted.TLabel", wraplength=P(700),
                  justify="left").grid(row=2, column=0, columnspan=2, sticky="w", pady=(P(6), P(4)))
        cols = [Column("name", "Name", width=P(180)), Column("path", "Path", width=P(380), cut="middle"),
                Column("rows", "Rows", width=P(80), anchor="e", fmt=lambda v: "{:,}".format(v) if v is not None else "")]
        self.table = VirtualTable(b, cols, jobs=app.jobs, selectmode="extended", empty_text="No SEM csv",
                                  job_name="Members", on_select=self._check)
        self.table.grid(row=3, column=0, columnspan=2, sticky="nsew")
        self.table.set_rows(ColumnSource([[d["name"] for d in self.csvs], [d["path"] for d in self.csvs],
                                          [d.get("rows") for d in self.csvs]]))
        self.table.fit_columns()
        self.table.columns[1].width = min(self.table.columns[1].width, P(420))
        self.table.widths_changed()
        self.tip = Tooltip(self.table.body, self._tip)
        low = ttk.Frame(top)
        low.grid(row=1, column=0, sticky="ew", padx=pad, pady=(P(6), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text="", style="Muted.TLabel")
        self.msg.grid(row=0, column=0, sticky="w")
        self.ok_btn = ttk.Button(low, text="Save members" if edit else "Group", style="Accent.TButton", width=-4,
                                 command=lambda: self.act_ok())
        self.ok_btn.grid(row=0, column=1, padx=(P(6), 0))
        ttk.Button(low, text="Cancel", width=-4, command=self.close).grid(row=0, column=2, padx=(P(4), 0))
        ids = [int(d["id"]) for d in self.csvs]
        self.table.select([ids.index(int(i)) for i in chosen if int(i) in ids], see=False)    # calls _check

    def _tip(self, e: Any) -> Optional[str]:
        hit = self.table.cell_at(e.x, e.y)
        if hit is None or hit[1] != 1:
            return None
        path = self.csvs[hit[0]]["path"]
        return path if self.table.cell_text(hit[0], "path") != path else None

    def chosen_ids(self) -> List[int]:
        return [int(self.csvs[r]["id"]) for r in self.table.selection()]

    def _check(self) -> None:
        n = len(self.table.selection())
        name = self.name_var.get().strip()
        if not n:
            text = "Select at least one csv."
        elif not self.edit and not name:
            text = "%d csv selected; give the collection a name." % n
        else:
            text = "%d of %d csv selected." % (n, len(self.csvs))
        self.message = text
        self.msg.configure(text=text)
        ok = n > 0 and (bool(self.edit) or bool(name))
        self.ok_btn.state(["!disabled"] if ok else ["disabled"])

    def act_choose(self, names: Sequence[str]) -> None:
        """Tests: the members become the csv named `names` (each name once; a path tells two apart:
        "name|path")."""
        rows = []
        for n in names:
            nm, _, path = str(n).partition("|")
            hit = [k for k, d in enumerate(self.csvs) if d["name"] == nm and (not path or d["path"] == path)]
            if len(hit) != 1:
                raise KeyError("%s matches %d csv" % (n, len(hit)))
            rows.append(hit[0])
        self.table.select(rows, see=False)

    def act_ok(self) -> bool:
        if "disabled" in self.ok_btn.state():
            return False
        name, ids, by = self.name_var.get().strip(), self.chosen_ids(), self.wafer_by.get()
        self.close()
        self.on_ok(name, ids, by)
        return True

    def act_wafer_by(self, value: str) -> None:
        """Tests: "A wafer is" set to 'dataset' (Each csv) or 'ids' (Lot + Wafer id)."""
        if value not in ("dataset", "ids"):
            raise ValueError(value)
        self.wafer_by.set(value)

    def page_state(self) -> Dict[str, Any]:
        return {"wafer_by": self.wafer_by.get(), "lines": [(d["name"], d["path"]) for d in self.csvs],
                "path_cells": [self.table.cell_text(k, "path") for k in range(len(self.csvs))],
                "chosen": [self.csvs[r]["name"] for r in self.table.selection()], "name": self.name_var.get(),
                "ok_enabled": "disabled" not in self.ok_btn.state(), "message": self.message}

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
