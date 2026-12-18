"""A panel that shows "No data yet" as a small label and its table only once data came is two
different sizes: the window jumps on the first load. An EmptyState lies over the panel as it will
be when loaded, so empty and loaded are the same size.

    table = VirtualTable(panel, columns)          # the loaded panel, built at once
    table.grid(row=0, column=0, sticky="nsew")
    empty = EmptyState(panel, "No files yet", variant="action", action_text="Add a folder...",
                       action=self.add_folder)
    empty.show()                                  # over the whole of `panel`
    empty.hide()                                  # when the rows arrive: nothing moves
    empty.show("Could not read the folder", detail=str(error), kind="error")

It is a frame placed over the area of its parent (inside the parent's own padding) and raised above
the parent's other children; `place` gives no size to the parent, so showing and hiding it changes
no geometry. The words are centred, cut to the width there is (two lines each, whole text in the
tooltip).

Variants: "plain" (the words), "action" (a button under them), "error" (the words in the error
colour, with a detail line).
"""
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.fixedlabel import FixedLabel


class EmptyState(ttk.Frame):
    """The message of a panel without data, over the panel, the same size as the panel.

    Guarantee: `show` and `hide` change neither the parent's requested size nor the place or size
    of any sibling; when shown it covers every sibling.

    Variants: "plain", "action", "error".
    """

    VARIANTS = ("plain", "action", "error")
    TEXT_LINES = 2

    def __init__(self, parent, text="No data yet", detail="", variant="plain", action_text=None,
                 action=None, on=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("EmptyState variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(EmptyState, self).__init__(parent, **kw)
        self.variant = variant
        self._text = text or ""
        self._detail = detail or ""
        self._kind = "error" if variant == "error" else "muted"
        self._shown = False
        self._action_text = action_text if variant == "action" else None
        self.action = action
        self.button = None

        # the words, centred in the overlay: a column as wide as the overlay less a margin. Text and
        # detail each have two lines of room; a one-line text stands at the bottom of its room and a
        # one-line detail at the top of its own, so the two stay together
        box = self.box = ttk.Frame(self, style=theme.frame_style(self._on))
        box.place(relx=0.5, rely=0.5, anchor="center", relwidth=1.0, width=-2 * theme.S("xl"))
        box.columnconfigure(0, weight=1)
        self.text_label = FixedLabel(box, 1, lines=self.TEXT_LINES, font="bold", on=self._on,
                                     kind=self._kind, anchor="s", text=self._text)
        self.text_label.label.configure(justify="center")
        self.text_label.grid(row=0, column=0, sticky="ew")
        self.detail_label = FixedLabel(box, 1, lines=self.TEXT_LINES, on=self._on, kind="muted",
                                       anchor="n", text=self._detail)
        self.detail_label.label.configure(justify="center")
        self.detail_label.grid(row=1, column=0, sticky="ew", pady=(theme.S("s"), 0))
        if self._action_text:
            self.button = ttk.Button(box, text=self._action_text, command=self._act, takefocus=0)
            self.button.grid(row=2, column=0, pady=(theme.S("l"), 0))

    def _act(self):
        if self.action is not None:
            self.action()

    def show(self, text=None, detail=None, kind=None):
        """Lay the message over the parent. `text` and `detail` replace the words when given;
        `kind` (muted, info, ok, warn, error) colours the text."""
        if text is not None:
            self._text = text
            self.text_label.set(text)
        if detail is not None:
            self._detail = detail
            self.detail_label.set(detail)
        if kind is not None and kind != self._kind:
            self._kind = kind
            self.text_label.set(self._text, kind=kind)
        self._shown = True
        self.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.tk.call("raise", self._w)

    def hide(self):
        """Take the message away: the panel under it is as it was."""
        self._shown = False
        self.place_forget()

    @property
    def shown(self):
        """Whether the message lies over the panel now."""
        return self._shown

    def _covers(self):
        if not self._shown or not self.winfo_ismapped():
            return False
        x0, y0 = self.winfo_x(), self.winfo_y()
        x1, y1 = x0 + self.winfo_width(), y0 + self.winfo_height()
        parent = self.master
        # the parent's own area, less its padding (taken as the same on both sides)
        if x1 < parent.winfo_width() - x0 or y1 < parent.winfo_height() - y0:
            return False
        for w in parent.winfo_children():
            if w is self or not w.winfo_ismapped() or w.winfo_manager() == "wm":
                continue
            if (w.winfo_x() < x0 or w.winfo_y() < y0 or w.winfo_x() + w.winfo_width() > x1
                    or w.winfo_y() + w.winfo_height() > y1):
                return False
        return True

    def test_state(self):
        """{"variant", "shown", "text" (whole), "text_shown" (as drawn), "detail", "kind", "action"
        (the button's text or None), "covers" (shown, as large as the parent's area and over every
        sibling)}."""
        return {
            "variant": self.variant,
            "shown": self._shown,
            "text": self._text,
            "text_shown": self.text_label.shown_text,
            "detail": self._detail,
            "kind": self._kind,
            "action": self._action_text,
            "covers": self._covers(),
        }
