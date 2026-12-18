"""A text that does not fit is cut by the window at a random pixel, or it widens what holds it.
`ellipsize` cuts it at a measured place with an ellipsis, and `Tooltip` gives the whole text back.

    ellipsize("a long file name.csv", "body", 80)              -> "a long fi…"
    ellipsize("C:/data/2026/run/result.csv", "body", 120, where="middle")   -> "C:/da…result.csv"
    ellipsize("12 rows loaded, 3 skipped as empty", "body", 150, where="words") -> "12 rows loaded … more"
    wrap_lines(text, "body", 200, lines=2)                     -> at most two lines, the last one cut

    Tooltip(widget, "the whole text")          a fixed text
    Tooltip(widget, lambda event: text)        a text for the pointer's place (None: no tip)

A tooltip never takes the focus. In a background window (tkkit.runtime.background: tests,
unattended runs) it makes no window at all; `test_state()` still says what it would show.

Variants: Tooltip with a fixed text; Tooltip with a function of the pointer's place.
"""
import tkinter as tk

from tkkit import theme

ELLIPSIS = "\u2026"
MORE = " \u2026 more"
DELAY_MS = 450


def _measurer(font):
    """A function text -> pixels for a theme font key ("body"), a tkinter Font, or a font name."""
    if isinstance(font, str) and font in theme.FONT_SPEC:
        return lambda s: theme.measure(s, font)
    for key, name in theme.FONT.items():
        if font == name:
            return lambda s, key=key: theme.measure(s, key)
    if hasattr(font, "measure"):
        return font.measure
    from tkinter import font as tkfont
    return tkfont.Font(font=font).measure


def ellipsize(text, font="body", width_px=0, where="end"):
    """`text` cut to fit `width_px` pixels in `font`, with an ellipsis where it was cut: at the
    "end", in the "middle" (a path keeps its start and its file name), or after its last whole word
    that fits with " … more" behind it ("words"). The text itself when it fits or the width is not
    known yet (0). Never returns a text wider than `width_px` unless a single ellipsis already is."""
    text = "" if text is None else str(text)
    if width_px <= 0 or not text:
        return text
    measure = _measurer(font)
    if measure(text) <= width_px:
        return text
    if where == "words":
        words = text.split(" ")
        lo, hi, best = 1, len(words), 0
        while lo <= hi:
            k = (lo + hi) // 2
            if measure(" ".join(words[:k]).rstrip(",;:- ") + MORE) <= width_px:
                best, lo = k, k + 1
            else:
                hi = k - 1
        if best:
            return " ".join(words[:best]).rstrip(",;:- ") + MORE
        where = "end"
    lo, hi = 0, len(text)          # how many characters are kept; a binary search: a few measures
    best = ELLIPSIS
    while lo <= hi:
        keep = (lo + hi) // 2
        if where == "middle":
            head = keep // 3
            tail = keep - head     # the end gets the larger part: a file name says more than a drive
            s = text[:head] + ELLIPSIS + (text[len(text) - tail:] if tail else "")
        else:
            s = text[:keep].rstrip() + ELLIPSIS
        if measure(s) <= width_px:
            best, lo = s, keep + 1
        else:
            hi = keep - 1
    return best


def wrap_lines(text, font="body", width_px=0, lines=1, where="end"):
    """`text` broken at spaces into at most `lines` lines of `width_px` pixels; when it is longer,
    the last line is cut with an ellipsis. Returns the list of lines (one line: `ellipsize`)."""
    text = "" if text is None else str(text)
    if lines <= 1 or width_px <= 0:
        return [ellipsize(text.replace("\n", " "), font, width_px, where)]
    measure = _measurer(font)
    out = []
    paragraphs = text.split("\n")
    for pi, para in enumerate(paragraphs):
        words = para.split(" ")
        first = 0                              # the first word of the line being filled
        while first < len(words):
            if len(out) == lines - 1:          # the last line takes all that is left, and is cut
                out.append(" ".join([" ".join(words[first:])] + paragraphs[pi + 1:]))
                return [ellipsize(s, font, width_px, where) for s in out]
            line, k = words[first], first + 1
            while k < len(words) and measure(line + " " + words[k]) <= width_px:
                line, k = line + " " + words[k], k + 1
            out.append(line)
            first = k
    # every line is cut to the width: a single word wider than the room must not be cut by the
    # window at a random pixel either
    return [ellipsize(s, font, width_px, where) for s in out]


