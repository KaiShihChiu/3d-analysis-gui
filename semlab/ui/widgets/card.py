"""Card: one section of a tab (decision D-24, ui.md section 2 "Every section of a tab is a card").

A white surface on the window's grey, a one-pixel border in the theme's border colour, CARD_PAD inside
on all four sides, a title line (section-title font at the left, the section's own buttons at the right
of the same line), and CARD_GAP between two cards everywhere (`grid_card` places a card with that
gap).

    card = Card(parent, "Sources", actions=[("Add folder...", self.add)])
    card.body            the frame the section's widgets go into (white)
    card.actions         the frame at the right of the title line (add widgets there, or use add_action)
    card.add_action(text, command, style="Small.TButton") -> the button

Inside a card a widget is white without being told: `theme.apply` puts rules in the option database so
that a ttk Frame, Label, Checkbutton or Radiobutton created anywhere under a Card (whose Tk class is
"Card") takes the card's style (CardBody.TFrame, Card.TLabel, ...). A widget given an explicit grey
style (Muted.TLabel, Error.TLabel, Title.TLabel) keeps it until `paint()` maps it to the card variant;
a card paints itself the first time it is mapped, and a section that builds widgets later calls
`card.paint(widget)` for them. A chart inside a card is already white (semlab.plot.core.BG).
"""
from tkinter import ttk
from typing import Any, Callable, Optional, Sequence, Tuple

from semlab.ui import theme

# the grey-background styles and their white twins (theme.apply defines the twins)
CARD_STYLES = {
    "TFrame": "CardBody.TFrame", "TLabel": "Card.TLabel", "Muted.TLabel": "CardMuted.TLabel",
    "Error.TLabel": "CardError.TLabel", "Title.TLabel": "CardTitle.TLabel", "TCheckbutton": "Card.TCheckbutton",
    "TRadiobutton": "Card.TRadiobutton",
}


BUSY_TEXT = "Updating..."

_PAINT_QUEUE = []     # type: list
_PUMP = {"on": None}  # the card whose timer will paint the next one (None: no timer pending)


def _arm(card: Any) -> None:
    on = _PUMP["on"]
    try:
        alive = on is not None and bool(on.winfo_exists())
    except Exception:  # noqa: BLE001 - its interpreter is gone (a closed window)
        alive = False
    if not alive:
        _PUMP["on"] = card
        card.after(1, _paint_next)


def _paint_next() -> None:
    """Paint the first card waiting since its first map, then ask for the next in a later slice."""
    _PUMP["on"] = None
    while _PAINT_QUEUE:
        card = _PAINT_QUEUE.pop(0)
        try:
            if not card.winfo_exists():
                continue
            card.paint()
        except Exception:  # noqa: BLE001 - a card destroyed meanwhile
            continue
        for nxt in list(_PAINT_QUEUE):
            try:
                _arm(nxt)
                break
            except Exception:  # noqa: BLE001
                _PAINT_QUEUE.remove(nxt)
        return


def card_pad() -> int:
    return theme.px(theme.CARD_PAD)


def card_gap() -> int:
    return theme.px(theme.CARD_GAP)


