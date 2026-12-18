"""A form whose error text is gridded under a field when the value is wrong pushes every row below
it down, and labels of different lengths leave the fields in a ragged column. A FormRow has a label
column of fixed width and a message slot that exists from the start.

    name = FormRow(form, "Name", message_chars=28)
    unit = FormRow(form, "Unit", kind="combo", values=("nm", "um"))
    keep = FormRow(form, "Keep empty rows", kind="check")
    form.columnconfigure(0, weight=1)
    for r, row in enumerate((name, unit, keep)):
        row.grid(row=r, column=0, sticky="ew")  # "ew": a narrow form cuts the message, not the row

    name.set_message("A name is needed")        # in the row's own slot: nothing moves
    name.clear_message()

One row is: the label (a FixedLabel of `label_chars`, so every row of a form has the same label
column and a long label is cut, not wider), the control, and the message slot: `message_chars` wide
at the right of the control (message="right"), or one line under the control (message="below").

Variants: kind "entry", "combo" (read-only choices), "check", "custom" (a factory
`control=lambda row: widget`, or a widget made with the same parent as the row); message "right" or
"below".
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.slot import Slot


class FormRow(ttk.Frame):
    """A label, a control and a message slot of fixed room, on one line.

    Guarantee: `set_message` and `clear_message` with any text change neither the row's requested
    size nor the place of anything; the label column is as wide in every row made with the same
    `label_chars`, whatever the labels say.

    Variants: kind "entry" | "combo" | "check" | "custom"; message "right" | "below".
    """

    VARIANTS = ("entry", "combo", "check", "custom")

    def __init__(self, parent, label, kind="entry", control=None, values=(), label_chars=14,
                 control_chars=20, message_chars=28, message="right", on_change=None, on=None, **kw):
        if kind not in self.VARIANTS:
            raise ValueError("FormRow kind %r is not one of %s" % (kind, ", ".join(self.VARIANTS)))
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(FormRow, self).__init__(parent, **kw)
        self.kind = kind
        self.on_change = on_change
        self._message_kind = ""
        self._enabled = True
        self._quiet = False
        self.var = None
        self.rowconfigure(0, minsize=theme.control_h())

        self.label = FixedLabel(self, label_chars, on=self._on, text=label)
        self.label.grid(row=0, column=0, sticky="w", padx=(0, theme.S("m")))

        if kind == "entry":
            self.var = tk.StringVar(master=self)
            self.control = ttk.Entry(self, textvariable=self.var, width=control_chars)
        elif kind == "combo":
            self.var = tk.StringVar(master=self)
            self.control = ttk.Combobox(self, textvariable=self.var, values=list(values),
                                        state="readonly", width=control_chars)
        elif kind == "check":
            self.var = tk.BooleanVar(master=self, value=False)
            self.control = ttk.Checkbutton(self, variable=self.var, text="", style=(
                "Card.TCheckbutton" if self._on == "panel" else "TCheckbutton"))
        else:
            if control is None:
                raise ValueError("FormRow kind 'custom' needs control= (a widget or a factory)")
            self.control = control(self) if callable(control) else control
        if self.control.master is self:
            self.control.grid(row=0, column=1, sticky="w")
        else:
            # a widget made beside the row (same parent): managed inside the row, above its ground
            self.control.grid(in_=self, row=0, column=1, sticky="w")
            self.control.tk.call("raise", self.control._w)
        if self.var is not None:
            self._trace = self.var.trace_add("write", self._changed)

        if message == "below":
            self.message_slot = Slot(self, lines=1, on=self._on)
            self.message_slot.grid(row=1, column=1, sticky="ew", pady=(theme.S("xs"), 0))
        else:
            # the one part that gives way: a row given less width than it asks (sticky="ew" in a
            # narrow column) keeps its label and control and cuts the message, never the row
            self.message_slot = Slot(self, lines=1, width_chars=message_chars, on=self._on)
            self.message_slot.grid(row=0, column=2, sticky="ew", padx=(theme.S("m"), 0))
            self.columnconfigure(2, weight=1)
        self.message_place = "below" if message == "below" else "right"

    # ------------------------------------------------------------------ value

    def _changed(self, *_args):
        if self._quiet or self.on_change is None:
            return
        self.on_change(self.get())

    def get(self):
        """The control's value: the text of an entry or choice, True/False of a check; for a custom
        control what its own `get()` gives (None when it has none)."""
        if self.var is not None:
            return self.var.get()
        getter = getattr(self.control, "get", None)
        return getter() if getter is not None else None

    def set(self, value):
        """Set the control's value without calling on_change."""
        self._quiet = True
        try:
            if self.var is not None:
                self.var.set(value)
            else:
                setter = getattr(self.control, "set", None)
                if setter is None:
                    raise TypeError("the custom control of this FormRow has no set()")
                setter(value)
        finally:
            self._quiet = False

    def set_values(self, values):
        """The choices of a "combo" row."""
        self.control.configure(values=list(values))

    def set_enabled(self, on):
        """Enable or disable the control (a choice stays read-only)."""
        self._enabled = bool(on)
        try:
            self.control.state(["!disabled"] if on else ["disabled"])
        except (AttributeError, tk.TclError):
            self.control.configure(state="normal" if on else "disabled")

    # ------------------------------------------------------------------ message

    def set_message(self, text, kind="error"):
        """Say something about the row's value in its message slot (`kind`: error, warn, ok, info,
        muted). The text is cut to the slot, whole in its tooltip; nothing moves."""
        self._message_kind = kind if text else ""
        if text:
            self.message_slot.show(text, kind)
        else:
            self.message_slot.clear()

    def clear_message(self):
        """Empty the message slot. Nothing moves."""
        self._message_kind = ""
        self.message_slot.clear()

    def destroy(self):
        """Drops the variable's trace, then destroys the row."""
        if self.var is not None and getattr(self, "_trace", None):
            try:
                self.var.trace_remove("write", self._trace)
            except Exception:  # noqa: BLE001 - the interpreter is going
                pass
            self._trace = None
        super(FormRow, self).destroy()

    def test_state(self):
        """{"kind", "label" (whole), "label_shown", "value", "message" (whole), "message_shown" (as
        drawn), "message_kind", "message_place", "enabled", "req_size"}."""
        slot = self.message_slot.test_state()
        return {
            "kind": self.kind,
            "label": self.label.text,
            "label_shown": self.label.shown_text,
            "value": self.get(),
            "message": slot["text"],
            "message_shown": slot["shown_text"],
            "message_kind": self._message_kind,
            "message_place": self.message_place,
            "enabled": self._enabled,
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
        }