def unbind_one(widget, sequence, funcid):
    """Remove ONE binding made with `widget.bind(sequence, fn, add="+")` and keep the others.
    (`widget.unbind(sequence, funcid)` of Python 3.8 removes every binding of the sequence, so a
    module that lets go of its own binding would silence its neighbours'.) Never raises."""
    try:
        script = str(widget.tk.call("bind", widget._w, sequence))
        kept = [line for line in script.split("\n") if line.strip() and funcid not in line]
        widget.tk.call("bind", widget._w, sequence, "\n".join(kept))
        widget.deletecommand(funcid)
    except Exception:  # noqa: BLE001 - the widget, or its interpreter, is gone
        pass


class Tooltip(object):
    """The whole text of something cut, shown beside the pointer after a short rest.

    `text` is a string, or a function `text_of(event) -> str or None`. Guarantees: it never takes
    the focus, never changes the geometry of its widget, and makes no window in the background.

    Variants: fixed text; text from the pointer's place.
    """

    VARIANTS = ("text", "function")

    def __init__(self, widget, text=""):
        self.widget = widget
        self._text_of = text if callable(text) else None
        self._fixed = None if callable(text) else text
        self.top = None
        self.label = None
        self.text = None            # what is shown, or about to be
        self.shown = False          # the rest passed: the tip is up (or would be, in the background)
        self._after = None
        self._binds = [(seq, widget.bind(seq, fn, add="+")) for seq, fn in (
            ("<Motion>", self._motion), ("<Leave>", self._leave), ("<ButtonPress>", self._leave))]

    def set(self, text):
        """Change a fixed text ("" or None: no tip)."""
        self._fixed = text
        self._text_of = None
        if self.shown or self._after is not None:
            self.hide()

    def text_at(self, event=None):
        """The text the tip has for an event (None: none)."""
        if self._text_of is not None:
            return self._text_of(event)
        return self._fixed or None

    def _motion(self, event=None):
        text = self.text_at(event)
        if text == self.text:
            return
        self.hide()
        self.text = text
        if text:
            x, y = getattr(event, "x_root", 0), getattr(event, "y_root", 0)
            self._after = self.widget.after(DELAY_MS, lambda: self.show(x, y))

    def _leave(self, event=None):
        self.hide()

    def show(self, x=0, y=0, text=None):
        """Show the tip at screen point (x, y) now: `text`, else what the pointer's rest chose, else
        the fixed text. In a background window nothing is made."""
        self._after = None
        if text is not None:
            self.text = text
        elif self.text is None and self._text_of is None:
            self.text = self._fixed or None
        if not self.text:
            return
        try:
            alive = bool(self.widget.winfo_exists())
        except tk.TclError:
            alive = False
        if not alive:                   # the widget went while the tip waited: nothing to show
            self.text = None
            return
        self.shown = True
        from tkkit.runtime import background
        if background.in_background(self.widget):
            return
        if self.top is None:
            top = tk.Toplevel(self.widget)
            top.withdraw()
            top.overrideredirect(True)
            c = theme.COLOR
            self.label = tk.Label(top, text="", background=c["toast"], foreground=c["toast_text"],
                                  padx=theme.S("m"), pady=theme.S("s"), justify="left",
                                  font=theme.FONT["small"], wraplength=theme.P(theme.SIZE["tip_w"]))
            self.label.pack()
            self.top = top
        self.label.configure(text=self.text)
        self.top.geometry("+%d+%d" % (x + theme.P(theme.SIZE["tip_dx"]), y + theme.P(theme.SIZE["tip_dy"])))
        self.top.deiconify()

    def hide(self):
        """Take the tip down and forget the pending one."""
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except (tk.TclError, ValueError):
                pass
            self._after = None
        self.text = None
        self.shown = False
        if self.top is not None:
            try:
                self.top.withdraw()
            except tk.TclError:
                self.top = None

    def destroy(self):
        """Take the tip down and remove its bindings (its own only) from the widget."""
        self.hide()
        for seq, fid in self._binds:
            unbind_one(self.widget, seq, fid)
        self._binds = []
        if self.top is not None:
            try:
                self.top.destroy()
            except tk.TclError:
                pass
            self.top = None

    def test_state(self):
        """{"text": the fixed text or what is up, "shown": the tip is up, "window": a real window
        exists}."""
        return {"text": self.text if self.text is not None else (self._fixed or None),
                "shown": self.shown, "window": self.top is not None}