class Card(ttk.Frame):
    def __init__(self, master: Any, title: str = "", actions: Optional[Sequence[Tuple[str, Callable[[], Any]]]] = None,
                 **kw: Any) -> None:
        kw.setdefault("style", "Card.TFrame")
        kw.setdefault("padding", card_pad())
        super(Card, self).__init__(master, class_="Card", **kw)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.head = ttk.Frame(self, style="CardBody.TFrame")
        # the font as a widget option: theme.apply's option `*Font` would override a style's font
        self.title_label = ttk.Label(self.head, text=title, style="CardTitle.TLabel", font="TkHeadingFont")
        self.title_label.pack(side="left")
        self.actions = ttk.Frame(self.head, style="CardBody.TFrame")
        self.actions.pack(side="right")
        if title or actions:
            self.head.grid(row=0, column=0, sticky="ew", pady=(0, theme.px(theme.CARD_PAD) // 2))
        self.body = ttk.Frame(self, style="CardBody.TFrame")
        self.body.grid(row=1, column=0, sticky="nsew")
        for text, command in actions or ():
            self.add_action(text, command)
        self._painted = False
        self._map_fid = self.bind("<Map>", self._on_map, add="+")

    def set_title(self, text: str) -> None:
        self.title_label.configure(text=text)
        if text:
            self.head.grid(row=0, column=0, sticky="ew", pady=(0, theme.px(theme.CARD_PAD) // 2))

    def set_busy(self, who: Any, on: bool, text: str = BUSY_TEXT) -> None:
        """E-375: the card says in its title line that a chart of it is updating; a chart's own busy mark is
        an amber line at its frame, with words only where its title row has room. `who`: the chart (several
        charts of one card each count)."""
        busy = self.__dict__.setdefault("_busy_of", set())
        (busy.add if on else busy.discard)(str(who))
        lab = self.__dict__.get("busy_label")
        if busy:
            if lab is None:
                lab = self.busy_label = ttk.Label(self.head, text="", style="CardMuted.TLabel")
                self.head.bind("<Configure>", lambda e: self._place_busy(), add="+")
            lab.configure(text=text)
            if not lab.winfo_manager():
                # in the title line only (a card without one does not grow a line: the chart would jump)
                self._place_busy()
        elif lab is not None and lab.winfo_manager():
            lab.place_forget()

    def _place_busy(self) -> None:
        """The busy words are placed, not packed, so the card never changes size for them (W6-ui-after-scope:
        packed after the Features tab's "Die ... 600 points grid 30 rows x 20 cols" title they widened the left
        column by 99 px, and every change of care area or Rows redrew the seven charts twice, 50 to 70 ms of Tk
        each). After what stands at the left of the title line; left of the actions; over the title's end when
        the line has no room."""
        lab = self.__dict__.get("busy_label")
        if lab is None or not self.__dict__.get("_busy_of"):
            return
        head = self.head
        end = 0
        for w in head.pack_slaves():
            if w is not self.actions and w.winfo_ismapped():
                end = max(end, w.winfo_x() + w.winfo_width())
        room_end = head.winfo_width() - self.actions.winfo_reqwidth() - theme.px(4)
        x = min(end + theme.px(10), room_end - lab.winfo_reqwidth())
        lab.place(x=max(0, x), rely=0.5, anchor="w")
        lab.lift()

    def busy_text(self) -> str:
        """What the title line says of a busy chart ("" when none is busy)."""
        lab = self.__dict__.get("busy_label")
        return str(lab.cget("text")) if lab is not None and lab.winfo_manager() else ""

    def add_action(self, text: str, command: Callable[[], Any], style: str = "Small.TButton") -> Any:
        b = ttk.Button(self.actions, text=text, style=style, command=command, width=-4)   # not 11 chars
        b.pack(side="left", padx=(theme.px(4), 0))
        if not self.head.winfo_manager():
            self.head.grid(row=0, column=0, sticky="ew", pady=(0, theme.px(theme.CARD_PAD) // 2))
        return b

    def _on_map(self, event: Any) -> None:
        if event.widget is self and not self._painted:
            self._painted = True
            # one card per Tk slice: the seven cards of Alignment painted in one go held Tk 30 ms on the
            # tab's first show with jobs running (W3-ui-tabs-f probe_gaps)
            _PAINT_QUEUE.append(self)
            _arm(self)
            # needed once: a mapped card would call Python on every tab switch (a GIL wait each while a
            # job runs, W3-ui-tabs-e)
            fid, self._map_fid = self._map_fid, None
            if fid:
                self.after_idle(lambda: self._drop_map(fid))

    def _drop_map(self, fid: str) -> None:
        try:
            script = str(self.bind("<Map>"))
            self.bind("<Map>", "\n".join(line for line in script.split("\n") if fid not in line))
            self.deletecommand(fid)
        except Exception:  # noqa: BLE001 - the card may be gone
            pass

    def paint(self, widget: Any = None) -> None:
        """Give `widget` (default: the whole card) and everything under it the card's white, where a
        grey style was set explicitly. Nested cards keep their own look."""
        stack = [widget if widget is not None else self]
        while stack:
            w = stack.pop()
            if w is not self and isinstance(w, Card):
                continue
            try:
                st = str(w.cget("style"))
            except Exception:  # noqa: BLE001 - a tk widget, or one without a style option
                st = None
            if st:
                twin = CARD_STYLES.get(st)
                if twin:
                    w.configure(style=twin)
            stack.extend(w.winfo_children())


def card_of(widget: Any) -> Optional[Card]:
    """The card a widget stands in (None: none)."""
    w = getattr(widget, "master", None)
    while w is not None:
        if isinstance(w, Card):
            return w
        w = getattr(w, "master", None)
    return None


def chart_busy(chart: Any, on: bool) -> None:
    """A chart's busy state (E-375): the chart's own mark (an amber line at its frame, semlab.plot) and the
    words in its card's title line, which the chart may have no room for (no title, a small chart)."""
    chart.set_busy(on)
    card = card_of(chart)
    if card is not None:
        card.set_busy(chart, on)


def grid_card(card: Card, row: int, column: int = 0, first_row: bool = False, first_col: bool = True,
              **kw: Any) -> Card:
    """Grid a card with CARD_GAP above it (unless first_row) and left of it (unless first_col)."""
    g = card_gap()
    kw.setdefault("sticky", "nsew")
    card.grid(row=row, column=column, padx=(0 if first_col else g, 0), pady=(0 if first_row else g, 0), **kw)
    return card
