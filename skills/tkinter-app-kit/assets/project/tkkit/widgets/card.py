"""A section whose title, busy words or notice are packed into it grows when they appear: a title
holding a count widened a whole column, "Updating..." widened the card and redrew every chart in it,
a notice pushed the content down. A Card gives each of them a place that exists from the start.

    card = Card(parent, "Sources", actions=[("Add...", self.add)])
    ttk.Label(card.body, text="...")            # white without being told (theme.init's options)
    card.set_title("Sources: 1,204 files in 37 folders")     # cut with an ellipsis, never wider
    card.busy("Reading...")                     # placed in the title line: no size changes
    card.idle()
    card.notice("3 files could not be read", "warn", actions=[("Show", self.show)])
    card.clear_notice()

What a card is made of, top to bottom: the title line (`head`: fold mark, title, action buttons),
the progress line (variant "busy"), the notice slot (variant "notice") and `body`. The parts a
variant has are made when the card is made and keep their height for good.

- The title takes the width the title line has left and is cut with an ellipsis (whole text in the
  tooltip). It reserves the width of the title the card was made with (or `title_chars`), so a later
  title of any length asks for nothing.
- The busy words are placed (never packed or gridded) after the title, left of the actions. When
  the line has no room for both, the words take what the title does not need and at least half of
  the line, and the title is cut (with its ellipsis) to the rest. They are cut to the room there is.
- The busy mark never lies over the body unless the caller asks for it: a body may hold a chart,
  and nothing lies over a plot. A card without a title line shows a thin accent line placed in its
  own top padding, above the body, and keeps the words for `busy_text()` and the line's tooltip.
  `busy(..., where="body")` puts the words over the body's top right corner: never for a body that
  holds a chart or a table.
- A notice fills the reserved slot in variant "notice". In the other variants the same strip is
  placed over the top of the body: an overlay, so it still moves nothing.

Variants: "plain" (title line and body), "busy" (also a thin progress line reserved under the
title), "notice" (also a notice slot reserved above the body), "collapsible" (a fold mark; folding
the body is the user's own act and the only thing that changes a card's height).
"""
import math
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.progressslot import bar_height
from tkkit.widgets.tooltip import Tooltip, ellipsize

BUSY_TEXT = "Updating..."
BUSY_WHERE = ("head", "body")
FOLD_OPEN = "▾"
FOLD_SHUT = "▸"
TITLE_CHARS_MAX = 40          # the most a card's first title reserves
LABEL_CHROME = 2              # a ttk label's own border and padding on each side (not scaled)
_NOTICE = {"info": "Info", "ok": "Ok", "warn": "Warn", "error": "Error"}
_probed = {}                  # (interpreter, scale, style) -> requested height of a button


def card_pad():
    """The room inside a card on all four sides, in pixels."""
    return theme.P(theme.SIZE["card_pad"])


def card_gap():
    """The room between two cards, in pixels."""
    return theme.P(theme.SIZE["card_gap"])


def _button_h(widget, style):
    """The height a button of `style` asks for, read once per window and scale."""
    key = (id(widget.tk), theme.scale(), style)
    h = _probed.get(key)
    if h is None:
        if len(_probed) > 200:
            _probed.clear()
        probe = ttk.Button(widget, text="X", style=style, width=0)
        h = _probed[key] = int(probe.winfo_reqheight())
        probe.destroy()
    return h


