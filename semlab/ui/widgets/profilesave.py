"""Save profile... (the Place page's Refine step, D-61 / W13-profile-export): a folder, and what to save.

    ProfileSaveDialog(app, csv, ca, site, n_sites, on_ok, folder="")

Two choices (this site, or every site of the csv: `n_sites`) and a tick "Image with markers" (off: a 2000 x 2000 px image per
site is large). `on_ok(folder, scope, image)` with scope "site" | "all". The Toplevel is placed by `app.place_window` (cloaked
under test, D-18); the folder is asked with `app.ask_directory` (the answer in test mode). `page_state()` keys: scope, image,
folder, ok_enabled, message.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, Optional

from semlab.ui import theme


class ProfileSaveDialog(object):
    def __init__(self, app: Any, csv: str, ca: str, site: Optional[int], n_sites: int,
                 on_ok: Callable[[str, str, bool], None], folder: str = "") -> None:
        from semlab.ui.widgets.names import window_size
        self.app = app
        self.on_ok = on_ok
        self.message = ""
        self.n_sites = int(n_sites)
        P = theme.px
        size = window_size(app, 460, 300)            # before the Toplevel exists (D-18)
        self.top = top = tk.Toplevel(app.root)
        top.title("Save profile")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        pad = P(8)
        ttk.Label(top, text="Both profiles of csv %s, care area %s, with the point in use and the lines not found: "
                            "wide PNG files with their legend, the profile numbers as csv, and one positions file "
                            "with a row for every line asked for." % (csv, ca or "(none)"), wraplength=P(420),
                  justify="left").grid(row=0, column=0, sticky="w", padx=pad, pady=(pad, P(6)))
        self.scope_var = tk.StringVar(master=top, value="site")
        ttk.Radiobutton(top, text="This site (site %s)" % ("?" if site is None else site), value="site",
                        variable=self.scope_var).grid(row=1, column=0, sticky="w", padx=pad)
        ttk.Radiobutton(top, text="Every site of the csv (%d sites)" % self.n_sites, value="all",
                        variable=self.scope_var).grid(row=2, column=0, sticky="w", padx=pad)
        self.image_var = tk.BooleanVar(master=top, value=False)
        ttk.Checkbutton(top, text="Image with markers (a large PNG for every site)", variable=self.image_var).grid(
            row=3, column=0, sticky="w", padx=pad, pady=(P(4), 0))
        row = ttk.Frame(top)
        row.grid(row=4, column=0, sticky="ew", padx=pad, pady=(P(8), 0))
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text="Folder").grid(row=0, column=0)
        self.folder_var = tk.StringVar(master=top, value=folder)
        self.folder_var.trace_add("write", lambda *a: self._check())
        ttk.Entry(row, textvariable=self.folder_var).grid(row=0, column=1, sticky="ew", padx=(P(4), P(4)))
        ttk.Button(row, text="Browse...", width=-4, command=lambda: self.act_browse()).grid(row=0, column=2)
        low = ttk.Frame(top)
        low.grid(row=5, column=0, sticky="ew", padx=pad, pady=(P(10), pad))
        low.columnconfigure(0, weight=1)
        self.msg = ttk.Label(low, text="", style="Muted.TLabel")
        self.msg.grid(row=0, column=0, sticky="w")
        self.ok_btn = ttk.Button(low, text="Save", style="Accent.TButton", width=-4, command=lambda: self.act_ok())
        self.ok_btn.grid(row=0, column=1, padx=(P(6), 0))
        ttk.Button(low, text="Cancel", width=-4, command=self.close).grid(row=0, column=2, padx=(P(4), 0))
        self._check()

    def _check(self) -> None:
        ok = bool(self.folder_var.get().strip())
        self.message = "" if ok else "Choose the folder the files go to."
        self.msg.configure(text=self.message)
        self.ok_btn.state(["!disabled"] if ok else ["disabled"])

    def act_browse(self, answer: Optional[str] = None) -> Optional[str]:
        """The folder chooser (in test mode the answer given)."""
        got = self.app.ask_directory("Folder for the profiles", answer=answer)
        if got:
            self.folder_var.set(got)
        return got

    def act_set(self, scope: Optional[str] = None, image: Optional[bool] = None, folder: Optional[str] = None) -> None:
        """Tests: set the choices."""
        if scope in ("site", "all"):
            self.scope_var.set(scope)
        if image is not None:
            self.image_var.set(bool(image))
        if folder is not None:
            self.folder_var.set(folder)

    def act_ok(self) -> bool:
        if "disabled" in self.ok_btn.state():
            return False
        folder, scope, image = self.folder_var.get().strip(), self.scope_var.get(), bool(self.image_var.get())
        self.close()
        self.on_ok(folder, scope, image)
        return True

    def page_state(self) -> Dict[str, Any]:
        return {"scope": self.scope_var.get(), "image": bool(self.image_var.get()), "folder": self.folder_var.get(),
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
