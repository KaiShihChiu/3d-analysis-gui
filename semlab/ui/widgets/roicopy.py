"""Use for other csv... (the Place page's ROIs of the structure Lines between bars, D-57 third round: "other csv can
share this ROI too"): the project's other csv that have the care area, each with a tick box; OK copies the ROIs to the
ticked ones (`Workspace.copy_rois`, in a job by the page).

    RoiCopyDialog(app, csvs, on_ok, source="")

`csvs`: [(id, display name)]; `on_ok(names)` with the display names ticked. The Toplevel is placed by
`app.place_window` (cloaked under test, D-18). `page_state()` keys: lines (names), ticked (names), ok_enabled, message.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Sequence, Tuple

from semlab.ui import theme


class RoiCopyDialog(object):
    def __init__(self, app: Any, csvs: Sequence[Tuple[int, str]], on_ok: Callable[[List[str]], None],
                 source: str = "") -> None:
        from semlab.ui.widgets.names import window_size
        self.app = app
        self.csvs = [(int(i), str(n)) for i, n in csvs]
        self.on_ok = on_ok
        self.message = ""
        P = theme.px
        size = window_size(app, 420, 360)            # before the Toplevel exists (D-18)
        self.top = top = tk.Toplevel(app.root)
        top.title("Use the ROIs for other csv")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(1, weight=1)
        pad = P(8)
        ttk.Label(top, text="The ROIs of csv %s go to the ticked csv (they replace the ROIs kept there)." % (
            source or "this one"), wraplength=P(380), justify="left").grid(row=0, column=0, sticky="w", padx=pad,
                                                                           pady=(pad, P(4)))
        host = ttk.Frame(top)
        host.grid(row=1, column=0, sticky="nsew", padx=pad)
        host.columnconfigure(0, weight=1)
        host.rowconfigure(0, weight=1)
        canvas = tk.Canvas(host, highlightthickness=0, background=theme.COLORS["bg"], height=P(160))
        bar = ttk.Scrollbar(host, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        inner = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e=None: canvas.configure(scrollregion=canvas.bbox("all")), add="+")
        self.vars = []      # type: List[tk.BooleanVar]
        for i, (_did, name) in enumerate(self.csvs):
            v = tk.BooleanVar(master=top, value=False)
            v.trace_add("write", lambda *a: self._check())
            ttk.Checkbutton(inner, text=name, variable=v).grid(row=i, column=0, sticky="w")
            self.vars.append(v)
        low = ttk.Frame(top)
        low.grid(row=2, column=0, sticky="ew", padx=pad, pady=(P(6), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text="", style="Muted.TLabel")
        self.msg.grid(row=0, column=0, sticky="w")
        self.ok_btn = ttk.Button(low, text="Copy the ROIs", style="Accent.TButton", width=-4,
                                 command=lambda: self.act_ok())
        self.ok_btn.grid(row=0, column=1, padx=(P(6), 0))
        ttk.Button(low, text="Cancel", width=-4, command=self.close).grid(row=0, column=2, padx=(P(4), 0))
        self._check()

    def _check(self) -> None:
        n = len(self.ticked())
        self.message = ("Tick the csv that take these ROIs." if not self.csvs else
                        "No csv ticked." if not n else "%d of %d csv ticked." % (n, len(self.csvs)))
        self.msg.configure(text=self.message)
        self.ok_btn.state(["!disabled"] if n else ["disabled"])

    def ticked(self) -> List[str]:
        return [name for (_i, name), v in zip(self.csvs, self.vars) if v.get()]

    def act_tick(self, names: Sequence[str]) -> None:
        """Tests: tick exactly the csv named."""
        for (_i, name), v in zip(self.csvs, self.vars):
            v.set(name in names)

    def act_ok(self) -> bool:
        if "disabled" in self.ok_btn.state():
            return False
        names = self.ticked()
        self.close()
        self.on_ok(names)
        return True

    def page_state(self) -> Dict[str, Any]:
        return {"lines": [n for _i, n in self.csvs], "ticked": self.ticked(),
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
