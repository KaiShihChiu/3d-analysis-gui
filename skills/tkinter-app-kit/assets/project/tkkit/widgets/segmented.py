"""A segmented control gridded in shared columns takes the width of its longest label in every row:
a long label in row 2 widens row 1, the control ends outside its card and the card is cut. Here every
row is measured on its own against the width the parent really gives.

    seg = Segmented(parent, [("table", "Table"), ("chart", "Chart")], on_change=self.show)
    seg.grid(row=0, column=0, sticky="ew")      # give it the row: it lays out to the width it gets

    pages = Segmented(parent, names, variant="wrap", rows=2)     # room for two rows from the start

The buttons are placed by the control itself, each row from x = 0 with the widths of its own
buttons: nothing is shared between rows. The control asks for one row of its labels at their natural
size, at most `ASK_MAX` pixels at 96 dpi, so a long list of options never widens its parent; give it
more with sticky="ew" (or fill="x").

Variants:
- "row": always one row. When the width is less than the labels ask, the widest buttons shrink and
  their labels are cut with an ellipsis (whole label in the tooltip); the last button always ends
  inside the control.
- "wrap": as many rows as the width needs. With `rows`, the height of that many rows is reserved
  from the start and wrapping moves nothing below; without it the height follows the number of rows,
  which only a change of width can alter. A row never holds more than fits: a single label wider
  than the control is cut.
"""
import math
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.tooltip import Tooltip, ellipsize

ASK_MAX = 320            # px at 96 dpi: the most the control asks for in width


