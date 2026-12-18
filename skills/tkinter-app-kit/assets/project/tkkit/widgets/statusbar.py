"""A status bar whose message, note and job indicator share one row by their natural widths fights
over that row: a long message pushes the indicator off the window, a note squeezes the message, the
indicator jumps when its count changes. Here the three parts have fixed places.

    bar = StatusBar(root, jobs, on_jobs=popover.toggle, on_details=show_lines)
    bar.grid(row=3, column=0, sticky="ew")
    bar.set_message("Loaded 12,000 rows", kind="ok")
    bar.set_message("3 files skipped", kind="warn", details=lines, title="Skipped files")
    bar.note("Export finished", kind="ok", action_text="Open folder", action=open_folder)

    | message (takes the width left, cut with an ellipsis) | note slot (note_chars) | jobs (fixed) |

The message is a Slot without a width of its own: it asks for nothing and gets what the other two
leave. The note slot asks for `note_chars` characters whether it holds a note or not. The job
indicator has a fixed width (tkkit.widgets.jobindicator). So for any message, any note and any
number of jobs the three parts stand where they stood.

A message with `details` is a link: a click calls `on_details(title, lines)`. With more than one
line of details it ends in MORE_HINT, and those words stay whole: where the room is short it is
the message that is cut (the whole of it is in the tooltip). After FADE_MS a message turns muted,
so an old message is not read as news.

Variants: "plain" (jobs=None: the indicator says "No jobs"), "with jobs" (a JobManager).
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.jobindicator import JobIndicator
from tkkit.widgets.slot import Slot
from tkkit.widgets.toast import Toast

FADE_MS = 6000
READY_TEXT = "Ready"
MORE_HINT = "   (click for all)"


class StatusBar(ttk.Frame):
    """The window's bottom line: the last message, a note slot and the job indicator.

    Guarantee: the x and the width of the three parts are the same for an empty message, a short
    one and one of two thousand characters, with or without a note, with any number of jobs; a
    message that does not fit is cut with an ellipsis and its tooltip holds all of it.

    Variants: plain; with jobs.
    """

    VARIANTS = ("plain", "with jobs")

    def __init__(self, parent, jobs=None, on_jobs=None, on_details=None, note_chars=36, **kw):
        kw.setdefault("style", "Bar.TFrame")
        kw.setdefault("padding", (theme.S("m"), theme.S("s")))
        super(StatusBar, self).__init__(parent, **kw)
        self.on_details = on_details
        self.columnconfigure(0, weight=1)
        self.message_slot = Slot(self, lines=1, on="bar")
        self.message_slot.grid(row=0, column=0, sticky="ew")
        self.note_slot = Slot(self, lines=1, width_chars=note_chars, on="bar")
        self.note_slot.grid(row=0, column=1, padx=(theme.S("m"), theme.S("m")))
        self.toast = Toast(self.note_slot)
        self.indicator = JobIndicator(self, jobs, on_jobs)
        self.indicator.grid(row=0, column=2)
        self._fade = None
        self._kind = "info"
        self.text = ""
        self._said, self._hint = "", ""
        self.details = []
        self.details_title = ""
        self.message_slot.label.bind("<Button-1>", self._clicked, add="+")
        self.set_message(READY_TEXT)

    # ------------------------------------------------------------------ the message

    def set_message(self, text, kind=None, details=None, title=""):
        """Show a message (`kind`: info, ok, warn, error; "info" when none is given). With `details`
        (a list of lines) the message is a link: a click calls `on_details(title or text, lines)`.
        `text` may be the `(text, kind)` of `words.status(...)`; the kind is then the sentence's own
        and a second `kind` is refused."""
        if isinstance(text, tuple):
            if kind is not None:
                raise ValueError("the kind is in the (text, kind) pair: give one or the other")
            text, kind = text
        kind = kind or "info"
        text = "" if text is None else str(text)
        self.details = list(details or [])
        self.details_title = title or text
        # one hint: a line that already says to click gets no second one. The hint is the slot's
        # tail: where the room is short the message is cut and the hint stays whole
        self._said = text
        self._hint = MORE_HINT if len(self.details) > 1 and "click" not in text.lower() else ""
        self.text = text + self._hint
        self._kind = kind
        self.message_slot.show(text, kind, tail=self._hint)
        self.message_slot.label.configure(cursor="hand2" if self.details else "")
        self._cancel_fade()
        self._fade = self.after(FADE_MS, self._faded)

    def open_details(self):
        """What a click on a message with details does; returns what `on_details` returned."""
        if self.details and self.on_details is not None:
            return self.on_details(self.details_title, list(self.details))
        return None

    def _clicked(self, event=None):
        self.open_details()

    def _faded(self):
        self._fade = None
        self._kind = "muted"
        self.message_slot.show(self._said, "muted", tail=self._hint)

    def _cancel_fade(self):
        if self._fade is not None:
            try:
                self.after_cancel(self._fade)
            except (tk.TclError, ValueError):
                pass
            self._fade = None

    # ------------------------------------------------------------------ the note

    def note(self, text, kind="info", action_text=None, action=None, ms=None):
        """Show a note in the note slot (see Toast.show); returns the Toast."""
        self.toast.show(text, kind=kind, action_text=action_text, action=action, ms=ms)
        return self.toast

    def clear_note(self):
        """Take the note away. Nothing moves."""
        self.toast.dismiss()

    def destroy(self):
        """Cancel the fade and the note's timer, then destroy (the indicator cancels its own)."""
        self._cancel_fade()
        self.toast.destroy()
        super(StatusBar, self).destroy()

    def test_state(self):
        """{"message" (whole), "message_shown" (as drawn), "kind", "details" (how many lines),
        "note" (whole text or ""), "jobs" (the indicator's test_state), "parts": {"message": (x, w),
        "note": (x, w), "jobs": (x, w)} in the bar's pixels}."""
        slot = self.message_slot.test_state()
        parts = dict((name, (w.winfo_x(), w.winfo_width())) for name, w in (
            ("message", self.message_slot), ("note", self.note_slot), ("jobs", self.indicator)))
        return {"message": self.text, "message_shown": slot["shown_text"], "kind": self._kind,
                "details": len(self.details), "note": self.toast.text,
                "jobs": self.indicator.test_state(), "parts": parts}
