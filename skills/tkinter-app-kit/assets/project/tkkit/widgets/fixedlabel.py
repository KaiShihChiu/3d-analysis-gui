"""A label whose text comes from data asks for the width of that text: a title holding a count or a
file name widens its whole column when the data arrives. A FixedLabel has its room from the start.

    name = FixedLabel(parent, width_chars=24)
    name.grid(row=0, column=1, sticky="w")
    name.set("a_very_long_measurement_file_name_2026.csv")    # shown "a_very_long_measurem…"

The label asks for `width_chars` mean characters and `lines` lines, never more, never less. A longer
text is cut with an ellipsis: at the "end", in the "middle" (paths, file names) or after a whole
word ("words"); the whole text is in the tooltip. Given more room by the layout (sticky="ew") it
uses the room it got, and still asks for the same.

Variants: "end", "middle", "words" (where the cut falls); lines=1 or more.
"""
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.tooltip import Tooltip, wrap_lines


class FixedLabel(ttk.Frame):
    """A text of fixed room that follows data.

    Guarantee: `winfo_reqwidth()` and `winfo_reqheight()` do not depend on the text, so setting a
    longer text never moves or widens anything; a text that does not fit ends in an ellipsis and
    the tooltip holds all of it.
    """

    VARIANTS = ("end", "middle", "words")

    def __init__(self, parent, width_chars, lines=1, where="end", font="body", kind="info", on=None,
                 anchor="w", text="", **kw):
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(FixedLabel, self).__init__(parent, **kw)
        self.width_chars = width_chars
        self.lines = max(1, int(lines))
        self._where = where
        self._font = font
        self._kind = kind
        self.configure(width=max(1, int(round(width_chars * theme.char_w(font)))),
                       height=self.lines * theme.line_h(font))
        self.pack_propagate(False)
        self.grid_propagate(False)
        self.label = ttk.Label(self, text="", anchor=anchor, font=theme.FONT[font],
                               style=theme.label_style(kind, self._on))
        # a ttk label keeps `label_chrome` px around its text: placed that much outside the frame,
        # the text has the whole of the room and loses neither its descenders nor its ellipsis
        chrome = theme.SIZE["label_chrome"]
        self.label.place(x=-chrome, y=-chrome, relwidth=1.0, relheight=1.0, width=2 * chrome,
                         height=2 * chrome)
        self.tooltip = Tooltip(self.label, "")
        self._text = ""
        self._tip = ""
        self._shown = ""
        self._fit_w = -1
        self.bind("<Configure>", self._on_configure, add="+")
        if text:
            self.set(text)

    def set(self, text, kind=None, tip=None):
        """Show `text` (cut to the label's room). `kind` (info, ok, warn, error, muted, busy)
        changes its colour. `tip` is a tooltip that says more than the text; without one the
        tooltip is the whole text, and only while it is cut."""
        self._text = "" if text is None else str(text)
        self._tip = tip or ""
        if kind is not None and kind != self._kind:
            self._kind = kind
            self.label.configure(style=theme.label_style(kind, self._on))
        self._fit(force=True)

    @property
    def text(self):
        """The whole text."""
        return self._text

    @property
    def shown_text(self):
        """The text as drawn (with its ellipsis when cut)."""
        return self._shown

    def _on_configure(self, event=None):
        if event is None or event.widget is self:
            self._fit()

    def _fit(self, force=False):
        width = self.winfo_width()
        if width <= 1:                                   # not laid out yet: the asked width
            width = int(self.cget("width"))
        if not force and width == self._fit_w:
            return
        self._fit_w = width
        shown = "\n".join(wrap_lines(self._text, self._font, width, self.lines, self._where)) \
            if self._text else ""
        if shown != self._shown:
            self._shown = shown
            self.label.configure(text=shown)
        self.tooltip.set(self._tip or (self._text if shown != self._text else ""))

    def test_state(self):
        """{"text" (whole), "shown_text" (as drawn), "cut", "kind", "width", "height", "req_width",
        "req_height", "tooltip" (the tip's text or None)}."""
        return {"text": self._text, "shown_text": self._shown, "cut": self._shown != self._text,
                "kind": self._kind, "width": self.winfo_width(), "height": self.winfo_height(),
                "req_width": self.winfo_reqwidth(), "req_height": self.winfo_reqheight(),
                "tooltip": self.tooltip.test_state()["text"]}
