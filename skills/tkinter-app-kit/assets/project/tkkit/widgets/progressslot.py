"""A progress bar that is gridded when work starts and removed when it ends moves the buttons beside
it and everything under it, twice per run. A ProgressSlot is the bar's room, there from the start.

    progress = ProgressSlot(parent, variant="bar+text")
    progress.grid(row=3, column=0, sticky="w")          # its room is taken now, empty
    progress.start("Reading...")                        # to and fro until a fraction is known
    progress.set(0.4, "40 of 100 files")
    progress.stop("Done")                               # the bar goes, the words stay; same size

The slot is one line of text high. The bar is `length` pixels (at 96 dpi) long; the text has room
for `text_chars` mean characters and is cut with an ellipsis (whole text in the tooltip). Given more
width by the layout, the text (or, without text, the bar) takes it; the slot still asks for the same.

Variants: "bar" (the bar alone), "text" (words alone: "40 of 100"), "bar+text" (the bar, then words).
"""
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.fixedlabel import FixedLabel


BAR_CHROME = 3        # the trough's own border and margin on each side in the clam theme (not scaled)


def bar_height():
    """The height to give a ttk progress bar so that its fill is `SIZE["progress_h"]` thick: the
    trough keeps 3 pixels on each side for itself, and a bar given less shows no fill at all."""
    return theme.P(theme.SIZE["progress_h"]) + 2 * BAR_CHROME


class ProgressSlot(ttk.Frame):
    """A fixed-size place for a progress bar and a line of words.

    Guarantee: `start`, `set` and `stop` change neither the slot's requested size nor its actual
    one, so nothing beside or below it moves; after `stop` no timer of the bar's animation is left.

    Variants: "bar", "text", "bar+text".
    """

    VARIANTS = ("bar", "text", "bar+text")

    def __init__(self, parent, variant="bar", length=None, text_chars=24, on=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("ProgressSlot variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(ProgressSlot, self).__init__(parent, **kw)
        self.variant = variant
        self._has_bar = variant in ("bar", "bar+text")
        self._has_text = variant in ("text", "bar+text")
        self._bar_w = theme.P(length if length is not None else theme.SIZE["progress_w"] * 2) \
            if self._has_bar else 0
        gap = theme.S("m") if (self._has_bar and self._has_text) else 0
        text_w = int(round(text_chars * theme.char_w("body"))) if self._has_text else 0
        self.configure(width=max(1, self._bar_w + gap + text_w),
                       height=max(theme.line_h("body"), bar_height()))
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._active = False
        self._mode = ""
        self._fraction = None
        self._text = ""
        self.bar = None
        self.label = None
        if self._has_bar:
            self.bar = ttk.Progressbar(self, mode="determinate", maximum=1.0)
        if self._has_text:
            self.label = FixedLabel(self, text_chars, on=self._on, kind="muted")
            self.label.place(x=self._bar_w + gap, y=0, relwidth=1.0, width=-(self._bar_w + gap),
                             relheight=1.0)

    def _show_bar(self):
        thick = bar_height()
        if self._has_text:
            self.bar.place(x=0, rely=0.5, y=-(thick // 2), width=self._bar_w, height=thick)
        else:
            self.bar.place(x=0, rely=0.5, y=-(thick // 2), relwidth=1.0, height=thick)

    def _say(self, text):
        if text is not None:
            self._text = text
            if self.label is not None:
                self.label.set(text)

    def start(self, text=""):
        """Work began and its length is not known: the bar runs to and fro."""
        self._active = True
        self._fraction = None
        self._say(text)
        if self.bar is not None:
            if self._mode != "indeterminate":
                self.bar.configure(mode="indeterminate")
                self.bar.start(40)
            self._show_bar()
        self._mode = "indeterminate"

    def set(self, fraction, text=None):
        """Show how far the work is: `fraction` in 0..1 (None: not known, as `start`). `text`
        replaces the words when given."""
        if fraction is None:
            self.start(self._text if text is None else text)
            return
        self._active = True
        self._fraction = min(1.0, max(0.0, float(fraction)))
        self._say(text)
        if self.bar is not None:
            if self._mode == "indeterminate":
                self.bar.stop()
            self.bar.configure(mode="determinate", value=self._fraction)
            self._show_bar()
        self._mode = "determinate"

    def stop(self, text=""):
        """The work ended: the bar goes (its animation with it), `text` stays as the last word.
        The slot keeps its size."""
        self._active = False
        self._fraction = None
        self._say(text)
        if self.bar is not None:
            if self._mode == "indeterminate":
                self.bar.stop()
            self.bar.configure(mode="determinate", value=0.0)
            self.bar.place_forget()
        self._mode = ""

    @property
    def active(self):
        """Whether work is shown as running."""
        return self._active

    def destroy(self):
        """Stops the bar's animation, then destroys the slot."""
        if self.bar is not None and self._mode == "indeterminate":
            try:
                self.bar.stop()
            except Exception:  # noqa: BLE001 - the window is going
                pass
        self._mode = ""
        super(ProgressSlot, self).destroy()

    def test_state(self):
        """{"variant", "active", "mode" ("" | "determinate" | "indeterminate"), "fraction", "text"
        (whole), "text_shown" (as drawn), "bar_shown", "size", "req_size"}."""
        return {
            "variant": self.variant,
            "active": self._active,
            "mode": self._mode,
            "fraction": self._fraction,
            "text": self._text,
            "text_shown": self.label.shown_text if self.label is not None else "",
            "bar_shown": bool(self.bar is not None and self.bar.winfo_manager()),
            "size": (self.winfo_width(), self.winfo_height()),
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
        }
