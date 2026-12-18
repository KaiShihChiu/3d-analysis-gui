"""An indicator that says "No jobs", then "12 jobs", changes width each time a job starts or ends
and pushes whatever stands beside it; a job list that grows by a row per job covers more of the
window with every job. Here both have their size from the start.

    indicator = JobIndicator(bar, jobs, on_toggle=popover.toggle)     # "2 jobs  [====--]  [Jobs]"
    popover = JobPopover(root, jobs, bottom_offset=lambda: bar.winfo_height())
    show_details(root, failed_job)                                    # the traceback, copyable

`jobs` is a tkkit.runtime.JobManager (or anything with `subscribe(listener) -> unsubscribe`,
`active_jobs()` and `jobs()`); None gives an indicator that always says "No jobs".

Both listen to the manager and redraw at most every REFRESH_MS, so a job that reports progress
fifty times a second costs the Tk thread nothing worth measuring.

Variants: JobIndicator "idle" (no job), "determinate" (a job reports a fraction), "indeterminate"
(jobs run, none reports). JobPopover: one size, `rows` row places.
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.slot import Slot

REFRESH_MS = 100
PULSE_MS = 40                 # the step of an indeterminate bar
NAME_CHARS = 34               # a row's job name
BUTTON_CHARS = 9              # the room of a row's Cancel / Details button
EMPTY_TEXT = "No jobs in the last 30 seconds."
DETAILS_SIZE = (720, 420)     # px at 96 dpi


def combined_fraction(jobs_list):
    """Mean fraction of the active jobs that report one; None when none does."""
    known = [j.fraction for j in jobs_list if j.active and j.fraction is not None]
    if not known:
        return None
    return sum(known) / float(len(known))


def count_text(n):
    """"No jobs", "1 job", "12 jobs"."""
    if n <= 0:
        return "No jobs"
    return "1 job" if n == 1 else "%d jobs" % n


class JobIndicator(ttk.Frame):
    """The count of running jobs, their combined progress and the button of the job list.

    Guarantee: its requested width and height are the same for no job, one job and a hundred (the
    count is a FixedLabel, the bar has a fixed length); it redraws at most every REFRESH_MS however
    often jobs report; `destroy` leaves no timer behind.

    Variants: idle; determinate; indeterminate.
    """

    VARIANTS = ("idle", "determinate", "indeterminate")

    def __init__(self, parent, jobs=None, on_toggle=None, count_chars=8, **kw):
        kw.setdefault("style", "Bar.TFrame")
        super(JobIndicator, self).__init__(parent, **kw)
        self.jobs = jobs
        self.on_toggle = on_toggle
        self.count = FixedLabel(self, count_chars, on="bar", anchor="e")
        self.count.grid(row=0, column=0, padx=(0, theme.S("m")))
        self.bar = ttk.Progressbar(self, length=theme.P(theme.SIZE["progress_w"]), mode="determinate",
                                   maximum=1.0)
        self.bar.grid(row=0, column=1)
        self.button = ttk.Button(self, text="Jobs ▴", style="Small.TButton", takefocus=0,
                                 width=-4, command=self._toggle)
        self.button.grid(row=0, column=2, padx=(theme.S("m"), 0))
        self._pending = None
        self._indeterminate = False
        self._active = 0
        self._fraction = None
        self.redraws = 0
        self._unsub = jobs.subscribe(self._on_job) if jobs is not None else None
        self.refresh()

    def _toggle(self):
        if self.on_toggle is not None:
            self.on_toggle()

    def _on_job(self, job=None):
        self.schedule()

    def schedule(self):
        """Ask for a redraw within REFRESH_MS (any number of calls gives one redraw)."""
        if self._pending is None:
            self._pending = self.after(REFRESH_MS, self.refresh)

    def refresh(self):
        """Redraw now from the manager's active jobs."""
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except (tk.TclError, ValueError):
                pass
        self._pending = None
        self.redraws += 1
        active = list(self.jobs.active_jobs()) if self.jobs is not None else []
        n = self._active = len(active)
        self.count.set(count_text(n))
        if n == 0:
            self._fraction = None
            self._set_indeterminate(False)
            self.bar["value"] = 0.0
            return
        frac = self._fraction = combined_fraction(active)
        if frac is None:
            self._set_indeterminate(True)
        else:
            self._set_indeterminate(False)
            self.bar["value"] = frac

    def _set_indeterminate(self, on):
        if on == self._indeterminate:
            return
        self._indeterminate = on
        if on:
            self.bar.configure(mode="indeterminate")
            self.bar.start(PULSE_MS)
        else:
            self.bar.stop()
            self.bar.configure(mode="determinate")

    def destroy(self):
        """Unsubscribe, cancel the pending redraw and stop the bar's animation, then destroy."""
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except (tk.TclError, ValueError):
                pass
            self._pending = None
        try:
            self.bar.stop()
        except tk.TclError:
            pass
        self._indeterminate = False
        super(JobIndicator, self).destroy()

    def test_state(self):
        """{"text", "active", "fraction" (float or None), "indeterminate", "req_width", "width",
        "redraws"}."""
        return {"text": self.count.text, "active": self._active, "fraction": self._fraction,
                "indeterminate": self._indeterminate, "req_width": self.winfo_reqwidth(),
                "width": self.winfo_width(), "redraws": self.redraws}


