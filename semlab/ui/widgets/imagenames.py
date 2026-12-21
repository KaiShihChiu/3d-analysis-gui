"""Image names... (ui.md section 3; contracts 1.7, decision D-15; acceptance B11, B11a).

The project's patterns above the built-in ones; the image files that match no pattern, with their
count; **Add from an example**: pick an unmatched file, mark its site number and, when it has one,
its channel text; the program proposes a template (`suggest_image_pattern`), the user may edit it and
name the channel, and the preview says at once "matches 310 of 320; 10 unmatched" with the first
unmatched names and, per channel, the count of sites (`preview_image_patterns`). A template that
cannot be used says why (`check_image_pattern`). **Save** re-reads the names of the registered files
in a job (`Workspace.save_image_patterns`); no folder is walked again.

Opened from the Registry (button above the file table) and the Images tab. Every read is a thread job.
`page_state()` and the `act_*` methods are the test hook.
"""
import os
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence

from semlab.ui import theme
from semlab.ui.widgets import hscroll
from semlab.ui.widgets.card import Card

PREVIEW_DELAY_MS = 150
SHOW_UNMATCHED = 300


def _load_job(ctx: Any, ws: Any) -> Dict[str, Any]:
    from semlab.data import DEFAULT_IMAGE_PATTERNS
    project = ws.image_patterns()
    files = ws.files()
    files = files.loc[files["status"] != "missing"]
    um = files.loc[files["kind"] == "image_unmatched"]
    reg = files.loc[files["kind"].isin(["image", "image_unmatched"])]
    try:                # D-37 (E-205): the workspace's spellings, so the preview shows what Save stores
        imgs = ws.images()
        channels = [str(c) for c in imgs["channel"].unique()] if len(imgs) else []
    except Exception:  # noqa: BLE001 - a preview without them spells channels from the patterns
        channels = []
    return {"project": [p.to_dict() for p in project], "defaults": [p.to_dict() for p in DEFAULT_IMAGE_PATTERNS],
            "unmatched": [str(p) for p in um["path"]], "paths": [str(p) for p in reg["path"]],
            "channels": channels}


def _preview_job(ctx: Any, paths: List[str], project: List[Dict[str, Any]], extra: Optional[Dict[str, Any]],
                 channels: Sequence[str] = ()) -> Dict[str, Any]:
    from semlab.data import DEFAULT_IMAGE_PATTERNS, ImagePattern, check_image_pattern, preview_image_patterns
    pats = [ImagePattern.from_dict(d) for d in project]
    why = ""
    if extra is not None:
        p = ImagePattern.from_dict(extra)
        why = check_image_pattern(p) or ""
        if not why:
            pats = pats + [p]
    df = preview_image_patterns(paths, pats + list(DEFAULT_IMAGE_PATTERNS), channels=list(channels))
    ctx.check()
    hit = df.loc[df["pattern"] >= 0]
    per = []
    if len(hit):
        g = hit.groupby("channel", observed=True)["site"].nunique()
        from semlab.ui.images_jobs import channel_labels, channel_order
        items = sorted(((str(c), int(n)) for c, n in g.items()), key=lambda kv: channel_order(kv[0]))
        labs = channel_labels([c for c, _n in items])
        per = [(c, lab, n) for (c, n), lab in zip(items, labs)]
    n_new = 0
    if extra is not None and not why:
        n_new = int((df["pattern"] == len(pats) - 1).sum())
    miss = [str(x) for x in df.loc[df["pattern"] < 0, "path"]]
    return {"n": int(len(df)), "matched": int(len(hit)), "unmatched": miss, "per_channel": per, "why": why,
            "n_new": n_new}


def _save_job(ctx: Any, ws: Any, project: List[Dict[str, Any]]) -> Any:
    from semlab.data import ImagePattern
    return ws.save_image_patterns([ImagePattern.from_dict(d) for d in project])


