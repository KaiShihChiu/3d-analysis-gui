"""Assign to csv... (ui.md section 3; decisions D-42, D-46): a TEM dataset's rows grouped by what they say now (a
csv name, a lot and wafer, or nothing), each group given one of the registered SEM csv (or none). Apply writes
the changed groups through `Workspace.assign_tem` in one job; the TEM matched to SEM data is then matched again.

    TemAssignDialog(app, tem_id, tem_name, csvs, on_done=None)

`csvs`: [{"id", "name", "path"}] the registered SEM csv (the path beside the name tells two of one name apart).
The groups are read by a thread job (`tem_groups`). The Toplevel is placed by `app.place_window` (cloaked under
test, D-18). `page_state()` keys: groups [{"says", "dies", "values", "csv"}], changed, message, ok_enabled.
"""
import os
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.widgets import hscroll
from semlab.ui.widgets.card import Card

NONE = "(none)"


def tem_groups(ctx: Any, ws: Any, tem_id: int) -> List[Dict[str, Any]]:
    """Thread job: the TEM dataset's rows by (DATASET, LOTID, WAFERID): what they say, dies, values."""
    t = ws.tem_values(int(tem_id))
    if "DATASET" in t.columns:
        ds = t["DATASET"].astype(object).where(t["DATASET"].notna(), "").astype(str).str.strip()
    else:
        import pandas as pd
        ds = pd.Series([""] * len(t), index=t.index)
    k = t.assign(_DS=ds.to_numpy())
    out = []
    for (d, lot, waf), g in k.groupby(["_DS", "LOTID", "WAFERID"], sort=True, observed=True):
        out.append({"dataset": str(d), "lot": str(lot), "wafer": str(waf),
                    "dies": int(len(g[["XINDEX", "YINDEX"]].drop_duplicates())), "values": int(len(g)),
                    "keys": [(str(lot), str(waf), int(x), int(y)) for x, y in
                             g[["XINDEX", "YINDEX"]].drop_duplicates().itertuples(index=False)]})
    return out


def says_text(g: Dict[str, Any]) -> str:
    """What a group says now, as the dialog lists it."""
    where = ("lot %s, wafer %s" % (g["lot"], g["wafer"]) if g["lot"] else "wafer %s" % g["wafer"]) \
        if (g["lot"] or g["wafer"]) else "no lot or wafer"
    return ("csv %s; %s" % (g["dataset"], where)) if g["dataset"] else where


def assign_job(ctx: Any, ws: Any, tem_id: int, groups: List[Dict[str, Any]],
               picks: List[Tuple[int, Optional[int]]]) -> int:
    """Thread job: each picked group (index, SEM dataset id or None) is the rows that say what it says (its csv
    cell, lot and wafer), nothing else. Written by `assign_tem`: by its csv name when it names one (or when it is
    the only group that names none), else by its dies when no other group has a row on one of them; a group that
    shares a die with another group (the same lot and wafer under another csv cell) is written row by row
    (`assign_said`), so the other group's rows on that die stay as they are. Returns the rows changed."""
    import pandas as pd
    n = 0
    empty = [g for g in groups if not g["dataset"]]
    for k, sid in picks:
        ctx.check()
        g = groups[int(k)]
        if g["dataset"] or len(empty) == 1:
            rows = pd.DataFrame({"DATASET": [g["dataset"]]})
        else:
            mine = set(tuple(x) for x in g["keys"])
            shared = any(mine & set(tuple(x) for x in o["keys"]) for j, o in enumerate(groups) if j != int(k))
            if shared:
                n += assign_said(ws, int(tem_id), g, sid)
                continue
            rows = pd.DataFrame(g["keys"], columns=["LOTID", "WAFERID", "XINDEX", "YINDEX"])
        n += int(ws.assign_tem(int(tem_id), sid, rows=rows))
    return n