class _Row(object):
    """One row place of the popover: name, bar, message and the room of one button."""

    def __init__(self, parent):
        self.frame = ttk.Frame(parent, style="CardBody.TFrame", padding=(theme.S("m"), theme.S("s")))
        self.frame.columnconfigure(0, weight=1)
        self.name = FixedLabel(self.frame, NAME_CHARS, font="bold", on="panel")
        self.name.grid(row=0, column=0, sticky="ew")
        self.button_slot = Slot(self.frame, lines=1, width_chars=BUTTON_CHARS, on="panel")
        self.button_slot.configure(height=theme.control_h())     # a button is higher than a line
        self.button_slot.grid(row=0, column=1, rowspan=2, padx=(theme.S("m"), 0))
        self.button = ttk.Button(self.button_slot, text="", style="Small.TButton", takefocus=0,
                                 width=-4)
        self.bar_slot = Slot(self.frame, lines=1, on="panel")
        self.bar_slot.configure(height=theme.P(theme.SIZE["progress_h"]) + 2 * theme.S("xs"))
        self.bar_slot.grid(row=1, column=0, sticky="ew", pady=(theme.S("xs"), 0))
        self.bar = ttk.Progressbar(self.bar_slot, mode="determinate", maximum=1.0)
        self.message = FixedLabel(self.frame, NAME_CHARS, on="panel", kind="muted")
        self.message.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.job = None
        self.button_text = None
        self.indeterminate = False
        self.state = ""

    def _pulse(self, on):
        if on == self.indeterminate:
            return
        self.indeterminate = on
        if on:
            self.bar.configure(mode="indeterminate")
            self.bar.start(PULSE_MS)
        else:
            self.bar.stop()
            self.bar.configure(mode="determinate")

    def clear(self, message=""):
        self.job = None
        self.state = ""
        self._pulse(False)
        self.name.set("")
        self.message.set(message, "muted")
        self.bar_slot.clear()
        self.button_slot.clear()
        self.button_text = None

    def show(self, job, on_details):
        self.job = job
        self.state = job.state
        self.name.set(job.name)
        first = (job.message or "").splitlines()
        msg = first[0] if first else ""
        kind = "muted"
        if job.state == "error":
            text, kind = "Failed: " + msg, "error"
        elif job.state == "cancelled":
            text = "Cancelled"
        elif job.state == "done":
            text = "Done" + (": " + msg if msg else "")
        elif job.state == "queued":
            text = "Waiting"
        else:
            text = msg or "Running"
        self.message.set(text, kind)
        indeterminate = bool(job.active and job.fraction is None and job.state == "running")
        self._pulse(indeterminate)
        if not indeterminate:
            self.bar["value"] = 1.0 if job.state == "done" else (job.fraction or 0.0)
        self.bar_slot.show(self.bar)
        if job.active:
            self._button("Cancel", job.cancel)
        elif job.state == "error" and job.error:
            self._button("Details", lambda: on_details(job))
        else:
            self.button_slot.clear()
            self.button_text = None

    def _button(self, text, command):
        self.button.configure(text=text, command=command)
        self.button_text = text
        self.button_slot.show(self.button)

    def stop(self):
        try:
            self.bar.stop()
        except tk.TclError:
            pass
        self.indeterminate = False


