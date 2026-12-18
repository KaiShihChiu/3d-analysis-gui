"""A one-line label that never asks for its text's width (D-55, W7-ui-layout-stable).

A label that follows the data pushed its neighbours: the Features diagram's title widened the left column from 390 to
570 px, the selection line moved, the status bar's message took the notes' room. `CutLabel` takes the width its
grid or pack gives it (it asks for `chars` characters, 1 by default), shows the text cut to that width (after its
last whole word, or in its middle with `cut="middle"`), and the whole text in a tooltip when it is cut.

`configure(text=...)` takes the whole text; `whole_text` is what it says, `shown_text()` (and Tk's own
`cget("text")`) what fits. `cget` is not overridden: a widget subclass never redefines a tkinter internal (L-9).
"""
from tkinter import ttk
from typing import Any, List

from semlab.ui.widgets.tooltip import Tooltip, ellipsize_middle, ellipsize_words


class CutLabel(ttk.Label):
    """`lines` > 1: the text wraps at the label's width on that many lines, always that many high (empty lines
    under a short text), the last one cut when the text needs more."""

    def __init__(self, master: Any, text: str = "", cut: str = "words", chars: int = 1, lines: int = 1,
                 **kw: Any) -> None:
        kw["width"] = chars
        if lines > 1:
            kw.setdefault("justify", "left")
            kw.setdefault("anchor", "nw")
        super(CutLabel, self).__init__(master, text="\n" * (max(1, lines) - 1), **kw)
        self.whole_text = ""
        self.cut_mode = cut
        self.n_lines = max(1, int(lines))
        self.pad_lines = True       # False: a short text takes only its own lines (a room opened by the user)
        self.keep_room = True       # model._note: an empty text keeps the label's line
        self.bind("<Configure>", self._recut, add="+")
        self.tip = Tooltip(self, lambda e=None: self.whole_text if self.is_cut() else None)
        self.configure(text=text)

    def configure(self, cnf: Any = None, **kw: Any) -> Any:
        if isinstance(cnf, dict) and "text" in cnf:
            cnf = dict(cnf)
            kw["text"] = cnf.pop("text")
        if "text" in kw:
            self.whole_text = str(kw.pop("text"))
            out = super(CutLabel, self).configure(cnf, **kw) if (cnf or kw) else None
            self._recut()
            return out
        return super(CutLabel, self).configure(cnf, **kw)

    config = configure

    def __setitem__(self, key: str, value: Any) -> None:
        self.configure(**{key: value})

    def shown_text(self) -> str:
        """What the label shows (its empty lines under a short text left out)."""
        return str(super(CutLabel, self).cget("text")).rstrip("\n")

    def set_lines(self, n: int, pad: bool = True) -> None:
        """Show the text on `n` lines (padded to them when `pad`)."""
        n = max(1, int(n))
        if (n, pad) != (self.n_lines, self.pad_lines):
            self.n_lines, self.pad_lines = n, pad
            if n > 1:
                super(CutLabel, self).configure(justify="left", anchor="nw")
            self._recut()

    def is_cut(self) -> bool:
        """The label shows less than its whole text."""
        return " ".join(self.shown_text().split()) != " ".join(self.whole_text.split())

    def _font(self) -> Any:
        f = str(super(CutLabel, self).cget("font") or "")
        return f or "TkDefaultFont"

    def _side_padding(self) -> int:
        """The left and right padding of the label's style (Status.TLabel has 12 px each side at 125 %): the text
        has the width less that (E-532 H1: the status message clipped at the end although it counted as whole)."""
        got = self.__dict__.get("_pad_px")
        if got is None:
            got = 0
            try:
                st = str(super(CutLabel, self).cget("style") or "TLabel")
                pad = self.tk.splitlist(ttk.Style(self).lookup(st, "padding"))
                if pad:
                    left = int(float(str(pad[0])))
                    right = int(float(str(pad[2]))) if len(pad) > 2 else left
                    got = left + right
            except Exception:  # noqa: BLE001  no padding told: none
                got = 0
            self._pad_px = got
        return got

    def _recut(self, e: Any = None) -> None:
        text = self.whole_text
        w = self.winfo_width()
        n = self.n_lines
        if w > 1 and text:
            from tkinter import font as tkfont
            try:
                font = tkfont.nametofont(self._font())
            except Exception:  # noqa: BLE001  a font given as a description, not a name
                font = tkfont.Font(font=self._font())
            room = w - 4 - self._side_padding()
            if n > 1:
                text = "\n".join(_wrap(text, room, font, n))
            elif self.cut_mode == "middle":
                text = ellipsize_middle(text.replace("\n", "   "), room, font)
            else:
                text = ellipsize_words(text.replace("\n", "   "), room, font, more=" …")
        elif n == 1:
            text = text.replace("\n", "   ")
        if n > 1 and self.pad_lines:
            text = "\n".join((text.split("\n") + [""] * n)[:n]) if text else "\n" * (n - 1)
        if text != str(super(CutLabel, self).cget("text")):
            super(CutLabel, self).configure(text=text)


def _wrap(text: str, room: int, font: Any, n: int) -> List[str]:
    """`text` on at most `n` lines of `room` pixels, broken after whole words (and at its own line breaks); the
    last line cut after a whole word with " …" when more would follow."""
    out = []           # type: List[str]
    paras = text.split("\n")
    for pi, para in enumerate(paras):
        words = para.split(" ")
        line = ""
        for wi, word in enumerate(words):
            cand = word if not line else line + " " + word
            if not line or font.measure(cand) <= room:
                line = cand
                continue
            out.append(line)
            line = word
            if len(out) == n - 1:
                rest = " ".join(words[wi:])
                tail = paras[pi + 1:]
                whole = rest + ("   " + "   ".join(tail) if tail else "")
                out.append(ellipsize_words(whole, room, font, more=" …"))
                return out
        out.append(line)
        if len(out) >= n:
            if pi < len(paras) - 1:
                out[-1] = ellipsize_words(out[-1] + "   " + "   ".join(paras[pi + 1:]), room, font, more=" …")
            return out[:n]
    return out
