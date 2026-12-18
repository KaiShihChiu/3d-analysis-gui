"""A note that pops up over the window lies on a control or a chart just when it is needed, and a
note inserted into the layout pushes everything else. A Toast is shown inside a Slot, whose room
exists from the start: it covers nothing and moves nothing.

    bar = StatusBar(root)                 # has the note slot and a Toast on it
    bar.note("2 results saved", kind="ok", action_text="Open", action=open_results)

    toast = Toast(slot)                   # or on a Slot of your own
    toast.show("Export finished", kind="ok")
    toast.dismiss()

One note at a time: a new note replaces the one before. The text is cut after its last whole word
that fits beside the action button (a sentence cut in its middle loses its numbers), and the whole
text is in the tooltip. A note goes by itself after INLINE_MS, or ACTION_MS when it offers an
action. It never takes the focus.

A note that goes by itself is gone when a slow reader, or a slow test, looks for it. The lifetimes
are read when a note is shown, and `set_lifetimes` changes them for the whole process: a test that
reads a toast sets the lifetimes long and restores them in cleanup.

    before = toast.set_lifetimes(600000, 600000)
    self.addCleanup(toast.set_lifetimes, *before)

Variants: "note" (text only), "note with action" (text and one link button).
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.tooltip import Tooltip, ellipsize

INLINE_MS = 6000
ACTION_MS = 12000
MARKS = {"error": "⚠  ", "warn": "⚠  ", "ok": "✓  "}


def set_lifetimes(inline_ms=None, action_ms=None):
    """Change how long a note stays (INLINE_MS without an action, ACTION_MS with one); None keeps
    one. Returns (previous inline, previous action), which restores them when passed back.

    Guarantee: every note shown afterwards, by any Toast, uses the new values; a note already up
    keeps the time it was shown with.
    """
    global INLINE_MS, ACTION_MS
    before = (INLINE_MS, ACTION_MS)
    if inline_ms is not None:
        INLINE_MS = int(inline_ms)
    if action_ms is not None:
        ACTION_MS = int(action_ms)
    return before


class Toast(object):
    """Short notes for things that finished elsewhere, one at a time, inside a Slot.

    Guarantee: `show` and `dismiss` change the geometry of nothing (the slot keeps its size and the
    note is placed inside it); the note is never wider than its slot; the whole text stays readable
    in the tooltip and in `text`.

    Variants: note; note with action.
    """

    VARIANTS = ("note", "note with action")

    def __init__(self, slot):
        self.slot = slot
        self.frame = ttk.Frame(slot, style="Toast.TFrame", takefocus=0)
        self.label = ttk.Label(self.frame, text="", style="Toast.TLabel", font=theme.FONT["body"],
                               anchor="w", takefocus=0)
        self.button = ttk.Button(self.frame, text="", style="Toast.TButton", takefocus=0,
                                 command=self._run_action)
        self.tooltip = Tooltip(self.label, "")
        self._text = ""
        self._shown_text = ""
        self._kind = "info"
        self._action_text = None
        self._action = None
        self._after = None
        self._shown = False
        self._fit_w = -1
        self.frame.bind("<Configure>", self._on_configure, add="+")

    # ------------------------------------------------------------------ showing

    def show(self, text, kind="info", action_text=None, action=None, ms=None):
        """Show a note in the slot (replacing the one there). `kind`: info, ok, warn, error. With
        `action_text` and `action` the note ends in a link button that dismisses the note and calls
        `action`. It goes after `ms` milliseconds (INLINE_MS, or ACTION_MS with an action)."""
        self._cancel_timer()
        has_action = bool(action_text) and action is not None
        self._text = MARKS.get(kind, "") + ("" if text is None else str(text))
        self._kind = kind
        self._action_text = str(action_text) if has_action else None
        self._action = action if has_action else None
        pad = theme.S("m")
        if has_action:
            self.button.configure(text=self._action_text)
            self.button.place(relx=1.0, x=-pad, y=0, anchor="ne", relheight=1.0)
        else:
            self.button.place_forget()
        # the strip's own height, not the label's asked one: a ttk label asks for more than a line
        self.label.place(x=pad, y=0, relheight=1.0)
        self._shown = True
        self.slot.show(self.frame)
        self._fit(force=True)
        if ms is None:
            ms = ACTION_MS if has_action else INLINE_MS
        self._after = self.frame.after(int(ms), self._timed_out)

    def dismiss(self):
        """Take the note away now. The slot keeps its size."""
        self._cancel_timer()
        if not self._shown:
            return
        self._shown = False
        self._text = ""
        self._shown_text = ""
        self._action = None
        self._action_text = None
        self.tooltip.set("")
        try:
            self.slot.clear()
        except tk.TclError:
            pass

    def destroy(self):
        """Cancel the timer and drop the tooltip's bindings (the widgets go with the slot)."""
        self._cancel_timer()
        self._shown = False
        self.tooltip.destroy()

    @property
    def text(self):
        """The whole text of the note shown ("" when none)."""
        return self._text if self._shown else ""

    @property
    def shown(self):
        """Whether a note is up."""
        return self._shown

    def press_action(self):
        """What a click on the action button does (for tests and keyboard shortcuts)."""
        self._run_action()

    # ------------------------------------------------------------------ inside

    def _timed_out(self):
        self._after = None
        self.dismiss()

    def _cancel_timer(self):
        if self._after is not None:
            try:
                self.frame.after_cancel(self._after)
            except (tk.TclError, ValueError):
                pass
            self._after = None

    def _run_action(self):
        action = self._action
        self.dismiss()
        if action is not None:
            action()

    def _room(self):
        width = self.frame.winfo_width()
        if width <= 1:
            width = self.slot.winfo_width()
        if width <= 1:
            width = int(self.slot.cget("width"))
        room = width - 2 * theme.S("m")
        if self._action_text:
            room -= self.button.winfo_reqwidth() + theme.S("m")
        return room

    def _on_configure(self, event=None):
        if self._shown and (event is None or event.widget is self.frame):
            self._fit()

    def _fit(self, force=False):
        room = self._room()
        if not force and room == self._fit_w:
            return
        self._fit_w = room
        shown = ellipsize(self._text, "body", room, where="words") if room > 1 else self._text
        if shown != self._shown_text:
            self._shown_text = shown
            self.label.configure(text=shown)
        self.tooltip.set(self._text if shown != self._text else "")

    def test_state(self):
        """{"shown", "text" (whole), "shown_text" (as drawn), "kind", "action" (its text or None)}."""
        return {"shown": self._shown, "text": self.text,
                "shown_text": self._shown_text if self._shown else "", "kind": self._kind,
                "action": self._action_text if self._shown else None}
