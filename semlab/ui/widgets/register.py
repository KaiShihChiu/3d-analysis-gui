"""Register model... (ui.md 8b, D-26): keep a run's final model under a name, as a new model or the next
version of one already registered, with a note and "Put in use now". Nothing is registered by itself.

    open_register(app, exp_id, exp_name, on_done=None, answer=None)

reads the registered names (a thread job), then opens the dialog (a Toplevel placed by `app.place_window`,
so it is cloaked like the main window under test, D-18). `answer` (tests) is a dict of the fields
(`name`, `version_of`, `note`, `in_use`): the dialog is filled with it and Register is pressed.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional

from semlab.ui import theme

NEW = "new"
VERSION = "version"


class RegisterDialog(object):
    def __init__(self, app: Any, exp_id: int, exp_name: str, names: List[Dict[str, Any]],
                 on_done: Optional[Callable[[Dict[str, Any]], None]] = None) -> None:
        self.app = app
        self.exp_id = int(exp_id)
        self.names = list(names)
        self.on_done = on_done
        self.result = None          # type: Optional[Dict[str, Any]]
        self.error = ""
        P = theme.px
        self.top = top = tk.Toplevel(app.root)
        top.title("Register model")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, "%dx%d" % (P(460), P(250)))
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        f = ttk.Frame(top, padding=P(12))
        f.grid(row=0, column=0, sticky="nsew")
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="Register the final model of #%d %s" % (self.exp_id, exp_name),
                  font="TkHeadingFont").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, P(8)))
        self.kind = tk.StringVar(value=VERSION if self.names else NEW)
        ttk.Radiobutton(f, text="New model", value=NEW, variable=self.kind).grid(row=1, column=0, sticky="w")
        self.name_var = tk.StringVar(value=_suggest_name(exp_name))
        e = ttk.Entry(f, textvariable=self.name_var, width=30)
        e.grid(row=1, column=1, sticky="ew", pady=1)
        e.bind("<FocusIn>", lambda ev: self.kind.set(NEW))
        rb = ttk.Radiobutton(f, text="New version of", value=VERSION, variable=self.kind)
        rb.grid(row=2, column=0, sticky="w")
        self._labels = ["%s (v%d -> v%d)" % (n["name"], n["latest"], n["latest"] + 1) for n in self.names]
        self.version_var = tk.StringVar(value=self._labels[0] if self._labels else "")
        cb = ttk.Combobox(f, textvariable=self.version_var, values=self._labels, state="readonly", width=28)
        cb.grid(row=2, column=1, sticky="ew", pady=1)
        cb.bind("<<ComboboxSelected>>", lambda ev: self.kind.set(VERSION))
        if not self.names:
            rb.state(["disabled"])
            cb.state(["disabled"])
        ttk.Label(f, text="Note").grid(row=3, column=0, sticky="w", pady=(P(6), 0))
        self.note_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.note_var, width=30).grid(row=3, column=1, sticky="ew", pady=(P(6), 0))
        self.in_use = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Put in use now (the version in use now is archived)",
                        variable=self.in_use).grid(row=4, column=0, columnspan=2, sticky="w", pady=(P(6), 0))
        self.msg = ttk.Label(f, text="", style="Error.TLabel", wraplength=P(420), justify="left")
        self.msg.grid(row=5, column=0, columnspan=2, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=6, column=0, columnspan=2, sticky="e", pady=(P(10), 0))
        self.ok_btn = ttk.Button(b, text="Register", style="Accent.TButton", command=self.act_register)
        self.ok_btn.grid(row=0, column=0, padx=(0, P(6)))
        ttk.Button(b, text="Cancel", command=self.close).grid(row=0, column=1)

    # ------------------------------------------------------------------ fields and actions
    def set_fields(self, name: Optional[str] = None, version_of: Optional[str] = None, note: Optional[str] = None,
                   in_use: Optional[bool] = None) -> None:
        if name is not None:
            self.kind.set(NEW)
            self.name_var.set(name)
        if version_of is not None:
            hit = [lab for n, lab in zip(self.names, self._labels) if n["name"] == version_of]
            if not hit:
                raise KeyError("no registered model %r" % version_of)
            self.kind.set(VERSION)
            self.version_var.set(hit[0])
        if note is not None:
            self.note_var.set(note)
        if in_use is not None:
            self.in_use.set(bool(in_use))

    def target_name(self) -> str:
        if self.kind.get() == VERSION:
            lab = self.version_var.get()
            for n, l2 in zip(self.names, self._labels):
                if l2 == lab:
                    return n["name"]
            return ""
        return self.name_var.get().strip()

    def act_register(self) -> bool:
        from semlab.ui.models_jobs import register_job
        name = self.target_name()
        if not name:
            self._say("Give the model a name, or choose the model this is a new version of.")
            return False
        if self.kind.get() == NEW and any(n["name"] == name for n in self.names):
            self._say("A model %r is registered already: choose \"New version of\" for it." % name)
            return False
        self.ok_btn.state(["disabled"])
        self.app.jobs.submit(register_job, self.app.ws, self.exp_id, name, self.note_var.get(), bool(self.in_use.get()),
                             name="Registering the model", key="models.register", on_done=self._done,
                             on_error=lambda exc, t: (self.ok_btn.state(["!disabled"]), self._say(str(exc))))
        return True

    def _say(self, text: str) -> None:
        self.error = text
        try:
            self.msg.configure(text=text)
        except tk.TclError:
            pass

    def _done(self, res: Dict[str, Any]) -> None:
        self.result = res
        self.close()
        self.app.bus.publish("models", kind="registered", name=res["name"], version=res["version"])
        if self.on_done is not None:
            self.on_done(res)

    def close(self) -> None:
        try:
            self.top.destroy()
        except tk.TclError:
            pass


def _suggest_name(exp_name: str) -> str:
    """A model name from the run's name: the run's name without its date and number."""
    import re
    s = re.sub(r"-\d{4}-\d{2}-\d{2}(-\d+)?$", "", str(exp_name or "").strip())
    return s or str(exp_name or "model")


def open_register(app: Any, exp_id: int, exp_name: str, on_done: Optional[Callable[[Dict[str, Any]], None]] = None,
                  answer: Optional[Dict[str, Any]] = None) -> None:
    """Read the registered names, then open the dialog (and, with `answer`, fill it and press Register)."""
    from semlab.ui.models_jobs import model_names

    def opened(names: List[Dict[str, Any]]) -> None:
        dlg = app.register_dialog = RegisterDialog(app, exp_id, exp_name, names, on_done=on_done)
        if answer is not None:
            dlg.set_fields(**answer)
            dlg.act_register()          # a refusal stays on the dialog's message line, as for the user
    if app.ws is None:
        return
    app.jobs.submit(model_names, app.ws, name="Reading the registered models", key="models.names", on_done=opened)
