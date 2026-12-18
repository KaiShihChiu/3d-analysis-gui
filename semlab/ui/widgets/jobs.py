"""The job indicator of the status bar and the job popover (ui.md section 2).

Both listen to `JobManager.subscribe` and redraw at most every 100 ms, so a job reporting progress
fifty times a second costs the Tk thread nothing worth measuring.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from semlab.ui import background, theme

REFRESH_MS = 100


def combined_fraction(handles: List[Any]) -> Optional[float]:
    """Mean fraction of the active jobs that report one; None when none does."""
    known = [h.fraction for h in handles if h.active and h.fraction is not None]
    if not known:
        return None
    return sum(known) / float(len(known))


class JobIndicator(ttk.Frame):
    """`2 jobs  [=====---]  [Jobs]`; the button opens the popover."""

    def __init__(self, master: Any, jobs: Any, on_toggle: Any, **kw: Any) -> None:
        super(JobIndicator, self).__init__(master, style="Bar.TFrame", **kw)
        self.jobs = jobs
        # D-55: a room of its own ("No jobs", "12 jobs"): the words do not move the bar and the slot beside them
        self.label = ttk.Label(self, text="", style="Bar.TLabel", width=8, anchor="e")
        self.label.grid(row=0, column=0, padx=(0, theme.px(8)))
        self.bar = ttk.Progressbar(self, length=theme.px(120), mode="determinate", maximum=1.0)
        self.bar.grid(row=0, column=1)
        self.button = ttk.Button(self, text="Jobs ▴", style="Small.TButton", command=on_toggle,
                                 takefocus=0)
        self.button.grid(row=0, column=2, padx=(theme.px(8), 0))
        self._pending = None
        self._indeterminate = False
        self._unsub = jobs.subscribe(lambda h: self.schedule())
        self.refresh()

    def destroy(self) -> None:
        self._unsub()
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except (tk.TclError, ValueError):
                pass
            self._pending = None
        super(JobIndicator, self).destroy()

    def schedule(self) -> None:
        if self._pending is None:
            self._pending = self.after(REFRESH_MS, self.refresh)

    def refresh(self) -> None:
        self._pending = None
        active = self.jobs.active_jobs()
        n = len(active)
        if n == 0:
            self.label.configure(text="No jobs")
            self._set_indeterminate(False)
            self.bar["value"] = 0.0
            return
        self.label.configure(text="1 job" if n == 1 else "%d jobs" % n)
        frac = combined_fraction(active)
        if frac is None:
            self._set_indeterminate(True)
        else:
            self._set_indeterminate(False)
            self.bar["value"] = frac

    def _set_indeterminate(self, on: bool) -> None:
        if on == self._indeterminate:
            return
        self._indeterminate = on
        if on:
            self.bar.configure(mode="indeterminate")
            self.bar.start(40)
        else:
            self.bar.stop()
            self.bar.configure(mode="determinate")


class _Row(object):
    def __init__(self, parent: Any, popover: "JobPopover") -> None:
        self.frame = ttk.Frame(parent, style="Popover.TFrame", padding=(theme.px(8), theme.px(4)))
        self.frame.configure(relief="flat", borderwidth=0)
        self.frame.columnconfigure(0, weight=1)
        self.name = ttk.Label(self.frame, style="Popover.TLabel", font="TkHeadingFont")
        self.name.grid(row=0, column=0, sticky="w")
        self.button = ttk.Button(self.frame, style="Small.TButton", takefocus=0)
        self.button.grid(row=0, column=1, rowspan=2, padx=(theme.px(8), 0))
        self.bar = ttk.Progressbar(self.frame, length=theme.px(280), mode="determinate", maximum=1.0)
        self.bar.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        self.message = ttk.Label(self.frame, style="PopoverMuted.TLabel")
        self.message.grid(row=2, column=0, columnspan=2, sticky="w")
        self.popover = popover
        self.handle = None
        self.indeterminate = False

    def show(self, h: Any) -> None:
        self.handle = h
        self.name.configure(text=h.name)
        first = (h.message or "").splitlines()
        msg = first[0] if first else ""
        if h.state == "error":
            text = "Failed: " + msg
            style = "PopoverError.TLabel"
        elif h.state == "cancelled":
            text, style = "Cancelled", "PopoverMuted.TLabel"
        elif h.state == "done":
            text, style = "Done" + (": " + msg if msg else ""), "PopoverMuted.TLabel"
        elif h.state == "queued":
            text, style = "Waiting", "PopoverMuted.TLabel"
        else:
            text, style = msg or "Running", "PopoverMuted.TLabel"
        self.message.configure(text=text[:120], style=style)
        indet = h.active and h.fraction is None and h.state == "running"
        if indet != self.indeterminate:
            self.indeterminate = indet
            if indet:
                self.bar.configure(mode="indeterminate")
                self.bar.start(40)
            else:
                self.bar.stop()
                self.bar.configure(mode="determinate")
        if not indet:
            self.bar["value"] = 1.0 if h.state == "done" else (h.fraction or 0.0)
        if h.active:
            self.button.configure(text="Cancel", command=h.cancel)
            self.button.grid()
        elif h.state == "error" and h.error:
            self.button.configure(text="Details", command=lambda: show_details(self.frame, h))
            self.button.grid()
        else:
            self.button.grid_remove()


class JobPopover(object):
    """One line per job: name, progress, message, Cancel or Details. Placed above the status bar."""

    def __init__(self, root: Any, jobs: Any, bottom_offset: Any = lambda: 0) -> None:
        self.root = root
        self.jobs = jobs
        self.bottom_offset = bottom_offset
        self.frame = ttk.Frame(root, style="Popover.TFrame", padding=theme.px(4))
        head = ttk.Frame(self.frame, style="Popover.TFrame")
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        ttk.Label(head, text="Jobs", style="Popover.TLabel", font="TkHeadingFont").grid(
            row=0, column=0, sticky="w", padx=theme.px(8), pady=theme.px(4))
        ttk.Button(head, text="✕", style="Small.TButton", command=self.hide, takefocus=0).grid(
            row=0, column=1, sticky="e")
        self.empty = ttk.Label(self.frame, text="No jobs in the last 30 seconds.", style="PopoverMuted.TLabel",
                               padding=(theme.px(8), theme.px(8)))
        self.list = ttk.Frame(self.frame, style="Popover.TFrame")
        self.list.grid(row=2, column=0, sticky="nsew")
        self.visible = False
        self._rows = {}        # type: Dict[int, _Row]
        self._pending = None
        self._tick = None
        self._unsub = jobs.subscribe(lambda h: self.schedule())

    def toggle(self) -> None:
        if self.visible:
            self.hide()
        else:
            self.show()

    def show(self) -> None:
        self.visible = True
        self.refresh()
        self.frame.place(relx=1.0, rely=1.0, anchor="se", x=-theme.px(8), y=-(self.bottom_offset() + 2))
        self.frame.lift()
        self._tick = self.frame.after(1000, self._periodic)

    def hide(self) -> None:
        self.visible = False
        self.frame.place_forget()
        if self._tick is not None:
            self.frame.after_cancel(self._tick)
            self._tick = None

    def _periodic(self) -> None:
        self._tick = None
        if self.visible:
            self.refresh()
            self._tick = self.frame.after(1000, self._periodic)

    def schedule(self) -> None:
        if self.visible and self._pending is None:
            self._pending = self.frame.after(REFRESH_MS, self.refresh)

    def refresh(self) -> None:
        self._pending = None
        handles = self.jobs.jobs()[-12:]
        ids = [h.id for h in handles]
        for jid in list(self._rows):
            if jid not in ids:
                self._rows.pop(jid).frame.destroy()
        for i, h in enumerate(reversed(handles)):     # newest on top
            row = self._rows.get(h.id)
            if row is None:
                row = _Row(self.list, self)
                self._rows[h.id] = row
            row.frame.grid(row=i, column=0, sticky="ew")
            row.show(h)
        if handles:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=1, column=0, sticky="ew")

    def destroy(self) -> None:
        self._unsub()
        for pending in (self._pending, self._tick):
            if pending is not None:
                try:
                    self.frame.after_cancel(pending)
                except (tk.TclError, ValueError):
                    pass
        self._pending = self._tick = None


def to_clipboard(widget: Any, text: str) -> None:
    """The one place this module writes the system clipboard (R-16); tests replace
    `semlab.ui.widgets.jobs.to_clipboard`."""
    widget.clipboard_clear()
    widget.clipboard_append(text)


def show_details(master: Any, handle: Any) -> tk.Toplevel:
    """The traceback of a failed job in a copyable text box."""
    top = tk.Toplevel(master)
    background.follow(top, master, "")      # also makes it transient, before it is treated
    top.title("Details: %s" % handle.name)
    top.configure(background=theme.COLORS["bg"])
    text = tk.Text(top, wrap="none", width=100, height=24, font="TkFixedFont",
                   background=theme.COLORS["panel"], relief="flat", borderwidth=1)
    text.insert("1.0", handle.error or handle.message or "")
    text.grid(row=0, column=0, sticky="nsew", padx=theme.px(8), pady=theme.px(8))
    top.columnconfigure(0, weight=1)
    top.rowconfigure(0, weight=1)
    bar = ttk.Frame(top)
    bar.grid(row=1, column=0, sticky="e", padx=theme.px(8), pady=(0, theme.px(8)))

    def copy() -> None:
        to_clipboard(top, text.get("1.0", "end-1c"))
    top.semlab_copy = copy
    ttk.Button(bar, text="Copy", command=copy).grid(row=0, column=0, padx=(0, theme.px(8)))
    ttk.Button(bar, text="Close", command=top.destroy).grid(row=0, column=1)
    top.bind("<Escape>", lambda e: top.destroy())
    return top