def assign_said(ws: Any, tem_id: int, g: Dict[str, Any], sid: Optional[int]) -> int:
    """The rows of `g` alone (csv cell, lot and wafer as `tem_groups` reads them) take the csv `sid` (None: no
    csv), as `assign_tem` would (a value of the same die and structure already under that name gives way)."""
    import pandas as pd
    t = ws.tem_values(int(tem_id))
    name = ""
    if sid is not None:
        hit = ws.sem_datasets()
        hit = hit.loc[hit["id"] == int(sid)]
        if not len(hit):
            raise ValueError("There is no SEM dataset with id %s." % sid)
        name = str(hit["name"].iloc[0])
    ds = t["DATASET"].astype(object).where(t["DATASET"].notna(), "").astype(str).str.strip() \
        if "DATASET" in t.columns else pd.Series([""] * len(t), index=t.index)
    said = (ds == g["dataset"]) & (t["LOTID"].astype(str) == g["lot"]) & (t["WAFERID"].astype(str) == g["wafer"])
    said &= ds != name
    if not said.any():
        return 0
    new = t.copy()
    new["DATASET"] = ds
    new.loc[said, "DATASET"] = name
    keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX", "STRUCTURE", "DATASET"]
    moved, others = new.loc[said], new.loc[~said]
    taken = set(tuple(r) for r in moved[keys].astype(str).to_numpy().tolist())
    gone = [tuple(r) in taken for r in others[keys].astype(str).to_numpy().tolist()]
    out = pd.concat([others.loc[[not x for x in gone]], moved], ignore_index=True)
    ws.replace_tem_values(int(tem_id), out, structures=t.attrs.get("structures"))
    return int(said.sum())


def csv_label(c: Dict[str, Any]) -> str:
    return "%s   %s" % (c["name"], c.get("path") or "")


