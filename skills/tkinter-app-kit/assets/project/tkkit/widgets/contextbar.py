"""A row of comboboxes sized by their content changes width when the choices are loaded, and a hint
beside them pushes the row or runs off the window. A ContextBar is a row of labelled controls of
fixed widths, laid out by measuring: data never moves it.

    bar = ContextBar(root, [Field("dataset", "Dataset", width_chars=26),
                            Field("group", "Group", width_chars=14),
                            Field("search", "Find", kind="text", width_chars=16)],
                     on_change=lambda key, value: shell.set_context(**{key: value}),
                     hint="No data yet - add a folder")
    bar.grid(row=0, column=0, sticky="ew")          # give it the width: it asks for little itself
    bar.set_options("dataset", [(1, "Run 1 (2,000 rows)"), (2, "Run 2")])
    bar.set("dataset", 2)

The bar knows nothing about where its choices come from. A "choice" is a readonly combobox whose
options are `(value, label)` pairs (or plain values); a "text" is an entry committed with Return or
when it loses the focus. A pick by the user calls `on_change(key, value)`.

Every control has the width of its `width_chars`, whatever it shows: a chosen label longer than its
box is cut with an ellipsis and whole in the tooltip. The items are placed, each row measured against
the bar's own width: when the bar is narrower than its items ask on one row, the last items go to a
second row. Only a change of the bar's width can do that. The hint stands in a Slot after the last
item and takes the width left there (at most `hint_chars`), cut with an ellipsis.

Variants: "choices" (comboboxes only), "choices and fields" (with text fields or controls added
with `add_item`), "with hint".
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.slot import Slot
from tkkit.widgets.tooltip import Tooltip, ellipsize

MIN_HINT_CHARS = 6        # with less room than this after the last item the hint is not placed


class Field(object):
    """One labelled control of a ContextBar: `key` (its name in `values()`), `label` (the words
    before it), `kind` ("choice": a combobox; "text": an entry) and `width_chars` (its fixed
    width in mean characters)."""

    def __init__(self, key, label, kind="choice", width_chars=18):
        if kind not in ("choice", "text"):
            raise ValueError("a Field is a 'choice' or a 'text', not %r" % (kind,))
        self.key = key
        self.label = label
        self.kind = kind
        self.width_chars = int(width_chars)


class _Item(object):
    __slots__ = ("key", "kind", "label", "control", "var", "tooltip")

    def __init__(self, key, kind, label, control):
        self.key = key
        self.kind = kind            # "choice" | "text" | "custom"
        self.label = label          # a widget or None
        self.control = control
        self.var = None
        self.tooltip = None


def _pair(option):
    if isinstance(option, (tuple, list)) and len(option) == 2:
        return option[0], str(option[1])
    return option, str(option)


class ContextBar(ttk.Frame):
    """A row of labelled choices and fields of fixed widths: the shared context of an application.

    Guarantee: `set_options`, `set`, `set_hint` and `set_enabled` change no requested size and move
    no item, whatever the texts; no item ends outside the bar (the items flow to further rows when
    the bar is narrow, by the bar's width alone); a label that does not fit its box is cut with an
    ellipsis and whole in the tooltip.

    Variants: choices; choices and fields; with hint.
    """

    VARIANTS = ("choices", "choices and fields", "with hint")

    def __init__(self, parent, fields, on_change=None, hint="", hint_chars=40, **kw):
        kw.setdefault("style", "Bar.TFrame")
        super(ContextBar, self).__init__(parent, **kw)
        self.on_change = on_change
        self.hint_chars = int(hint_chars)
        self._padx, self._pady = theme.S("m"), theme.S("s")
        self._items = []           # _Item, in the bar's order
        self._choices = {}         # key -> [(value, label)]
        self._values = {}          # key -> value
        self._enabled = {}         # key -> what set_enabled asked
        self._hint = ""
        self._rows = 1
        self._places = None
        self._laid_w = -1
        self.hint_slot = Slot(self, lines=1, on="bar")
        for f in fields:
            self._add_field(f if isinstance(f, Field) else Field(*f))
        self.bind("<Configure>", self._on_configure, add="+")
        self._layout()
        self.set_hint(hint)

    # ------------------------------------------------------------------ building

    def _add_field(self, f):
        if f.key in self._values:
            raise ValueError("two fields named %r" % (f.key,))
        lab = ttk.Label(self, text=f.label, style="Bar.TLabel")
        if f.kind == "choice":
            ctl = ttk.Combobox(self, state="disabled", width=f.width_chars, values=())
            ctl.bind("<<ComboboxSelected>>", lambda e=None, k=f.key: self._picked(k), add="+")
            item = _Item(f.key, "choice", lab, ctl)
            item.tooltip = Tooltip(ctl, lambda e=None, k=f.key: self.tip(k))
        else:
            var = tk.StringVar(master=self)
            ctl = ttk.Entry(self, textvariable=var, width=f.width_chars)
            ctl.bind("<Return>", lambda e=None, k=f.key: self.commit(k), add="+")
            ctl.bind("<FocusOut>", lambda e=None, k=f.key: self.commit(k), add="+")
            item = _Item(f.key, "text", lab, ctl)
            item.var = var
        self._items.append(item)
        self._choices[f.key] = []
        self._values[f.key] = None
        self._enabled[f.key] = True

    def add_item(self, key, label, widget, after=None):
        """Put a control of another kind among the fields: `widget` (made with the bar as its
        parent) with `label` (a string, a widget of the bar, or None) before it, after the item
        `after` (at the end when None). It flows with the others; the bar does not read it."""
        if key in self.item_keys():
            raise ValueError("two items named %r" % (key,))
        if isinstance(label, str):
            label = ttk.Label(self, text=label, style="Bar.TLabel")
        keys = self.item_keys()
        at = keys.index(after) + 1 if after in keys else len(self._items)
        self._items.insert(at, _Item(key, "custom", label, widget))
        self._enabled[key] = True
        self._layout(force=True)

    def item_keys(self):
        """The keys of the items in the bar's order (fields and added items)."""
        return [it.key for it in self._items]

    def _item(self, key):
        for it in self._items:
            if it.key == key:
                return it
        raise KeyError("the bar has no item %r (it has: %s)" % (key, ", ".join(map(str, self.item_keys()))))

    def control(self, key):
        """The widget of an item (a ttk.Combobox, a ttk.Entry, or what `add_item` was given)."""
        return self._item(key).control

    # ------------------------------------------------------------------ choices and values

    def set_options(self, key, options):
        """The choices of one combobox: `(value, label)` pairs or plain values. The current value
        stays shown when it is listed. A choice without options is disabled."""
        it = self._item(key)
        if it.kind != "choice":
            raise KeyError("%r is not a choice" % (key,))
        self._choices[key] = [_pair(o) for o in options]
        it.control.configure(values=[lab for _, lab in self._choices[key]])
        self._apply_state(it)
        self._show(it)

    def options(self, key):
        """The `(value, label)` pairs of a choice."""
        return list(self._choices[key])

    def set(self, key, value, notify=False):
        """Set an item's value without a user pick. A choice shows the label of `value` when it is
        offered (nothing otherwise; the value is kept and shown once it is offered). With `notify`,
        `on_change(key, value)` is called."""
        it = self._item(key)
        if it.kind == "custom":
            raise KeyError("%r was added with add_item: the bar does not hold its value" % (key,))
        self._values[key] = value
        self._show(it)
        if notify and self.on_change is not None:
            self.on_change(key, value)

    def get(self, key):
        """The value of a field (a choice: the picked option's value; a text: its committed text)."""
        return self._values[key]

    def values(self):
        """key -> value of every field."""
        return dict(self._values)

    def pick(self, key, label):
        """What a user pick of the option labelled `label` does (for tests and shortcuts): the
        value is set and `on_change(key, value)` is called. KeyError when it is not offered. For a
        text field: the text is typed and committed."""
        it = self._item(key)
        if it.kind == "text":
            it.var.set(label)
            self.commit(key)
            return
        labels = [lab for _, lab in self._choices[key]]
        if label not in labels:
            raise KeyError("%s %r is not offered (choices: %s)" % (key, label, ", ".join(labels)))
        it.control.current(labels.index(label))
        self._picked(key)

    def set_enabled(self, key, on):
        """Enable or disable an item. A choice without options stays disabled either way."""
        it = self._item(key)
        self._enabled[key] = bool(on)
        self._apply_state(it)

    def _apply_state(self, it):
        on = self._enabled.get(it.key, True)
        try:
            if it.kind == "choice":
                it.control.configure(state="readonly" if (on and self._choices[it.key]) else "disabled")
            elif it.kind == "text":
                it.control.configure(state="normal" if on else "disabled")
            else:
                it.control.state(["!disabled"] if on else ["disabled"])
        except (tk.TclError, AttributeError):
            pass

    def _is_enabled(self, it):
        if it.kind == "choice":
            return bool(self._enabled[it.key] and self._choices[it.key])
        return bool(self._enabled.get(it.key, True))

    def _label_of(self, key):
        value = self._values[key]
        for v, lab in self._choices[key]:
            if v == value:
                return lab
        return ""

    def _text_room(self, it):
        """The pixels a combobox has for its text: its fixed width less the arrow and the padding."""
        width = it.control.winfo_reqwidth()
        return width - theme.P(theme.SIZE["arrow"]) - 4 * theme.S("s") - theme.S("m")

    def _show(self, it):
        if it.kind == "choice":
            label = self._label_of(it.key)
            shown = ellipsize(label, "body", self._text_room(it))
            if it.control.get() != shown:
                it.control.set(shown)
        elif it.kind == "text":
            text = "" if self._values[it.key] is None else str(self._values[it.key])
            if it.var.get() != text:
                it.var.set(text)

    def tip(self, key):
        """The tooltip of a choice: the whole label when the box shows it cut, else None."""
        label = self._label_of(key)
        return label if label and self._item(key).control.get() != label else None

    def _picked(self, key):
        it = self._item(key)
        i = it.control.current()
        opts = self._choices[key]
        if not 0 <= i < len(opts):
            self._show(it)
            return
        value = opts[i][0]
        self._values[key] = value
        self._show(it)                      # the box shows the label cut to its room
        try:
            it.control.selection_clear()
        except tk.TclError:
            pass
        if self.on_change is not None:
            self.on_change(key, value)

    def commit(self, key):
        """What Return in a text field (or leaving it) does: its text becomes the field's value and
        `on_change(key, text)` is called, once per change."""
        it = self._item(key)
        if it.kind != "text":
            return
        text = it.var.get()
        if text == ("" if self._values[key] is None else str(self._values[key])):
            return
        self._values[key] = text
        if self.on_change is not None:
            self.on_change(key, text)

    # ------------------------------------------------------------------ the hint

    def set_hint(self, text, kind="muted"):
        """The words after the last item ("No data yet - add a folder"; "" for none), cut with an
        ellipsis to the width left there. Nothing moves."""
        self._hint = "" if text is None else str(text)
        if self._hint:
            self.hint_slot.show(self._hint, kind)
        else:
            self.hint_slot.clear()

    # ------------------------------------------------------------------ layout: measured, placed

    def _on_configure(self, event=None):
        if event is not None and event.widget is self and event.width != self._laid_w:
            self._layout(event.width)

    def _layout(self, width=None, force=False):
        """Place every item: one row when the bar's width holds them, else as many rows as needed.
        Reads only the bar's width and the items' fixed requested sizes."""
        if width is None:
            width = self.winfo_width()
        self._laid_w = width
        padx, pady = self._padx, self._pady
        gap, lab_gap, row_gap = theme.S("l"), theme.S("s"), theme.S("s")
        known = width > 1
        inner = max(1, width - 2 * padx)
        row_h = theme.control_h()
        sizes = []
        for it in self._items:
            lw = it.label.winfo_reqwidth() if it.label is not None else 0
            lh = it.label.winfo_reqheight() if it.label is not None else 0
            cw, ch = it.control.winfo_reqwidth(), it.control.winfo_reqheight()
            row_h = max(row_h, lh, ch)
            sizes.append((lw, lh, cw, ch))
        places = []
        x, row, widest = 0, 0, 0
        for it, (lw, lh, cw, ch) in zip(self._items, sizes):
            need = lw + (lab_gap if lw else 0) + cw
            widest = max(widest, need)
            if known and x > 0 and x + gap + need > inner:
                row, x = row + 1, 0
            elif x > 0:
                x += gap
            y = pady + row * (row_h + row_gap)
            if it.label is not None:
                places.append((it.label, padx + x, y + (row_h - lh) // 2, lw, lh))
                x += lw + lab_gap
            if known:
                cw = max(1, min(cw, inner - x))            # never past the bar's end
            places.append((it.control, padx + x, y + (row_h - ch) // 2, cw, ch))
            x += cw
        rows = row + 1
        hint_h = self.hint_slot.winfo_reqheight()
        hint_x = x + (theme.S("xl") if x else 0)
        left = (inner - hint_x) if known else 0
        hint_w = min(left, int(round(self.hint_chars * theme.char_w("body"))))
        if hint_w >= int(MIN_HINT_CHARS * theme.char_w("body")):
            places.append((self.hint_slot, padx + hint_x,
                           pady + row * (row_h + row_gap) + (row_h - hint_h) // 2, hint_w, hint_h))
        else:
            places.append((self.hint_slot, None, None, 0, 0))
        key = [(str(w), px, py, pw, ph) for w, px, py, pw, ph in places]
        if not force and key == self._places:
            return
        self._places = key
        self._rows = rows
        for w, px, py, pw, ph in places:
            if px is None:
                w.place_forget()
            else:
                w.place(x=px, y=py, width=pw, height=ph)
        # the bar asks for its rows' height and for no more width than its widest item: the layout
        # that holds it gives the width (sticky="ew"), and data never changes what it asks
        self.configure(width=widest + 2 * padx,
                       height=2 * pady + rows * row_h + (rows - 1) * row_gap)

    def destroy(self):
        """Take down the tooltips' pending timers, then destroy."""
        for it in self._items:
            if it.tooltip is not None:
                it.tooltip.hide()
        super(ContextBar, self).destroy()

    def test_state(self):
        """{"fields": [keys in order], "values": {key: value}, "labels": {key: the whole label a
        choice shows or a field's text}, "labels_shown": {key: as drawn}, "enabled": {key: bool},
        "hint" (whole), "hint_shown" (as drawn, "" when it has no room), "rows", "req_size": (w, h)}."""
        labels, shown, enabled = {}, {}, {}
        for it in self._items:
            enabled[it.key] = self._is_enabled(it)
            if it.kind == "choice":
                labels[it.key] = self._label_of(it.key)
                shown[it.key] = it.control.get()
            elif it.kind == "text":
                labels[it.key] = shown[it.key] = it.var.get()
        hint_placed = self.hint_slot.winfo_manager() == "place"
        return {"fields": self.item_keys(), "values": dict(self._values), "labels": labels,
                "labels_shown": shown, "enabled": enabled, "hint": self._hint,
                "hint_shown": self.hint_slot.test_state()["shown_text"] if hint_placed else "",
                "rows": self._rows, "req_size": (self.winfo_reqwidth(), self.winfo_reqheight())}
