"""A sequence of work drawn as one page with forty controls leaves the main object a fifth of the
window, and a bar of steps whose width follows its labels or its states moves everything under it
when a step is done. A StepBar is a row of numbered steps with a connector between two, whose size
is fixed when it is made; a StepPane shows one step's controls at a time in a room that is fixed
too, with one clickable line for every step that is finished.

    bar = StepBar(parent, [("find", "Find the peaks"), ("check", "Check them"), ("place", "Place")],
                  on_step=self.go)
    bar.grid(row=0, column=0, sticky="w")
    bar.set_current("find")
    bar.set_step_state("place", "disabled", "Check the peaks first")      # a reason is required
    bar.set_step_state("find", "done")

    pane = StepPane(parent, [("find", "Find the peaks"), ("check", "Check them")], on_back=self.go)
    ttk.Button(pane.page("find"), text="Find").grid(...)                 # the step's controls
    pane.show("check")                                                   # raised in place
    pane.set_summary("find", "14 peaks found")                           # a finished step: one line

A step is "current" (one at most), "done", "available" (it may be pressed) or "disabled" (it may not,
and says why in its tooltip and in `reason(key)`). A press of an available or a done step calls
`on_step(key)`; the owner decides what a press means and says so with `set_current`: the bar never
moves on its own, so a refused step stays where it was. States are told apart by more than colour:
the current step is bold with a filled circle, a done step shows a check mark, a disabled one a faint
outline.

Keyboard: the bar takes the focus; Left and Right move between the steps that are not disabled
(Home and End to the first and the last), Return or space presses the focused step. The summary
lines of a StepPane are for the mouse; the bar is the way to the same steps by keyboard.

Every step has a cell of the same width: the circle, a gap, the label room, a gap. The connector
is the `step_link` between two cells, so its length is the same between every two steps in every
state, and no label, bold or not, reaches it (the gap after the label room is what keeps the bold
current label, which is the widest, off the connector).

Both widgets ask for their room when they are made. The bar's width and height depend on the number
of steps and the label room (`label_chars`), never on the states or on the labels' text; given less
width than it asks for, the labels are cut with an ellipsis (whole label in the tooltip) and the
circles stay. Given more, the steps stay at the left. The pane asks for `room` and a line for each
step; a page's content never resizes it, and switching steps moves nothing outside the pane.

Variants of StepBar: "labelled" (circle and label), "compact" (circles only; the label is in the
tooltip).
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.slot import Slot
from tkkit.widgets.tooltip import ELLIPSIS, Tooltip, ellipsize

STATES = ("current", "done", "available", "disabled")
ROOM = (320, 200)             # px at 96 dpi: what a StepPane's body asks for itself
CHECK = "✓"
LABELS = {"disabled": "disabled", "done": "done", "current": "current", "available": "available"}


def _options(steps):
    out = []
    for step in steps:
        if isinstance(step, str):
            out.append((step, step))
        else:
            out.append((step[0], str(step[1])))
    if not out:
        raise ValueError("a sequence needs at least one step")
    if len(set(key for key, _label in out)) != len(out):
        raise ValueError("two steps have the same key")
    return out


class StepBar(ttk.Frame):
    """Numbered steps in a row with a connector between them.

    Guarantee: the bar asks for the same width and height, and is drawn at the same place, whatever
    the states of its steps, their reasons and the pressing: `test_state()["req_size"]` never
    changes after `set_steps`; a state changes colours, weights and marks only.

    Variants: "labelled", "compact".
    """

    VARIANTS = ("labelled", "compact")
    STATES = STATES

    def __init__(self, parent, steps, variant="labelled", current=None, on_step=None, label_chars=None,
                 on=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("StepBar variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(StepBar, self).__init__(parent, **kw)
        self.variant = variant
        self.on_step = on_step
        self._label_chars = label_chars
        self._keys, self._labels, self._states, self._reasons = [], [], {}, {}
        self._focus = None
        self._asked = (0, 0)
        self._drawn_w = -1
        self._plan = []                 # per step: (x0 of the circle, x1 of the label's room)
        self._shown = []                # the label of each step as drawn
        self._presses = 0
        self._pad = 2 * theme.P(theme.SIZE["border"])
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, takefocus=1,
                                background=theme.COLOR[self._on if self._on in theme.COLOR else "bg"])
        self.canvas.pack(fill="both", expand=True)
        self.pack_propagate(False)
        self.tooltip = Tooltip(self.canvas, self._tip_at)
        c = self.canvas
        c.bind("<Configure>", self._on_configure, add="+")
        c.bind("<Button-1>", self._click, add="+")
        c.bind("<FocusIn>", lambda e: self._draw(), add="+")
        c.bind("<FocusOut>", lambda e: self._draw(), add="+")
        for seq, step in (("<Left>", -1), ("<Right>", 1), ("<Home>", "first"), ("<End>", "last")):
            c.bind(seq, lambda e, s=step: self.move_focus(s), add="+")
        for seq in ("<Return>", "<KP_Enter>", "<space>"):
            c.bind(seq, lambda e: self.press_focused(), add="+")
        self.set_steps(steps, current)

    # ------------------------------------------------------------------ the steps

    def set_steps(self, steps, current=None):
        """Other steps (a sequence changes length seldom: the bar's size is asked again). The
        first is current unless `current` names another; the rest are available."""
        options = _options(steps)
        self._keys = [k for k, _ in options]
        self._labels = [l for _, l in options]
        self._states = dict((k, "available") for k in self._keys)
        self._reasons = {}
        first = current if current is not None else self._keys[0]
        if first not in self._states:
            raise ValueError("StepBar has no step %r" % (first,))
        self._states[first] = "current"
        self._focus = self._keys.index(first)
        self._measure()
        self._drawn_w = -1
        self._draw()

    @property
    def step_keys(self):
        """The steps' keys, in order."""
        return list(self._keys)

    @property
    def current(self):
        """The key of the current step, or None."""
        for key in self._keys:
            if self._states[key] == "current":
                return key
        return None

    def step_state(self, key):
        """"current", "done", "available" or "disabled"."""
        self._index(key)
        return self._states[key]

    def reason(self, key):
        """Why a step is disabled ("" for the others)."""
        self._index(key)
        return self._reasons.get(key, "")

    def states(self):
        """{key: state} for every step, in order."""
        return dict((k, self._states[k]) for k in self._keys)

    def label(self, key):
        """The whole label of a step."""
        return self._labels[self._index(key)]

    def set_current(self, key):
        """Make `key` the current step; the step that was current becomes available (say it is done
        with `set_step_state(key, "done")`). A disabled step can not be made current: it raises
        ValueError, its reason is in `reason(key)`."""
        if self.step_state(key) == "disabled":
            raise ValueError("step %r is disabled: %s" % (key, self.reason(key)))
        self.set_step_state(key, "current")

    def set_step_state(self, key, state, reason=""):
        """One step's state. "disabled" needs its `reason` (a sentence for the person: what to do
        first); the others drop any reason. Making a step "current" makes the one that was current
        "available". No callback is called."""
        i = self._index(key)
        if state not in STATES:
            raise ValueError("a step's state is one of %s, not %r" % (", ".join(STATES), state))
        if state == "disabled" and not str(reason).strip():
            raise ValueError("a disabled step needs its reason: say what to do first")
        if state == "current":
            for k in self._keys:
                if self._states[k] == "current":
                    self._states[k] = "available"
            self._focus = i
        self._states[key] = state
        if state == "disabled":
            self._reasons[key] = str(reason)
        else:
            self._reasons.pop(key, None)
        self._draw()

    def set_states(self, states, reasons=None):
        """Several steps at once: {key: state}; `reasons` {key: text} for the disabled ones."""
        reasons = reasons or {}
        for key, state in states.items():
            self.set_step_state(key, state, reasons.get(key, ""))

    def _index(self, key):
        if key not in self._states:
            self._missing(key)
        return self._keys.index(key)

    @staticmethod
    def _missing(key):
        raise KeyError("StepBar has no step %r" % (key,))

    # ------------------------------------------------------------------ pressing

    def press(self, key):
        """What a click on a step does: call `on_step(key)` for a step that is available or done.
        Nothing for the current step (already there) or a disabled one. Returns whether it called."""
        i = self._index(key)
        self._focus = i
        if self._states[key] in ("current", "disabled"):
            self._draw()
            return False
        self._presses += 1
        self._draw()
        if self.on_step is not None:
            self.on_step(key)
        return True

    def press_focused(self):
        """Return or space on the focused step."""
        if self._focus is None:
            return False
        return self.press(self._keys[self._focus])

    def move_focus(self, step):
        """Left (-1) or Right (+1) to the next step that is not disabled; "first" or "last". Returns
        the key now focused."""
        n = len(self._keys)
        order = list(range(n))
        usable = [i for i in order if self._states[self._keys[i]] != "disabled"]
        if not usable:
            return None
        if step == "first":
            target = usable[0]
        elif step == "last":
            target = usable[-1]
        else:
            here = self._focus if self._focus is not None else usable[0]
            ahead = [i for i in usable if (i > here if step > 0 else i < here)]
            target = (ahead[0] if step > 0 else ahead[-1]) if ahead else here
        self._focus = target
        self._draw()
        return self._keys[target]

    @property
    def focused(self):
        """The key of the step the keyboard is on (a Return presses it)."""
        return None if self._focus is None else self._keys[self._focus]

    def _click(self, event):
        self.canvas.focus_set()
        i = self._step_at(event.x)
        if i is not None:
            self.press(self._keys[i])

    # ------------------------------------------------------------------ room and drawing

    def _measure(self):
        t = theme
        self._dot = t.P(t.SIZE["step_dot"])
        self._link = t.P(t.SIZE["step_link"])
        self._gap = t.S("m")
        chars = self._label_chars if self._label_chars is not None else t.SIZE["step_label_chars"]
        longest = max(t.measure(label, "bold") for label in self._labels)
        self._label_w = 0 if self.variant == "compact" else min(longest, int(round(chars * t.char_w("bold"))))
        n = len(self._keys)
        self._cell = self._dot + ((2 * self._gap + self._label_w) if self.variant == "labelled" else 0)
        width = 2 * self._pad + n * self._cell + (n - 1) * self._link
        height = 2 * self._pad + max(self._dot, t.line_h("bold"))
        self._asked = (width, height)
        self.configure(width=width, height=height)
        self.canvas.configure(width=width, height=height)

    def _on_configure(self, event=None):
        if event is not None and event.widget is not self.canvas:
            return
        if self.canvas.winfo_width() != self._drawn_w:
            self._draw()

    def _label_room(self, width):
        """The label room of each step in `width` pixels: its own, or less when the bar is given less."""
        if self.variant == "compact":
            return 0
        n = len(self._keys)
        fixed = 2 * self._pad + n * (self._dot + 2 * self._gap) + (n - 1) * self._link
        return max(0, min(self._label_w, (width - fixed) // n))

    def _draw(self):
        c = self.canvas
        t = theme
        width = c.winfo_width()
        if width <= 1:
            width = self._asked[0]
        self._drawn_w = c.winfo_width()
        height = self._asked[1]
        room = self._label_room(width)
        col = t.COLOR
        ground = col[self._on if self._on in col else "bg"]
        c.configure(background=ground)
        c.delete("all")
        cell = self._dot + ((2 * self._gap + room) if self.variant == "labelled" else 0)
        cy = height / 2.0
        r = self._dot / 2.0
        line_w = 2 * t.P(t.SIZE["border"])
        self._plan, self._shown = [], []
        has_focus = self.canvas.focus_get() is self.canvas
        for i, key in enumerate(self._keys):
            x0 = self._pad + i * (cell + self._link)
            state = self._states[key]
            if i:                       # the connector from the step before to this one
                before = self._states[self._keys[i - 1]]
                c.create_line(x0 - self._link, cy, x0, cy, width=line_w,
                              fill=col["ok"] if before == "done" else col["border"])
            if state == "current":
                fill, outline, ink = col["accent"], col["accent"], col["accent_text"]
            elif state == "done":
                fill, outline, ink = col["ok"], col["ok"], col["accent_text"]
            elif state == "available":
                fill, outline, ink = ground, col["accent"], col["accent"]
            else:
                # a disabled step: the circle is a plain outline, the number is disabled text
                fill, outline, ink = ground, col["border"], col["faint"]
            c.create_oval(x0, cy - r, x0 + self._dot, cy + r, fill=fill, outline=outline, width=line_w)
            c.create_text(x0 + r, cy, text=CHECK if state == "done" else str(i + 1), fill=ink,
                          font=t.FONT["bold"])
            shown = ""
            if self.variant == "labelled":
                label = self._labels[i]
                shown = label if theme.measure(label, "bold") <= room else (
                    ellipsize(label, "bold", room) if room > theme.measure(ELLIPSIS, "bold") else "")
                c.create_text(x0 + self._dot + self._gap, cy, text=shown, anchor="w",
                              fill=col["muted"] if state == "disabled" else col["text"],
                              font=t.FONT["bold" if state == "current" else "body"])
            self._shown.append(shown)
            self._plan.append((x0, x0 + cell))
            if has_focus and self._focus == i:
                ring = self._pad // 2
                c.create_rectangle(x0 - ring, cy - r - ring, x0 + cell + ring, cy + r + ring,
                                   outline=col["accent"], dash=(2, 2))

    def _step_at(self, x):
        for i, (x0, x1) in enumerate(self._plan):
            if x0 <= x < x1:
                return i
        return None

    def _tip_at(self, event):
        return None if event is None else self.tip_at(event.x)

    def tip_at(self, x):
        """The tooltip text at pixel x of the bar (None: none): a disabled step's reason, or the
        whole label of a step that is cut or has none."""
        i = self._step_at(x)
        if i is None:
            return None
        key, label = self._keys[i], self._labels[i]
        head = "%d. %s" % (i + 1, label)
        if self._states[key] == "disabled":
            return "%s: %s" % (head, self._reasons[key])
        if self.variant == "compact" or self._shown[i] != label:
            return head
        return None

    def step_box(self, key):
        """(x0, x1) of a step's circle and label room, in the bar's pixels."""
        return self._plan[self._index(key)]

    # ------------------------------------------------------------------ for tests

    def destroy(self):
        """Take the tooltip down, then destroy the widget."""
        try:
            self.tooltip.destroy()
        except Exception:  # noqa: BLE001
            pass
        super(StepBar, self).destroy()

    def test_state(self):
        """{"variant", "keys", "labels" (whole), "states", "reasons" ({key: why} of the disabled),
        "current", "focused", "shown" (the label of each step as drawn), "cut" (keys whose label is
        cut), "presses", "size" (as laid out), "req_size" (as asked: never changes with the states)}."""
        return {
            "variant": self.variant,
            "keys": list(self._keys),
            "labels": list(self._labels),
            "states": self.states(),
            "reasons": dict(self._reasons),
            "current": self.current,
            "focused": self.focused,
            "shown": list(self._shown),
            "cut": [k for k, shown, label in zip(self._keys, self._shown, self._labels)
                    if self.variant == "labelled" and shown != label],
            "presses": self._presses,
            "size": (self.winfo_width(), self.winfo_height()),
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
        }


class StepPane(ttk.Frame):
    """One step's controls at a time in a fixed room, and one line for each finished step.

    From the top: a line for each step (empty until `set_summary`; a finished step's line says what
    it made and a click on it goes back to that step), the heading of the step shown, and the stack
    of pages, all of one size. `page(key)` is the frame to put a step's controls in; `show(key)`
    raises it. Nothing is gridded or removed: the pane is the same size and its parts are in the
    same places for every step, with any summary and any page content.

    Guarantee: `show`, `set_summary` and `clear_summary` change the box of nothing in the pane, and
    nothing outside it moves (the pane asks the same size for ever).
    """

    VARIANTS = ("stack",)

    def __init__(self, parent, steps, room=ROOM, on_back=None, summary_chars=None, on=None, **kw):
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(StepPane, self).__init__(parent, **kw)
        options = _options(steps)
        self.step_keys = [k for k, _ in options]
        self.labels = dict(options)
        self.on_back = on_back
        self._summary = dict((k, ("", "info")) for k in self.step_keys)
        self._clicks = 0
        self.columnconfigure(0, weight=1)
        self.slots = []
        for i, key in enumerate(self.step_keys):
            slot = Slot(self, lines=1, width_chars=summary_chars, on=self._on)
            slot.grid(row=i, column=0, sticky="ew")
            for widget in (slot, slot.label):
                widget.bind("<Button-1>", lambda e, k=key: self.go_back(k), add="+")
            self.slots.append(slot)
        n = len(self.step_keys)
        self.heading = FixedLabel(self, 1, font="bold", on=self._on)
        self.heading.grid(row=n, column=0, sticky="ew", pady=(theme.S("m"), theme.S("s")))
        self.stack = ttk.Frame(self, width=theme.P(room[0]), height=theme.P(room[1]),
                               style=theme.frame_style(self._on))
        self.stack.grid(row=n + 1, column=0, sticky="nsew")
        self.stack.grid_propagate(False)
        self.rowconfigure(n + 1, weight=1)
        self._pages = {}
        for key in self.step_keys:
            page = ttk.Frame(self.stack, style=theme.frame_style(self._on))
            page.place(x=0, y=0, relwidth=1.0, relheight=1.0)       # all over one area, for good
            self._pages[key] = page
        self._current = self.step_keys[0]
        self.show(self.step_keys[0])

    def page(self, key):
        """The frame of one step: build its controls in it."""
        return self._pages[key]

    @property
    def current(self):
        """The key of the step shown."""
        return self._current

    def show(self, key):
        """Raise a step's page and say its name in the heading. Nothing is mapped or unmapped."""
        if key not in self._pages:
            raise KeyError("StepPane has no step %r" % (key,))
        self._current = key
        page = self._pages[key]
        page.tk.call("raise", page._w)
        self.heading.set("%d. %s" % (self.step_keys.index(key) + 1, self.labels[key]))

    def set_summary(self, key, text, kind="ok"):
        """What a finished step made, in its line ("" takes it away). A click on the line goes back."""
        if key not in self._summary:
            raise KeyError("StepPane has no step %r" % (key,))
        text = str(text or "")
        self._summary[key] = (text, kind)
        i = self.step_keys.index(key)
        slot = self.slots[i]
        if text:
            slot.show("%s %d. %s: %s" % (CHECK if kind == "ok" else "!", i + 1, self.labels[key], text),
                      kind if kind in theme.KINDS else "info")
        else:
            slot.clear()
        cursor = "hand2" if text else ""
        slot.configure(cursor=cursor)
        slot.label.configure(cursor=cursor)

    def clear_summary(self, key):
        """Take a step's line away (the step is not finished any more)."""
        self.set_summary(key, "")

    def go_back(self, key):
        """What a click on a step's line does: `on_back(key)`, for a line that says something.
        Returns whether it called."""
        if not self._summary[key][0]:
            return False
        self._clicks += 1
        if self.on_back is not None:
            self.on_back(key)
        return True

    def probe_widgets(self):
        """pane, heading, stack, "line:<key>" per step, "page:<key>" per step."""
        out = {"pane": self, "heading": self.heading, "stack": self.stack}
        for key, slot in zip(self.step_keys, self.slots):
            out["line:%s" % (key,)] = slot
        for key in self.step_keys:
            out["page:%s" % (key,)] = self._pages[key]
        return out

    def test_state(self):
        """{"keys", "current", "heading", "summaries" ({key: whole text} of the finished steps),
        "lines" (the text of each line as drawn), "clicks", "req_size", "stack_size"}."""
        return {
            "keys": list(self.step_keys),
            "current": self._current,
            "heading": self.heading.text,
            "summaries": dict((k, v[0]) for k, v in self._summary.items() if v[0]),
            "lines": [slot.test_state()["shown_text"] for slot in self.slots],
            "clicks": self._clicks,
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
            "stack_size": (self.stack.winfo_width(), self.stack.winfo_height()),
        }