class Segmented(ttk.Frame):
    """Mutually exclusive buttons for a view mode or a page.

    Guarantee: every button ends inside the control at any width (`test_state()["overflow"]` is 0),
    no label changes the place of a button in another row, and the requested size depends only on
    the options (and, for "wrap" without `rows`, on the width given), never on the selection.

    Variants: "row" (one row, labels cut when narrow), "wrap" (rows measured one by one; `rows`
    reserves their height).
    """

    VARIANTS = ("row", "wrap")

    def __init__(self, parent, options, variant="row", value=None, on_change=None, rows=None,
                 on=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("Segmented variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(Segmented, self).__init__(parent, **kw)
        self.variant = variant
        self.on_change = on_change
        self._reserved = max(1, int(rows)) if rows else None
        self._gap = theme.P(theme.SIZE["border"])
        self._values = []
        self._labels = []
        self._buttons = []
        self._tips = []
        self._nat = []            # the width each button asks for with its whole label
        self._pad = []            # that width less the label's own
        self._bh = 1
        self._value = None
        self._disabled = set()
        self._plan = []           # rows of (index, x, width)
        self._shown = []          # the label of each button as drawn
        self._laid_w = -1
        self._asked = (0, 0)
        self.set_options(options, value)
        self.bind("<Configure>", self._on_configure, add="+")

    # ------------------------------------------------------------------ options and value

    def set_options(self, options, value=None):
        """Replace the options: (value, label) pairs or plain strings. The selection is `value`, or
        the one before when it is still offered, else the first."""
        for tip in self._tips:
            tip.destroy()
        for b in self._buttons:
            b.destroy()
        self._values, self._labels, self._buttons, self._tips = [], [], [], []
        for opt in options:
            if isinstance(opt, str):
                val, label = opt, opt
            else:
                val, label = opt[0], str(opt[1])
            b = ttk.Button(self, text=label, style="Seg.TButton", takefocus=0, width=0,
                           command=lambda v=val: self.press(v))
            self._values.append(val)
            self._labels.append(label)
            self._buttons.append(b)
            self._tips.append(Tooltip(b, ""))
        self._nat = [int(b.winfo_reqwidth()) for b in self._buttons]
        self._pad = [n - theme.measure(lab, "body") for n, lab in zip(self._nat, self._labels)]
        if self._buttons:
            self._bh = max(int(b.winfo_reqheight()) for b in self._buttons)
        else:
            self._bh = theme.control_h()
        self._shown = list(self._labels)
        self._disabled &= set(self._values)
        if value is None:
            value = self._value if self._value in self._values else (self._values[0] if self._values else None)
        self._value = None
        self.set(value)
        self._laid_w = -1
        self._ask(1)
        self._layout(self._width())

    @property
    def value(self):
        """The selected value (None: none)."""
        return self._value

    def set(self, value):
        """Select `value` without calling on_change (None: nothing selected)."""
        if value is not None and value not in self._values:
            raise ValueError("Segmented has no option %r" % (value,))
        self._value = value
        for val, b in zip(self._values, self._buttons):
            b.configure(style="SegOn.TButton" if val == value else "Seg.TButton")

    def press(self, value):
        """What a click on the button of `value` does: select it and call `on_change(value)`.
        Nothing when it is selected already or disabled. Returns whether the selection changed."""
        if value not in self._values:
            raise ValueError("Segmented has no option %r" % (value,))
        if value == self._value or value in self._disabled:
            return False
        self.set(value)
        if self.on_change is not None:
            self.on_change(value)
        return True

    def set_enabled(self, value, enabled):
        """Enable or disable one option's button."""
        b = self._buttons[self._values.index(value)]
        if enabled:
            self._disabled.discard(value)
            b.state(["!disabled"])
        else:
            self._disabled.add(value)
            b.state(["disabled"])

    def button(self, value):
        """The button of one option (a test checks where it lies)."""
        return self._buttons[self._values.index(value)]

    # ------------------------------------------------------------------ layout

    def _natural(self):
        return sum(self._nat) + self._gap * max(0, len(self._nat) - 1)

    def _ask(self, n_rows):
        """The requested size: one row of the labels, capped; the rows' height."""
        rows = 1 if self.variant == "row" else (self._reserved or max(1, n_rows))
        size = (max(1, min(self._natural(), theme.P(ASK_MAX))), rows * self._bh + (rows - 1) * self._gap)
        if size != self._asked:
            self._asked = size
            self.configure(width=size[0], height=size[1])

    def _width(self):
        w = self.winfo_width()
        return w if w > 1 else self._asked[0]

    def _on_configure(self, event=None):
        if event is not None and event.widget is not self:
            return
        w = self._width()
        if w != self._laid_w:
            self._layout(w)

    @staticmethod
    def _fit_row(nats, room):
        """The widths of one row's buttons in `room` pixels: their own when they fit, else the
        widest are cut down to one common width so the row's sum is at most `room`."""
        n = len(nats)
        if n == 0 or sum(nats) <= room:
            return list(nats)
        left, k, cap = max(n, room), n, 1
        for nat in sorted(nats):
            share = left // k
            if nat <= share:
                left -= nat
                k -= 1
            else:
                cap = max(1, share)
                break
        return [min(nat, cap) for nat in nats]

    def _rows_for(self, width):
        n = len(self._nat)
        if self.variant == "row" or n == 0:
            return [list(range(n))]
        rows, row, used = [], [], 0
        for i, nat in enumerate(self._nat):
            need = nat if not row else used + self._gap + nat
            if row and need > width:
                rows.append(row)
                row, need = [], nat
            row.append(i)
            used = need
        rows.append(row)
        if self._reserved and len(rows) > self._reserved:
            # more rows than the reserved height holds: the options are spread over the reserved
            # rows and each row is cut to the width, as variant "row" does
            per = int(math.ceil(n / float(self._reserved)))
            rows = [list(range(a, min(n, a + per))) for a in range(0, n, per)]
        return rows

    def _layout(self, width):
        self._laid_w = width
        rows = self._rows_for(width)
        plan = []
        for r, row in enumerate(rows):
            room = width - self._gap * max(0, len(row) - 1)
            widths = self._fit_row([self._nat[i] for i in row], room)
            x, y, line = 0, r * (self._bh + self._gap), []
            for i, w in zip(row, widths):
                label = self._labels[i]
                shown = label if w >= self._nat[i] else ellipsize(label, "body", max(1, w - self._pad[i]))
                b = self._buttons[i]
                if shown != self._shown[i]:
                    self._shown[i] = shown
                    b.configure(text=shown)
                    self._tips[i].set(label if shown != label else "")
                b.place(x=x, y=y, width=w, height=self._bh)
                line.append((i, x, w))
                x += w + self._gap
            plan.append(line)
        self._plan = plan
        self._ask(len(plan))

    def test_state(self):
        """{"variant", "value", "options" (values), "labels" (whole), "natural" (the width each
        button asks for with its whole label), "rows" (labels as drawn, per row), "n_rows", "cut"
        (values whose label is cut), "disabled", "overflow" (pixels a button ends outside the
        control: always 0), "size", "req_size"}."""
        width = self._laid_w if self._laid_w > 0 else self._width()
        over = 0
        for line in self._plan:
            for _i, x, w in line:
                over = max(over, x + w - width)
        height = self.winfo_height()
        if self._plan and height > 1:
            over = max(over, len(self._plan) * self._bh + (len(self._plan) - 1) * self._gap - height)
        return {
            "variant": self.variant,
            "value": self._value,
            "options": list(self._values),
            "labels": list(self._labels),
            "natural": list(self._nat),
            "rows": [[self._shown[i] for i, _x, _w in line] for line in self._plan],
            "n_rows": len(self._plan),
            "cut": [self._values[i] for i in range(len(self._values)) if self._shown[i] != self._labels[i]],
            "disabled": sorted(self._disabled, key=str),
            "overflow": max(0, over),
            "size": (self.winfo_width(), self.winfo_height()),
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
        }