class Card(ttk.Frame):
    """One section of a view: a white surface with a title line and a body.

    Guarantee: `set_title`, `busy`/`idle` and `notice`/`clear_notice` change neither the card's
    requested size nor the place or size of anything in it or beside it. Only the user's fold
    (variant "collapsible") changes its height. The busy mark stands in the title line or in the
    card's top padding, never over the body, unless `busy(where="body")` asks for it.

    Variants: "plain", "busy" (reserved progress line), "notice" (reserved notice slot),
    "collapsible" (fold mark).
    """

    VARIANTS = ("plain", "busy", "notice", "collapsible")

    def __init__(self, parent, title="", variant="plain", actions=(), notice_lines=1, size=None,
                 title_chars=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("Card variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        kw.setdefault("style", "Card.TFrame")
        kw.setdefault("padding", card_pad())
        super(Card, self).__init__(parent, class_="Card", **kw)
        self.variant = variant
        self.notice_lines = max(1, int(notice_lines))
        self._title = title or ""
        if title_chars is None:
            width = theme.measure(self._title, "bold") if self._title else 0
            title_chars = min(TITLE_CHARS_MAX, int(math.ceil(width / theme.char_w("bold"))) + 1) if width else 1
        self._title_chars = title_chars
        self._size = size
        self._collapsed = False
        self._busy_of = {}            # owner -> the words it asked for, in the order of asking
        self._busy_label = None
        self._busy_line = None        # the thin line of a card without a title line
        self._busy_line_tip = None
        self._busy_where = "head"
        self._busy_bound = False
        self._bar_mode = ""
        self._notice_text = ""
        self._notice_kind = ""
        self.notice_buttons = []      # the buttons of the notice shown now
        self._strip = None
        self.action_buttons = []      # the buttons of the title line
        self.head = None
        self.title_box = None         # the title's room in the title line
        self.title_label = None
        self._title_shown = ""
        self._title_tip = None
        self.actions = None
        self.fold_mark = None
        self.progress_slot = None
        self.notice_slot = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        if self._title or actions or variant == "collapsible":
            self._make_head()
        if variant == "busy":
            self.progress_slot = ttk.Frame(self, style="CardBody.TFrame",
                                           height=bar_height())
            self.progress_slot.grid(row=1, column=0, sticky="ew", pady=(0, theme.S("s")))
            self._bar = ttk.Progressbar(self.progress_slot, mode="determinate", maximum=1.0)
        if variant == "notice":
            self.notice_slot = ttk.Frame(self, style="CardBody.TFrame", height=self._notice_h())
            self.notice_slot.grid(row=2, column=0, sticky="ew", pady=(0, theme.S("s")))
        self.body = ttk.Frame(self, style="CardBody.TFrame")
        self.body.grid(row=3, column=0, sticky="nsew")
        for text, command in actions or ():
            self.add_action(text, command)
        if size is not None:
            self.configure(width=theme.P(size[0]), height=theme.P(size[1]))
            self.grid_propagate(False)

    # ------------------------------------------------------------------ the title line

    def _make_head(self):
        if self.head is not None:
            return
        head = self.head = ttk.Frame(self, style="CardBody.TFrame")
        head.columnconfigure(1, weight=1)
        # as high as an action button from the start: a button added later changes no height
        head.rowconfigure(0, minsize=max(theme.line_h("bold"), _button_h(self, "Small.TButton")))
        if self.variant == "collapsible":
            self.fold_mark = ttk.Label(head, text=FOLD_OPEN, style="CardMuted.TLabel", width=2,
                                       cursor="hand2")
            self.fold_mark.grid(row=0, column=0, sticky="w")
            self.fold_mark.bind("<Button-1>", lambda e=None: self.toggle())
        # the title's room: a frame that asks for the reserved width whatever the title says; the
        # title is a label placed in it and cut to it
        box = self.title_box = ttk.Frame(
            head, style="CardBody.TFrame", height=theme.line_h("bold"),
            width=max(1, int(round(self._title_chars * theme.char_w("bold")))))
        box.grid(row=0, column=1, sticky="ew")
        self.title_label = ttk.Label(box, text="", style="CardTitle.TLabel", font=theme.FONT["bold"],
                                     anchor="w")
        # the label's own border and padding hang outside the room (cut off by it), so the text's
        # area is the room exactly: nothing of a letter or of the ellipsis is clipped
        self.title_label.place(x=-LABEL_CHROME, y=-LABEL_CHROME, relwidth=1.0, relheight=1.0,
                               width=2 * LABEL_CHROME, height=2 * LABEL_CHROME)
        self._title_tip = Tooltip(self.title_label, "")
        if self.variant == "collapsible":
            self.title_label.bind("<Button-1>", lambda e=None: self.toggle())
        self.actions = ttk.Frame(head, style="CardBody.TFrame")
        self.actions.grid(row=0, column=2, sticky="e")
        head.grid(row=0, column=0, sticky="ew", pady=(0, theme.S("s")))
        box.bind("<Configure>", self._on_title_room, add="+")
        self._fit_head()

    def _on_title_room(self, event=None):
        if event is None or event.widget is self.title_box:
            self._fit_head()

    def set_title(self, text):
        """Change the title. It is cut to the room the title line has; the card asks for no more
        width. (A card made without a title line gets one now: decide that when building.)"""
        self._title = text or ""
        if self.head is None:
            if not self._title:
                return
            self._make_head()
        self._fit_head()

    @property
    def title(self):
        """The whole title."""
        return self._title

    def add_action(self, text, command, style="Small.TButton"):
        """A button at the right of the title line; returns it. Add actions when building the card:
        each one takes its width from the title's room."""
        self._make_head()
        b = ttk.Button(self.actions, text=text, style=style, command=command, width=-4, takefocus=0)
        b.pack(side="left", padx=(theme.S("s"), 0))
        self.action_buttons.append(b)
        return b

    # ------------------------------------------------------------------ busy

    def busy(self, text=BUSY_TEXT, who=None, fraction=None, where="head"):
        """Say that something of the card is working. The mark is placed, so nothing changes size.

        `where="head"` (the default): the words stand in the title line. A card without a title
        line shows a thin accent line in its own top padding instead, above the body, and keeps
        the words for `busy_text()` and the line's tooltip: nothing lies over the body, which may
        hold a chart. `where="body"`: the words are placed over the body's top right corner; never
        for a body that holds a chart or a table.

        `who` names the owner when several parts of a card work at once (each ends with
        `idle(who)`); the words shown are the last asked. In variant "busy" the progress line
        shows `fraction` (0..1), or runs to and fro when it is None."""
        if where not in BUSY_WHERE:
            raise ValueError("Card.busy where=%r is not one of %s" % (where, ", ".join(BUSY_WHERE)))
        key = "" if who is None else str(id(who) if not isinstance(who, str) else who)
        self._busy_of.pop(key, None)
        self._busy_of[key] = text
        self._busy_where = where
        if where == "body" and not self._busy_bound:
            self._busy_bound = True
            self.body.bind("<Configure>", self._on_body_room, add="+")
        self._fit_head()
        if self.variant == "busy":
            bar = self._bar
            if fraction is None:
                if self._bar_mode != "indeterminate":
                    bar.configure(mode="indeterminate")
                    bar.start(40)
                    self._bar_mode = "indeterminate"
            else:
                if self._bar_mode == "indeterminate":
                    bar.stop()
                bar.configure(mode="determinate", value=min(1.0, max(0.0, float(fraction))))
                self._bar_mode = "determinate"
            bar.place(x=0, y=0, relwidth=1.0, relheight=1.0)

    def idle(self, who=None):
        """The work ended. With `who`, that owner's only; without, every owner's. When no owner is
        left the words (and the progress line's bar) go; nothing changes size."""
        if who is None:
            self._busy_of.clear()
        else:
            self._busy_of.pop(str(id(who) if not isinstance(who, str) else who), None)
        if not self._busy_of:
            self._hide_mark(self._busy_label)
            self._hide_mark(self._busy_line)
        self._fit_head()
        if self._busy_of:
            return
        if self.variant == "busy" and self._bar_mode:
            if self._bar_mode == "indeterminate":
                self._bar.stop()
            self._bar.configure(mode="determinate", value=0.0)
            self._bar.place_forget()
            self._bar_mode = ""

    def busy_text(self):
        """The busy words ("" when the card is idle)."""
        if not self._busy_of:
            return ""
        return list(self._busy_of.values())[-1]

    def _on_body_room(self, event=None):
        if event is None or event.widget is self.body:
            self._fit_head()

    def _words_label(self):
        if self._busy_label is None:
            self._busy_label = ttk.Label(self, text="", style="CardBusy.TLabel")
        return self._busy_label

    @staticmethod
    def _hide_mark(mark):
        if mark is not None and mark.winfo_manager():
            mark.place_forget()

    def _place_words_over_body(self, words):
        """where="body": the words over the body's top right corner, cut to the body's width."""
        lab = self._words_label()
        room = self.body.winfo_width()
        if room <= 1:
            room = self.body.winfo_reqwidth()
        width = max(1, min(theme.measure(words, "body") + 2 * LABEL_CHROME, room - 2 * theme.S("s")))
        lab.configure(text=ellipsize(words, "body", max(1, width - 2 * LABEL_CHROME)))
        lab.place(in_=self.body, relx=1.0, x=-theme.S("s"), y=theme.S("xs"), rely=0.0,
                  anchor="ne", width=width)
        lab.tk.call("raise", lab._w)

    def _place_line(self, words):
        """A card without a title line: a thin accent line in the card's own top padding, above
        the body and never over it. The words are in its tooltip."""
        line = self._busy_line
        if line is None:
            line = self._busy_line = tk.Frame(self, background=theme.COLOR["accent"], borderwidth=0,
                                              highlightthickness=0)
            self._busy_line_tip = Tooltip(line, "")
        self._busy_line_tip.set(words)
        border = theme.P(theme.SIZE["border"])
        band = card_pad()                               # the padding above whatever stands first
        thick = max(1, min(theme.P(theme.SIZE["busy_line"]), band))
        # bordermode "outside": measured from the card's outer corner, so the line stands in the
        # padding band (the default would start inside the padding, over the first part)
        line.place(in_=self, bordermode="outside", x=border, y=border + (band - thick) // 2,
                   relwidth=1.0, width=-2 * border, height=thick)
        line.tk.call("raise", line._w)

    def _busy_mark(self):
        """The widget that shows the busy state now (the words or the line); None when idle."""
        if not self._busy_of:
            return None
        if self._busy_where == "head" and self.head is None:
            return self._busy_line
        return self._busy_label

    def _overlaps_body(self, mark):
        if mark is None or not mark.winfo_ismapped() or not self.body.winfo_ismapped():
            return False
        ax, ay = mark.winfo_rootx(), mark.winfo_rooty()
        bx, by = self.body.winfo_rootx(), self.body.winfo_rooty()
        w = min(ax + mark.winfo_width(), bx + self.body.winfo_width()) - max(ax, bx)
        h = min(ay + mark.winfo_height(), by + self.body.winfo_height()) - max(ay, by)
        return w > 0 and h > 0

    def _fit_head(self):
        """Cut the title to its room and place the busy words: after the title when the line has
        room for both; else the words take what the title does not need and at least half of the
        line, and the title is cut (with its ellipsis) to what is left. Changes no geometry."""
        words = self.busy_text()
        where = self._busy_where if words else ""
        if where == "body":
            self._hide_mark(self._busy_line)
            self._place_words_over_body(words)
        elif where and self.head is None:
            self._hide_mark(self._busy_label)
            self._place_line(words)
        if self.head is None:
            return
        lab = None
        if where == "head":
            self._hide_mark(self._busy_line)
            lab = self._words_label()
        box = self.title_box
        room = box.winfo_width()
        if room <= 1:
            room = box.winfo_reqwidth()
        gap = theme.S("m")
        title_need = theme.measure(self._title, "bold") if self._title else 0
        title_room, words_w = room, 0
        if lab is not None:
            need = theme.measure(words, "body") + 2 * LABEL_CHROME
            words_w = max(1, min(need, room, max(room // 2, room - title_need - gap)))
            title_room = room - words_w - gap
        if title_need <= title_room:
            shown = self._title
        elif title_room <= 0:
            shown = ""
        else:
            shown = ellipsize(self._title, "bold", title_room)
        if shown != self._title_shown:
            self._title_shown = shown
            self.title_label.configure(text=shown)
        self._title_tip.set(self._title if shown != self._title else "")
        if lab is not None:
            end = theme.measure(shown, "bold") + gap if shown else 0
            lab.configure(text=ellipsize(words, "body", max(1, words_w - 2 * LABEL_CHROME)))
            lab.place(in_=box, x=max(0, min(end, room - words_w)), y=0, relx=0.0, rely=0.5,
                      anchor="w", width=words_w)
            lab.tk.call("raise", lab._w)

    # ------------------------------------------------------------------ notice

    def _notice_h(self):
        inner = max(self.notice_lines * theme.line_h("body"), _button_h(self, "Notice.TButton"))
        return inner + 2 * theme.S("xs")

    def _make_strip(self):
        strip = self._strip = ttk.Frame(self, style="NoticeInfo.TFrame",
                                        padding=(theme.S("m"), theme.S("xs")))
        strip.columnconfigure(0, weight=1)
        strip.rowconfigure(0, weight=1)
        self._strip_text = FixedLabel(strip, 1, lines=self.notice_lines, on="panel")
        self._strip_text.grid(row=0, column=0, sticky="ew")
        self._strip_actions = ttk.Frame(strip, style="NoticeInfo.TFrame")
        self._strip_actions.grid(row=0, column=1, sticky="e")
        return strip

    def notice(self, text, kind="info", actions=()):
        """Show a notice: `kind` is info, ok, warn or error; `actions` are (text, command) buttons
        at its right. In variant "notice" it fills the slot reserved for it; in the others it is
        placed over the top of the body. Either way nothing moves. The text is cut to its room, the
        whole of it in the tooltip."""
        kind = kind if kind in _NOTICE else "info"
        name = _NOTICE[kind]
        strip = self._strip if self._strip is not None else self._make_strip()
        strip.configure(style="Notice%s.TFrame" % name)
        self._strip_actions.configure(style="Notice%s.TFrame" % name)
        self._strip_text.configure(style="Notice%s.TFrame" % name)
        self._strip_text.label.configure(style="Notice%s.TLabel" % name)
        for old in self._strip_actions.winfo_children():
            old.destroy()
        self.notice_buttons = []
        for label, command in actions or ():
            b = ttk.Button(self._strip_actions, text=label, style="Notice.TButton", command=command,
                           width=-4, takefocus=0)
            b.pack(side="left", padx=(theme.S("s"), 0))
            self.notice_buttons.append(b)
        self._notice_text, self._notice_kind = text or "", kind
        self._strip_text.set(self._notice_text)
        if self.notice_slot is not None:
            strip.place(in_=self.notice_slot, x=0, y=0, relwidth=1.0, relheight=1.0)
        else:
            strip.place(in_=self.body, x=0, y=0, relwidth=1.0, height=self._notice_h())
        strip.tk.call("raise", strip._w)
        if self._busy_label is not None and self._busy_of:
            self._busy_label.tk.call("raise", self._busy_label._w)

    def clear_notice(self):
        """Take the notice away. Nothing moves."""
        self._notice_text, self._notice_kind = "", ""
        if self._strip is not None:
            for old in self.notice_buttons:
                old.destroy()
            self._strip.place_forget()
        self.notice_buttons = []

    # ------------------------------------------------------------------ fold

    @property
    def collapsed(self):
        """Whether the body is folded away (variant "collapsible")."""
        return self._collapsed

    def toggle(self):
        """Fold or unfold the body (what a click on the title line does)."""
        if self._collapsed:
            self.expand()
        else:
            self.collapse()

    def collapse(self):
        """Fold the body away: the card keeps its title line. Variant "collapsible" only."""
        if self.variant != "collapsible" or self._collapsed:
            return
        self._collapsed = True
        self.fold_mark.configure(text=FOLD_SHUT)
        self.body.grid_remove()        # tkkit: allow layout-insert - the user's own fold
        self.rowconfigure(3, weight=0)
        if self._size is not None:
            self.configure(height=self.head.winfo_reqheight() + theme.S("s") + 2 * card_pad()
                           + 2 * theme.P(theme.SIZE["border"]))

    def expand(self):
        """Unfold the body: the card is as it was before the fold."""
        if self.variant != "collapsible" or not self._collapsed:
            return
        self._collapsed = False
        self.fold_mark.configure(text=FOLD_OPEN)
        self.body.grid()
        self.rowconfigure(3, weight=1)
        if self._size is not None:
            self.configure(height=theme.P(self._size[1]))

    # ------------------------------------------------------------------ the rest

    def destroy(self):
        """Stops the progress line's animation, then destroys the card."""
        if self.variant == "busy" and self._bar_mode == "indeterminate":
            try:
                self._bar.stop()
            except Exception:  # noqa: BLE001 - the window is going
                pass
        self._bar_mode = ""
        super(Card, self).destroy()

    def _box_of(self, widget):
        """(x, y, width, height) of a placed part in the card's own pixels; None when not mapped."""
        if widget is None or not widget.winfo_ismapped():
            return None
        return (widget.winfo_rootx() - self.winfo_rootx(), widget.winfo_rooty() - self.winfo_rooty(),
                widget.winfo_width(), widget.winfo_height())

    def test_state(self):
        """{"variant", "title" (whole), "title_shown" (as drawn), "title_tooltip" (the whole title
        when it is cut, else None), "busy", "busy_text",
        "busy_shown" (the words as drawn; "" for the line of a card without a title line),
        "busy_where" ("head" | "body" | "" when idle), "busy_over_body" (the busy mark's box
        intersects the body's box), "busy_box" and "notice_box" ((x, y, w, h) in the card's
        pixels, None when not shown), "progress" ("" | "determinate" | "indeterminate"),
        "notice", "notice_kind", "notice_shown" (as drawn), "notice_actions", "collapsed",
        "actions", "size", "req_size"}."""
        mark = self._busy_mark()
        lab = self._busy_label if mark is self._busy_label else None
        return {
            "busy_where": self._busy_where if self._busy_of else "",
            "busy_over_body": self._overlaps_body(mark),
            "variant": self.variant,
            "title": self._title,
            "title_shown": self._title_shown,
            "title_tooltip": self._title_tip.test_state()["text"] if self._title_tip is not None else None,
            "busy": bool(self._busy_of),
            "busy_text": self.busy_text(),
            "busy_shown": str(lab.cget("text")) if lab is not None and self._busy_of else "",
            "progress": self._bar_mode,
            "notice": self._notice_text,
            "notice_kind": self._notice_kind,
            "notice_shown": self._strip_text.shown_text if self._notice_text else "",
            "notice_actions": [str(b.cget("text")) for b in self.notice_buttons],
            "notice_box": self._box_of(self._strip) if self._notice_text else None,
            "busy_box": self._box_of(mark),
            "collapsed": self._collapsed,
            "actions": [str(b.cget("text")) for b in self.action_buttons],
            "size": (self.winfo_width(), self.winfo_height()),
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
        }


def card_of(widget):
    """The card a widget stands in (None: none)."""
    w = getattr(widget, "master", None)
    while w is not None:
        if isinstance(w, Card):
            return w
        w = getattr(w, "master", None)
    return None


def grid_card(card, row, column=0, first_row=False, first_col=True, **kw):
    """Grid a card with the card gap above it (unless `first_row`) and left of it (unless
    `first_col`), so every gap between two cards is the same. Returns the card."""
    g = card_gap()
    kw.setdefault("sticky", "nsew")
    card.grid(row=row, column=column, padx=(0 if first_col else g, 0), pady=(0 if first_row else g, 0), **kw)
    return card