def preview_words(p: Optional[Dict[str, Any]]) -> str:
    if not p:
        return ""
    text = "matches %d of %d; %d unmatched" % (p["matched"], p["n"], len(p["unmatched"]))
    if p["per_channel"]:
        text += "\nsites per channel: " + ", ".join("%s %d" % (lab, n) for _c, lab, n in p["per_channel"])
    if p["unmatched"]:
        text += "\nfirst unmatched: " + ", ".join(os.path.basename(x) for x in p["unmatched"][:4])
    return text


class ImageNamesDialog(object):
    def __init__(self, app: Any) -> None:
        self.app = app
        self.data = None                # type: Optional[Dict[str, Any]]
        self.project = []               # type: List[Dict[str, Any]]
        self.preview = None             # type: Optional[Dict[str, Any]]
        self.candidate = None           # type: Optional[Dict[str, Any]]
        self.saved = None               # type: Any
        self.message = ""
        self._after = None              # type: Any
        P = theme.px
        top = self.top = tk.Toplevel(app.root)
        top.title("Image names")
        app.place_window(top, "%dx%d" % (P(760), P(560)))
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        card = Card(top, title="Image names: the project's patterns, then the built-in ones")
        card.grid(row=0, column=0, sticky="nsew", padx=P(8), pady=P(8))
        b = card.body
        b.columnconfigure(0, weight=1)
        b.columnconfigure(1, weight=1)
        b.rowconfigure(1, weight=1)
        self.pat_host = hscroll.host(b)         # W15 L: the bar under the list
        self.pat_tree = ttk.Treeview(self.pat_host, columns=("channel", "who"), show="tree headings", height=5,
                                     selectmode="browse")
        self.pat_tree.heading("#0", text="Template")
        self.pat_tree.heading("channel", text="Channel")
        self.pat_tree.heading("who", text="")
        self.pat_tree.column("#0", width=P(330))
        self.pat_tree.column("channel", width=P(90))
        self.pat_tree.column("who", width=P(80))
        self.pat_tree.tag_configure("builtin", foreground="#6b7280")
        hscroll.seal(self.pat_host, self.pat_tree)
        self.pat_host.grid(row=0, column=0, columnspan=2, sticky="nsew")
        r = ttk.Frame(b)
        r.grid(row=0, column=2, sticky="n", padx=(P(6), 0))
        ttk.Button(r, text="Remove", command=self.act_remove, width=-4).pack(side="top")
        self.um_label = ttk.Label(b, text="Reading the image files...")
        self.um_label.grid(row=2, column=0, sticky="w", pady=(P(6), 0))
        self.um_list = tk.Listbox(b, height=6, exportselection=False, activestyle="none")
        self.um_list.grid(row=1, column=0, sticky="nsew", pady=(P(6), 0))
        self.um_list.bind("<<ListboxSelect>>", lambda e: self._pick_unmatched())
        ex = ttk.Frame(b)
        ex.grid(row=1, column=1, columnspan=2, sticky="nsew", padx=(P(8), 0), pady=(P(6), 0))
        ex.columnconfigure(1, weight=1)
        ttk.Label(ex, text="Add from an example", font="TkHeadingFont").grid(row=0, column=0, columnspan=2, sticky="w")
        self.v_file = tk.StringVar()
        self.v_site = tk.StringVar()
        self.v_chtext = tk.StringVar()
        self.v_template = tk.StringVar()
        self.v_channel = tk.StringVar()
        rows = (("File", self.v_file), ("Site text", self.v_site), ("Channel text", self.v_chtext))
        for k, (lab, var) in enumerate(rows):
            ttk.Label(ex, text=lab).grid(row=k + 1, column=0, sticky="w")
            ttk.Entry(ex, textvariable=var, width=24).grid(row=k + 1, column=1, sticky="ew")
        ttk.Button(ex, text="Propose", command=self.act_propose, width=-4).grid(row=4, column=1, sticky="w",
                                                                              pady=(P(2), P(4)))
        ttk.Label(ex, text="Template").grid(row=5, column=0, sticky="w")
        ttk.Entry(ex, textvariable=self.v_template, width=24).grid(row=5, column=1, sticky="ew")
        ttk.Label(ex, text="Channel name").grid(row=6, column=0, sticky="w")
        ttk.Entry(ex, textvariable=self.v_channel, width=24).grid(row=6, column=1, sticky="ew")
        self.v_template.trace_add("write", lambda *a: self._later())
        self.v_channel.trace_add("write", lambda *a: self._later())
        self.preview_label = ttk.Label(ex, text="", wraplength=P(300), justify="left")
        self.preview_label.grid(row=7, column=0, columnspan=2, sticky="w", pady=(P(4), 0))
        self.why_label = ttk.Label(ex, text="", style="Error.TLabel", wraplength=P(300), justify="left")
        self.why_label.grid(row=8, column=0, columnspan=2, sticky="w")
        ttk.Button(ex, text="Add", command=self.act_add, width=-4).grid(row=9, column=1, sticky="w", pady=(P(4), 0))
        low = ttk.Frame(top)
        low.grid(row=1, column=0, sticky="ew", padx=P(8), pady=(0, P(8)))
        self.save_label = ttk.Label(low, text="", style="Muted.TLabel")
        self.save_label.pack(side="left")
        ttk.Button(low, text="Close", command=self.close, width=-4).pack(side="right")
        ttk.Button(low, text="Save", style="Accent.TButton", command=self.act_save, width=-4).pack(side="right",
                                                                                                padx=(0, P(4)))
        top.protocol("WM_DELETE_WINDOW", self.close)
        self.app.jobs.submit(_load_job, app.ws, name="Reading the image names", key="imagenames.load",
                             on_done=self._loaded)

    # ----------------------------------------------------------------------------------- data
    def _loaded(self, d: Dict[str, Any]) -> None:
        self.data = d
        self.project = list(d["project"])
        self._fill_patterns()
        self.um_list.delete(0, "end")
        for p in d["unmatched"][:SHOW_UNMATCHED]:
            self.um_list.insert("end", os.path.basename(p))
        n = len(d["unmatched"])
        self.um_label.configure(text="%d image file%s match%s no pattern" % (n, "" if n == 1 else "s", "es" if n == 1 else ""))
        self._run_preview()

    def _fill_patterns(self) -> None:
        self.pat_tree.delete(*self.pat_tree.get_children())
        shown = []
        for k, p in enumerate(self.project):
            self.pat_tree.insert("", "end", iid="p%d" % k, text=p["template"], values=(p.get("channel", ""), "project"))
            shown.append((p["template"], (p.get("channel", ""), "project")))
        for k, p in enumerate((self.data or {}).get("defaults", [])):
            text = "BSE: Internal and Site<N> anywhere" if p.get("detector") == "BSE" else \
                "SE: Topography<N> and Site<N> anywhere"
            self.pat_tree.insert("", "end", iid="d%d" % k, text=text, values=(p.get("channel", ""), "built-in"),
                                 tags=("builtin",))
            shown.append((text, (p.get("channel", ""), "built-in")))
        hscroll.reset(self.pat_tree)
        hscroll.fit_items(self.pat_tree, shown)

    def _pick_unmatched(self) -> None:
        sel = self.um_list.curselection()
        if sel:
            self.v_file.set(self.um_list.get(sel[0]))

    def _later(self) -> None:
        if self._after is not None:
            try:
                self.top.after_cancel(self._after)
            except tk.TclError:
                pass
            self.app.release("imagenames.preview")
        self._after = self.top.after(PREVIEW_DELAY_MS, self._run_preview)
        self.app.hold("imagenames.preview", self._after)

    def _candidate_now(self) -> Optional[Dict[str, Any]]:
        t = self.v_template.get().strip()
        if not t:
            return None
        ch = self.v_channel.get().strip()
        return {"template": t, "channel": "" if "{channel}" in t else ch, "is_regex": False, "detector": ""}

    def _run_preview(self) -> None:
        self._after = None
        self.app.release("imagenames.preview")
        if self.data is None:
            return
        self.candidate = self._candidate_now()
        self.app.jobs.submit(_preview_job, self.data["paths"], list(self.project), self.candidate,
                             list(self.data.get("channels") or []), name="Previewing image names", key="imagenames.preview_job", on_done=self._previewed)

    def _previewed(self, p: Dict[str, Any]) -> None:
        self.preview = p
        self.preview_label.configure(text=preview_words(p))
        self.why_label.configure(text=("This template cannot be used: %s" % p["why"]) if p["why"] else "")

    # ----------------------------------------------------------------------------------- actions
    def act_example(self, file: str, site_text: str, channel_text: str = "") -> None:
        self.v_file.set(file)
        self.v_site.set(site_text)
        self.v_chtext.set(channel_text)
        self.act_propose()

    def act_propose(self) -> bool:
        from semlab.data import suggest_image_pattern
        name, site = self.v_file.get().strip(), self.v_site.get().strip()
        if not name or not site:
            self.why_label.configure(text="Pick a file and type its site number as it is written there.")
            return False
        try:
            p = suggest_image_pattern(name, site, self.v_chtext.get().strip())
        except Exception as exc:  # noqa: BLE001 - said in the dialog
            self.why_label.configure(text=str(exc))
            return False
        self.v_template.set(p.template)
        if not self.v_channel.get().strip():
            self.v_channel.set(p.channel or "")
        return True

    def act_set_template(self, template: str, channel: str = "") -> None:
        self.v_template.set(template)
        self.v_channel.set(channel)

    def act_add(self) -> bool:
        from semlab.data import ImagePattern, check_image_pattern
        c = self._candidate_now()
        if c is None:
            return False
        why = check_image_pattern(ImagePattern.from_dict(c))
        if why:
            self.why_label.configure(text="This template cannot be used: %s" % why)
            self.message = why
            return False
        self.project.append(c)
        self.v_template.set("")
        self._fill_patterns()
        self._run_preview()
        return True

    def act_remove(self, index: Optional[int] = None) -> None:
        if index is None:
            sel = self.pat_tree.selection()
            if not sel or not sel[0].startswith("p"):
                return
            index = int(sel[0][1:])
        if 0 <= index < len(self.project):
            del self.project[index]
            self._fill_patterns()
            self._run_preview()

    def act_save(self) -> None:
        """Re-read the names of the registered files with the patterns, in a job; no folder is walked."""
        self.save_label.configure(text="Saving and re-reading the names...")

        def done(summary: Any) -> None:
            self.saved = summary
            n = getattr(summary, "n_changed", 0)
            self.message = "Saved: %d file%s read anew." % (n, "" if n == 1 else "s")
            try:
                self.save_label.configure(text=self.message)
            except tk.TclError:
                pass
            self.app.set_status(self.message, "ok")
            self.app.bus.publish("images", folder=None)
            self.app.jobs.submit(_load_job, self.app.ws, name="Reading the image names", key="imagenames.load",
                                 on_done=self._loaded)

        def failed(exc: Any, text: str) -> None:
            self.message = str(exc)
            self.save_label.configure(text=self.message)

        self.app.jobs.submit(_save_job, self.app.ws, list(self.project), name="Saving the image names",
                             key="imagenames.save", on_done=done, on_error=failed)

    def page_state(self) -> Dict[str, Any]:
        d = self.data or {}
        return {"project": list(self.project), "n_unmatched": len(d.get("unmatched", [])),
                "unmatched": list(d.get("unmatched", [])), "template": self.v_template.get(),
                "channel": self.v_channel.get(), "preview": dict(self.preview) if self.preview else None,
                "preview_text": preview_words(self.preview), "why": self.why_label.cget("text"),
                "message": self.message, "saved": self.saved is not None}

    def close(self) -> None:
        if self._after is not None:
            try:
                self.top.after_cancel(self._after)
            except tk.TclError:
                pass
            self.app.release("imagenames.preview")
            self._after = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        if getattr(self.app, "image_names_dialog", None) is self:
            self.app.image_names_dialog = None


def open_image_names(app: Any, answer: Any = None) -> Optional[ImageNamesDialog]:
    """One dialog at a time (a second call brings back the same one)."""
    if app.ws is None:
        app.set_status("The project is not open yet.", "warn")
        return None
    old = getattr(app, "image_names_dialog", None)
    if old is not None:
        try:
            if old.top.winfo_exists():
                return old
        except tk.TclError:
            pass
    app.image_names_dialog = ImageNamesDialog(app)
    return app.image_names_dialog