class JobPopover(object):
    """The list of jobs, placed over the window above the status bar: name, progress, message and
    Cancel (a running job) or Details (a failed one).

    Guarantee: it is placed (never part of the layout: showing it moves no widget of the window),
    and it has `rows` row places from the start, so its size is the same for no job and for a
    hundred (the newest `rows` are listed; the title says how many there are).

    Variants: one (rows=6 by default).
    """

    VARIANTS = ("list",)

    def __init__(self, parent, jobs=None, bottom_offset=lambda: 0, rows=6):
        self.parent = parent
        self.jobs = jobs
        self.bottom_offset = bottom_offset
        self.frame = ttk.Frame(parent, style="Popover.TFrame", padding=theme.S("s"))
        head = ttk.Frame(self.frame, style="CardBody.TFrame")
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        self.title = FixedLabel(head, NAME_CHARS, font="bold", on="panel", text="Jobs")
        self.title.grid(row=0, column=0, sticky="ew", padx=theme.S("m"), pady=theme.S("s"))
        self.close_button = ttk.Button(head, text="✕", style="Small.TButton", takefocus=0,
                                       width=-2, command=self.hide)
        self.close_button.grid(row=0, column=1, sticky="e")
        self._rows = []
        for i in range(max(1, int(rows))):
            row = _Row(self.frame)
            row.frame.grid(row=1 + i, column=0, sticky="ew")
            self._rows.append(row)
        self.frame.columnconfigure(0, minsize=theme.P(theme.SIZE["popover_w"]))
        self.visible = False
        self._pending = None
        self._tick = None
        self.details_window = None
        self._unsub = jobs.subscribe(self._on_job) if jobs is not None else None
        self.refresh()

    def _on_job(self, job=None):
        self.schedule()

    def toggle(self):
        """Show the list when hidden, hide it when shown."""
        if self.visible:
            self.hide()
        else:
            self.show()

    def show(self):
        """Place the list at the bottom right of its parent, above `bottom_offset()` pixels."""
        self.visible = True
        self.refresh()
        self.frame.place(relx=1.0, rely=1.0, anchor="se", x=-theme.S("m"),
                         y=-(int(self.bottom_offset()) + theme.S("xs")))
        self.frame.lift()
        self._arm_tick()

    def hide(self):
        """Take the list away (it was placed: nothing else moves)."""
        self.visible = False
        self.frame.place_forget()
        self._cancel("_tick")
        self._cancel("_pending")

    def _arm_tick(self):
        self._cancel("_tick")
        self._tick = self.frame.after(1000, self._periodic)

    def _periodic(self):
        self._tick = None
        if self.visible:
            self.refresh()
            self._arm_tick()

    def _cancel(self, name):
        pending = getattr(self, name)
        if pending is not None:
            try:
                self.frame.after_cancel(pending)
            except (tk.TclError, ValueError):
                pass
            setattr(self, name, None)

    def schedule(self):
        """Ask for a redraw within REFRESH_MS; nothing is drawn while the list is hidden."""
        if self.visible and self._pending is None:
            self._pending = self.frame.after(REFRESH_MS, self.refresh)

    def refresh(self):
        """Redraw the rows now: the newest job first."""
        self._cancel("_pending")
        listed = list(self.jobs.jobs()) if self.jobs is not None else []
        self.title.set("Jobs" if len(listed) <= len(self._rows) else
                       "Jobs (the newest %d of %d)" % (len(self._rows), len(listed)))
        newest = list(reversed(listed[-len(self._rows):]))
        for i, row in enumerate(self._rows):
            if i < len(newest):
                row.show(newest[i], self._details)
            else:
                row.clear(EMPTY_TEXT if (i == 0 and not newest) else "")

    def _details(self, job):
        self.details_window = show_details(self.parent, job)
        return self.details_window

    def press(self, index):
        """Press the button of row `index` (Cancel or Details), as a click would; returns its text
        or None when the row has no button."""
        row = self._rows[index]
        if row.button_text is None:
            return None
        text = row.button_text
        row.button.invoke()
        return text

    def destroy(self):
        """Unsubscribe and cancel the timers; the frame goes with its parent or now."""
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        self._cancel("_pending")
        self._cancel("_tick")
        self.visible = False
        for row in self._rows:
            row.stop()
        try:
            self.frame.destroy()
        except tk.TclError:
            pass

    def test_state(self):
        """{"visible", "title", "rows": [{"name", "message", "state", "button"}] (the rows holding a
        job), "empty_text", "size": (w, h) (requested: what it takes when placed)}."""
        rows = [{"name": r.name.text, "message": r.message.text, "state": r.state,
                 "button": r.button_text} for r in self._rows if r.job is not None]
        return {"visible": self.visible, "title": self.title.text, "rows": rows,
                "empty_text": self._rows[0].message.text if not rows else "",
                "size": (self.frame.winfo_reqwidth(), self.frame.winfo_reqheight())}


