"""A message shown with grid() and taken away with grid_remove() or pack_forget() pushes everything
below it down and up again. A Slot is a fixed-size place: what appears in it moves nothing.

    slot = Slot(parent, lines=1, width_chars=30)
    slot.grid(row=1, column=0, sticky="ew")        # its room is taken now, empty
    slot.show("3 rows could not be read", kind="warn")
    slot.clear()

    bar = ttk.Progressbar(slot)                    # a child made with the slot as its parent
    slot.show(bar)                                 # placed over the slot's area
    slot.clear()                                   # gone; the slot keeps its size

The slot asks for `lines` lines of text in height and, with `width_chars`, that many mean characters
in width (without it the width comes from the layout: use sticky="ew"). It never asks for more or
less, whatever it holds. A text wider than the slot is cut with an ellipsis (on the last line when
`lines` > 1) and the whole text is in its tooltip. Words that must stay readable at the end of a
cut text ("(click for all)") are given as its `tail`: `slot.show(text, tail=hint)`.

Variants: "text" (lines=1), "lines" (lines=2 or more, wrapped), "child" (holds a widget).
"""
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.tooltip import ELLIPSIS, Tooltip, ellipsize, wrap_lines


class Slot(ttk.Frame):
    """A fixed-size frame holding a text or a child that appears and disappears.

    Guarantee: `winfo_reqwidth()` and `winfo_reqheight()` are the same empty, with any text and
    with any child, so `show` and `clear` move no neighbour.
    """

    VARIANTS = ("text", "lines", "child")

    def __init__(self, parent, lines=1, width_chars=None, font="body", on=None, anchor="w",
                 where="end", pad=(0, 0), height_px=None, **kw):
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(Slot, self).__init__(parent, **kw)
        self.lines = max(1, int(lines))
        self.width_chars = width_chars
        self._font = font
        self._where = where
        self._padx, self._pady = int(pad[0]), int(pad[1])
        # height_px (real pixels, e.g. theme.control_h()): the room of a child higher than text
        height = max(self.lines * theme.line_h(font) + 2 * self._pady, int(height_px or 0))
        width = (int(round(width_chars * theme.char_w(font))) + 2 * self._padx) if width_chars else 1
        self.configure(width=width, height=height)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._text = ""
        self._tail = ""
        self._tip = ""
        self._kind = "info"
        self._child = None
        self._shown_text = ""
        self._fit_w = -1
        self.label = ttk.Label(self, text="", anchor=anchor, font=theme.FONT[font],
                               style=theme.label_style("info", self._on),
                               justify="left" if anchor != "center" else "center")
        # a ttk label keeps `label_chrome` px around its text: placed that much outside its room,
        # the text has the whole of the room and loses neither its descenders nor its ellipsis
        chrome = theme.SIZE["label_chrome"]
        self.label.place(x=self._padx - chrome, y=self._pady - chrome, relwidth=1.0, relheight=1.0,
                         width=2 * chrome - 2 * self._padx, height=2 * chrome - 2 * self._pady)
        self.tooltip = Tooltip(self.label, "")
        self.bind("<Configure>", self._on_configure, add="+")

    # ------------------------------------------------------------------ content

    def show(self, content, kind="info", tip=None, tail=""):
        """Put a text (a string; `kind` colours it: info, ok, warn, error, muted, busy) or a child
        widget (made with this slot as its parent) into the slot. What was there goes. `tip` is a
        tooltip that says more than the text (the items a "+3 more" stands for); without one the
        tooltip is the whole text, and only while it is cut. `tail`: words that end the text and
        are never cut ("   (click for all)"): in a slot of one line the text before them gives
        way, and the whole (`text`, the tooltip) is the text and its tail. In a slot of more
        lines, and where the tail alone has no room, the tail is cut like any text."""
        self._tip = tip or ""
        self._tail = ""
        if isinstance(content, str):
            self._drop_child()
            self._tail = tail or ""
            self._text, self._kind = content + self._tail, kind
            self.label.configure(style=theme.label_style(kind, self._on))
            self._fit(force=True)
            return
        self._text = ""
        self._fit(force=True)
        if self._child is not None and self._child is not content:
            self._drop_child()
        self._child = content
        content.place(in_=self, x=self._padx, y=self._pady, relwidth=1.0, relheight=1.0,
                      width=-2 * self._padx, height=-2 * self._pady)
        content.tk.call("raise", content._w)       # above the label, inside this window only

    def clear(self):
        """Empty the slot. Its size stays."""
        self._drop_child()
        self._text = self._tip = self._tail = ""
        self._fit(force=True)

    def _drop_child(self):
        child, self._child = self._child, None
        if child is not None:
            try:
                child.place_forget()
            except Exception:  # noqa: BLE001 - destroyed by its owner
                pass

    @property
    def text(self):
        """The whole text the slot holds ("" when empty or holding a child)."""
        return self._text

    def _on_configure(self, event=None):
        if event is None or event.widget is self:
            self._fit()

    def _fit(self, force=False):
        width = self.winfo_width() - 2 * self._padx
        if width <= 1:                                   # not laid out yet: the asked width
            width = int(self.cget("width")) - 2 * self._padx
        if not force and width == self._fit_w:
            return
        self._fit_w = width
        if width <= 1 or not self._text:
            shown = self._text
        else:
            shown = "\n".join(wrap_lines(self._text, self._font, width, self.lines, self._where))
            if self._tail and shown != self._text and self.lines == 1:
                # the text does not fit: its tail stays whole and what stands before it is cut
                room = width - theme.measure(self._tail, self._font)
                if room >= theme.measure(ELLIPSIS, self._font):
                    body = self._text[:len(self._text) - len(self._tail)]
                    shown = ellipsize(body, self._font, room, self._where) + self._tail
        if shown != self._shown_text:
            self._shown_text = shown
            self.label.configure(text=shown)
        self.tooltip.set(self._tip or (self._text if shown != self._text else ""))

    def test_state(self):
        """{"shown", "text" (whole), "shown_text" (as drawn), "cut", "kind", "child", "lines",
        "width", "height", "req_width", "req_height"}."""
        return {"shown": bool(self._text) or self._child is not None, "text": self._text,
                "shown_text": self._shown_text, "cut": self._shown_text != self._text,
                "kind": self._kind, "child": self._child is not None, "lines": self.lines,
                "width": self.winfo_width(), "height": self.winfo_height(),
                "req_width": self.winfo_reqwidth(), "req_height": self.winfo_reqheight()}
