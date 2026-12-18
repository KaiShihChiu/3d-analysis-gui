"""Choose csv... of the batch (W11-ui-recipe, D-58): the SEM csv listed with their care areas; the selected lines are the csv a
recipe is run on (Ctrl+click adds or removes one, Shift+click a range); "Collection" selects one collection's members.

    ChooseCsvDialog(app, csvs, collections, chosen, carearea, on_ok)

`csvs`: [{"id", "name", "careareas", "rows", "same"}]; `collections`: [(name, [ids])]; `chosen`: the ids selected at open;
`on_ok(ids)`. The Toplevel is placed by `app.place_window` (cloaked under test, D-18).
page_state(): lines [(name, care areas)], chosen (names), message, ok_enabled, collection.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.widgets.card import Card
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable


class ChooseCsvDialog(object):
    def __init__(self, app: Any, csvs: Sequence[Dict[str, Any]], collections: Sequence[Tuple[str, List[int]]],
                 chosen: Sequence[int], carearea: str, on_ok: Callable[[List[int]], None]) -> None:
        from semlab.ui.widgets.names import window_size
        self.app = app
        self.csvs = list(csvs)
        self.collections = list(collections)
        self.carearea = carearea
        self.on_ok = on_ok
        self.message = ""
        P = theme.px
        size = window_size(app, 620, 460)            # before the Toplevel exists (D-18)
        self.top = top = tk.Toplevel(app.root)
        top.title("Choose csv")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        pad = P(8)
        c = self.card = Card(top, "The csv a recipe is run on (care area %s)" % (carearea or "(none)"))
        c.grid(row=0, column=0, sticky="nsew", padx=pad, pady=(pad, 0))
        b = c.body
        b.columnconfigure(1, weight=1)
        b.rowconfigure(2, weight=1)
        ttk.Label(b, text="Collection").grid(row=0, column=0, sticky="w", padx=(0, P(6)))
        self.coll_var = tk.StringVar(value="")
        self.coll_cb = ttk.Combobox(b, textvariable=self.coll_var, state="readonly",
                                    values=[n for n, _m in self.collections])
        self.coll_cb.grid(row=0, column=1, sticky="ew")
        self.coll_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_collection(self.coll_var.get()))
        ttk.Label(b, text="The selected lines are the csv: Ctrl+click adds or removes one, Shift+click a range. A csv of "
                          "another care area is left out.", style="Muted.TLabel", wraplength=P(560), justify="left").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(P(6), P(4)))
        cols = [Column("name", "Name", width=P(200)), Column("cas", "Care areas", width=P(150)),
                Column("rows", "Rows", width=P(80), anchor="e", fmt=lambda v: "{:,}".format(v) if v is not None else "")]
        self.table = VirtualTable(b, cols, jobs=app.jobs, selectmode="extended", empty_text="No SEM csv",
                                  job_name="Csv of the batch", on_select=self._check)
        self.table.grid(row=2, column=0, columnspan=2, sticky="nsew")
        self.table.set_rows(ColumnSource([[d["name"] for d in self.csvs], [", ".join(d["careareas"]) for d in self.csvs],
                                          [d.get("rows") for d in self.csvs]]))
        self.table.fit_columns()
        low = ttk.Frame(top)
        low.grid(row=1, column=0, sticky="ew", padx=pad, pady=(P(6), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text="", style="Muted.TLabel")
        self.msg.grid(row=0, column=0, sticky="w")
        self.ok_btn = ttk.Button(low, text="Choose", style="Accent.TButton", width=-4, command=lambda: self.act_ok())
        self.ok_btn.grid(row=0, column=1, padx=(P(6), 0))
        ttk.Button(low, text="Cancel", width=-4, command=self.close).grid(row=0, column=2, padx=(P(4), 0))
        ids = [int(d["id"]) for d in self.csvs]
        self.table.select([ids.index(int(i)) for i in chosen if int(i) in ids], see=False)

    def chosen_ids(self) -> List[int]:
        return [int(self.csvs[r]["id"]) for r in self.table.selection()]

    def _check(self) -> None:
        sel = [self.csvs[r] for r in self.table.selection()]
        same = [d for d in sel if d["same"]]
        if not sel:
            text = "Select at least one csv."
        elif len(same) < len(sel):
            text = "%d csv selected; %d of another care area will be left out." % (len(sel), len(sel) - len(same))
        else:
            text = "%d of %d csv selected." % (len(sel), len(self.csvs))
        self.message = text
        self.msg.configure(text=text)
        self.ok_btn.state(["!disabled"] if sel else ["disabled"])

    def act_collection(self, name: str) -> bool:
        """Select the members of the collection `name`."""
        hit = [m for n, m in self.collections if n == name]
        if not hit:
            return False
        ids = [int(d["id"]) for d in self.csvs]
        self.coll_var.set(name)
        self.table.select([ids.index(int(i)) for i in hit[0] if int(i) in ids], see=False)
        return True

    def act_choose(self, names: Sequence[str]) -> None:
        """Tests: the selection becomes the csv named `names`."""
        rows = []
        for n in names:
            hit = [k for k, d in enumerate(self.csvs) if d["name"] == n]
            if len(hit) != 1:
                raise KeyError("%s matches %d csv" % (n, len(hit)))
            rows.append(hit[0])
        self.table.select(rows, see=False)

    def act_ok(self) -> bool:
        if "disabled" in self.ok_btn.state():
            return False
        ids = self.chosen_ids()
        self.close()
        self.on_ok(ids)
        return True

    def close(self) -> None:
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        if getattr(self.app, "choose_csv_dialog", None) is self:
            self.app.choose_csv_dialog = None

    def page_state(self) -> Dict[str, Any]:
        return {"lines": [(d["name"], ", ".join(d["careareas"])) for d in self.csvs],
                "chosen": [self.csvs[r]["name"] for r in self.table.selection()], "message": self.message,
                "ok_enabled": "disabled" not in self.ok_btn.state(), "collection": self.coll_var.get()}