def to_clipboard(widget, text):
    """The one place this module writes the system clipboard (a test replaces it)."""
    widget.clipboard_clear()
    widget.clipboard_append(text)


def show_details(master, job_or_text, title=None):
    """A failed job's traceback (or any text) in a copyable text box with Copy and Close. Returns
    the Toplevel; its `details_text` holds the text and `copy_details()` does what Copy does.
    Under a background window (tests, unattended runs) it is a background window too."""
    from tkkit.runtime import background
    if isinstance(job_or_text, str):
        text, name = job_or_text, title or "Details"
    else:
        text = getattr(job_or_text, "error", None) or getattr(job_or_text, "message", "") or ""
        name = title or "Details: %s" % getattr(job_or_text, "name", "")
    top = tk.Toplevel(master)
    background.follow(top, master, "%dx%d" % (theme.P(DETAILS_SIZE[0]), theme.P(DETAILS_SIZE[1])))
    top.title(name)
    top.configure(background=theme.COLOR["bg"])
    box = tk.Text(top, wrap="none", width=1, height=1, font=theme.FONT["mono"],
                  background=theme.COLOR["panel"], foreground=theme.COLOR["text"], relief="flat",
                  borderwidth=theme.P(theme.SIZE["border"]))
    box.insert("1.0", text)
    box.configure(state="disabled")
    box.grid(row=0, column=0, sticky="nsew", padx=theme.S("m"), pady=theme.S("m"))
    top.columnconfigure(0, weight=1)
    top.rowconfigure(0, weight=1)
    bar = ttk.Frame(top)
    bar.grid(row=1, column=0, sticky="e", padx=theme.S("m"), pady=(0, theme.S("m")))

    def copy():
        to_clipboard(top, text)
    top.details_text = text
    top.details_box = box
    top.copy_details = copy
    ttk.Button(bar, text="Copy", command=copy).grid(row=0, column=0, padx=(0, theme.S("m")))
    ttk.Button(bar, text="Close", command=top.destroy).grid(row=0, column=1)
    top.bind("<Escape>", lambda e=None: top.destroy())
    return top