class TemAssignDialog(object):
    def __init__(self, app: Any, tem_id: int, tem_name: str, csvs: Sequence[Dict[str, Any]],
                 on_done: Optional[Callable[[int], None]] = None) -> None:
        from semlab.ui.widgets.names import window_size
        self.app = app
        self.tem_id = int(tem_id)
        self.tem_name = tem_name
        self.csvs = list(csvs)
        self.on_done = on_done
        self.groups = []            # type: List[Dict[str, Any]]
        self.picks = {}             # type: Dict[int, Optional[int]]   group index -> csv id (None: none)
        self.message = "Reading the TEM dataset..."
        P = theme.px
        size = window_size(app, 760, 440)            # before the Toplevel exists (D-18)
        self.top = top = tk.Toplevel(app.root)
        top.title("Assign %s to csv" % tem_name)
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        pad = P(8)
        c = self.card = Card(top, "The rows of %s by what they say" % tem_name)
        c.grid(row=0, column=0, sticky="nsew", padx=pad, pady=(pad, 0))
        b = c.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(1, weight=1)
        ttk.Label(b, text="Each group of rows belongs to the SEM csv you pick for it; the alignment and the "
                          "models then find its wafer through that csv.", style="Muted.TLabel",
                  wraplength=P(700), justify="left").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, P(4)))
        self.tree_host = hscroll.host(b)        # W15 L: the bar under the list
        self.tree = ttk.Treeview(self.tree_host, columns=("dies", "values", "csv"), show="tree headings",
                                 selectmode="extended", height=8)
        self.tree.heading("#0", text="What the rows say", anchor="w")
        self.tree.heading("dies", text="Dies", anchor="e")
        self.tree.heading("values", text="Values", anchor="e")
        self.tree.heading("csv", text="Csv", anchor="w")
        self.tree.column("#0", width=P(260), stretch=True)
        self.tree.column("dies", width=P(50), anchor="e", stretch=False)
        self.tree.column("values", width=P(60), anchor="e", stretch=False)
        self.tree.column("csv", width=P(260), stretch=True)
        hscroll.seal(self.tree_host, self.tree)
        self.tree_host.grid(row=1, column=0, sticky="nsew")
        sb = ttk.Scrollbar(b, orient="vertical", command=self.tree.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        pick = ttk.Frame(b)
        pick.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(P(6), 0))
        pick.columnconfigure(1, weight=1)
        ttk.Label(pick, text="Csv of the selected rows").grid(row=0, column=0, sticky="w", padx=(0, P(6)))
        self.csv_var = tk.StringVar(value=NONE)
        self.csv_combo = ttk.Combobox(pick, textvariable=self.csv_var, state="readonly",
                                      values=[NONE] + [csv_label(x) for x in self.csvs])
        self.csv_combo.grid(row=0, column=1, sticky="ew")
        self.csv_combo.bind("<<ComboboxSelected>>", lambda e=None: self.act_pick(self.csv_var.get()), add="+")
        low = ttk.Frame(top)
        low.grid(row=1, column=0, sticky="ew", padx=pad, pady=(P(6), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text=self.message, style="Muted.TLabel")
        self.msg.grid(row=0, column=0, sticky="w")
        self.ok_btn = ttk.Button(low, text="Apply", style="Accent.TButton", width=-4, command=lambda: self.act_ok())
        self.ok_btn.grid(row=0, column=1, padx=(P(6), 0))
        self.ok_btn.state(["disabled"])
        ttk.Button(low, text="Cancel", width=-4, command=self.close).grid(row=0, column=2, padx=(P(4), 0))
        app.jobs.submit(tem_groups, app.ws, self.tem_id, name="Reading %s" % tem_name, key="dialog.tem.assign",
                        on_done=self._loaded, on_error=lambda exc, t: self._say("Cannot read it: %s" % exc))

    def _say(self, text: str) -> None:
        self.message = text
        if self.alive():
            self.msg.configure(text=text)

    def _loaded(self, groups: List[Dict[str, Any]]) -> None:
        if not self.alive():
            return
        self.groups = list(groups)
        self._fill()
        self.tree.selection_set([str(k) for k in range(len(self.groups))] if len(self.groups) == 1 else [])
        self._say("%d group%s of rows" % (len(self.groups), "" if len(self.groups) == 1 else "s"))

    def _csv_name(self, sid: Optional[int]) -> str:
        if sid is None:
            return NONE
        hit = next((c for c in self.csvs if int(c["id"]) == int(sid)), None)
        return hit["name"] if hit else str(sid)

    def _fill(self) -> None:
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        shown = []
        for k, g in enumerate(self.groups):
            now = self._csv_name(self.picks[k]) + "   (changed)" if k in self.picks else (g["dataset"] or NONE)
            self.tree.insert("", "end", iid=str(k), text=says_text(g), values=(g["dies"], g["values"], now))
            shown.append((says_text(g), (g["dies"], g["values"], now)))
        hscroll.reset(self.tree)
        hscroll.fit_items(self.tree, shown, grow="csv")
        keep = [k for k in keep if self.tree.exists(k)]
        if keep:
            self.tree.selection_set(keep)
        self.ok_btn.state(["!disabled"] if self.picks else ["disabled"])

    def act_select(self, indices: Sequence[int]) -> None:
        """Tests and the keyboard: select groups by index."""
        self.tree.selection_set([str(int(k)) for k in indices])

    def act_pick(self, csv: Any) -> int:
        """The selected groups take the csv `csv` (its name, its label with the path, its id, or "(none)")."""
        sid = None
        if csv not in (None, NONE, ""):
            hit = [c for c in self.csvs if csv == c["id"] or str(csv) in (c["name"], csv_label(c))]
            if not hit:          # "W01_LE" for W01_LE.csv, as TEM writes it (contracts 1.8)
                base = str(csv).lower()
                hit = [c for c in self.csvs if os.path.splitext(str(c["name"]))[0].lower() == base]
            if len(hit) != 1:
                self._say("%s names %d csv" % (csv, len(hit)))
                return 0
            sid = int(hit[0]["id"])
        sel = [int(i) for i in self.tree.selection()]
        if not sel:
            self._say("Select the rows first.")
            return 0
        for k in sel:
            self.picks[k] = sid
        self._fill()
        self._say("%d group%s to %s; Apply writes it" % (len(sel), "" if len(sel) == 1 else "s",
                                                           self._csv_name(sid)))
        return len(sel)

    def act_ok(self) -> bool:
        if not self.picks or not self.groups:
            return False
        picks = sorted(self.picks.items())
        self.ok_btn.state(["disabled"])
        self._say("Writing...")
        self.app.jobs.submit(assign_job, self.app.ws, self.tem_id, list(self.groups), picks,
                             name="Assigning %s to csv" % self.tem_name, key="dialog.tem.assign.apply",
                             on_done=self._applied, on_error=lambda exc, t: self._say("Not written: %s" % exc))
        return True

    def _applied(self, n: int) -> None:
        self.app.tem_cache.drop(self.tem_id)
        self.app.bus.publish("datasets", kind="tem")
        self.app.set_status("%s: %d TEM value%s assigned" % (self.tem_name, n, "" if n == 1 else "s"), "ok")
        if self.on_done is not None:
            self.on_done(n)
        self.close()

    def page_state(self) -> Dict[str, Any]:
        return {"groups": [{"says": says_text(g), "dies": g["dies"], "values": g["values"],
                            "csv": self._csv_name(self.picks[k]) if k in self.picks else (g["dataset"] or NONE)}
                           for k, g in enumerate(self.groups)],
                "changed": len(self.picks), "message": self.message,
                "ok_enabled": "disabled" not in self.ok_btn.state()}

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
