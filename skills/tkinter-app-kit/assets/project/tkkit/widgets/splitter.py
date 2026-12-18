"""A paned window puts its sash where its panes' contents ask the first time, and moves it by the
panes' weights on every resize: a details pane that fills before the window is laid out takes half
of it, and the place the user dragged the sash to drifts. A Splitter's sash stays where the user
put it.

    split = Splitter(parent, orient="horizontal", name="main", settings=settings, default=(0.3,))
    split.add(list_frame, weight=1)
    split.add(detail_frame, weight=3)
    split.grid(row=0, column=0, sticky="nsew")

The sash places are fractions of the splitter's size: `default` the first time, then what the user
dragged them to. They are applied when the splitter first gets its size and again whenever its size
changes, so the fraction holds through a window resize; and a pane's content growing or shrinking
never moves a sash, because nothing but the fractions is ever read. With `settings` (a dict, or any
object with `get(key)` and `set(key, value)`) and a `name`, the fractions are kept under
"splitters.<name>" and a new Splitter of that name starts where the last one was left.

Variants: "horizontal" (panes side by side), "vertical" (one above the other).
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme

MIN_SIZE_PX = 20          # below this the splitter has not been laid out yet
ASK_SIZE = (240, 160)     # px at 96 dpi: what the splitter asks for itself, whatever its panes hold
                          # (the layout gives it its real size: sticky="nsew" in a cell with weight)


class Splitter(ttk.Panedwindow):
    """A paned window whose sashes are fractions chosen by the user.

    Guarantee: after its first layout every sash stands at its fraction of the splitter's size
    (within a pixel); filling, emptying or replacing a pane's content does not move it; a resize
    keeps the fraction; only a drag or `set_fractions` changes it, and that is remembered. No pane
    gets less than `min_px` (pixels at 96 dpi) while the splitter has the room. The size the
    splitter asks for is fixed (`width=`, `height=`), not the sum of what its panes hold.

    Variants: horizontal; vertical.
    """

    VARIANTS = ("horizontal", "vertical")

    def __init__(self, parent, orient="horizontal", name=None, settings=None, default=(0.3,),
                 min_px=60, **kw):
        # its own asked size is fixed, not the sum of its panes': content never resizes what holds
        # the splitter (and a grid never skips a splitter whose panes are still empty: Tk's grid
        # does not arrange a master whose content asks for one pixel)
        kw.setdefault("width", theme.P(ASK_SIZE[0]))
        kw.setdefault("height", theme.P(ASK_SIZE[1]))
        super(Splitter, self).__init__(parent, orient=orient, **kw)
        self.name = name
        self.settings = settings
        self.default = [float(f) for f in default]
        self.min_px = theme.P(min_px)          # written at 96 dpi, as every length
        self._orient = orient
        self._fractions = None       # set at the first layout: settings, else default
        self._user_moved = False
        self._dragging = False
        self._laid = -1
        self._idle = None
        self._watched = set()
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<ButtonPress-1>", self._press, add="+")
        self.bind("<ButtonRelease-1>", self._release, add="+")

    # ------------------------------------------------------------------ panes

    def add(self, child, weight=1, **kw):
        """Add a pane (as ttk.Panedwindow.add). The sashes are put at their fractions again."""
        super(Splitter, self).add(child, weight=weight, **kw)
        path = str(child)
        if path not in self._watched:
            self._watched.add(path)
            child.bind("<Configure>", self._pane_configured, add="+")
        self._apply_later()

    def _size(self):
        return self.winfo_width() if self._orient == "horizontal" else self.winfo_height()

    def _sashes(self):
        return max(0, len(self.panes()) - 1)

    # ------------------------------------------------------------------ fractions

    def _key(self):
        return "splitters.%s" % self.name if self.name else None

    def _stored(self):
        key, s = self._key(), self.settings
        if key is None or s is None:
            return None
        try:
            value = s.get(key)
        except Exception:  # noqa: BLE001 - a settings object that does not know the key
            return None
        if isinstance(value, (list, tuple)) and value:
            try:
                return [float(f) for f in value]
            except (TypeError, ValueError):
                return None
        return None

    def _store(self):
        key, s = self._key(), self.settings
        if key is None or s is None:
            return
        value = [round(f, 4) for f in self._fractions]
        if hasattr(s, "set"):
            s.set(key, value)
        else:
            s[key] = value

    def _wanted(self):
        """The fractions in force, one per sash (the last default repeats for further sashes)."""
        if self._fractions is None:
            self._fractions = self._stored() or list(self.default)
        n = self._sashes()
        fr = list(self._fractions[:n])
        while len(fr) < n:
            last = fr[-1] if fr else 0.0
            fr.append(last + (1.0 - last) / 2.0)
        return fr

    def fractions(self):
        """The sash places as fractions of the splitter's size: what the user chose (or the
        default), one per sash."""
        return [round(f, 4) for f in self._wanted()]

    def set_fractions(self, fractions):
        """Move the sashes as a drag would: applied now (or at the first layout) and remembered."""
        self._fractions = [min(1.0, max(0.0, float(f))) for f in fractions]
        self._user_moved = True
        self._store()
        self._apply()

    def _targets(self, size):
        """Pixel place of each sash for a size: the fraction, kept `min_px` from the ends and from
        the sash before it when the splitter has that room."""
        n = self._sashes()
        out = []
        low = 0
        for i, f in enumerate(self._wanted()):
            pos = int(round(f * size))
            room = self.min_px if size >= (n + 1) * self.min_px else 0
            pos = max(low + room, min(pos, size - room * (n - i)))
            out.append(pos)
            low = pos
        return out

    def _apply(self):
        self._idle = None
        size = self._size()
        if size < MIN_SIZE_PX or self._sashes() < 1:
            return False
        self._laid = size
        for i, pos in enumerate(self._targets(size)):
            try:
                if int(self.sashpos(i)) != pos:
                    self.sashpos(i, pos)
            except (tk.TclError, ValueError):
                pass
        return True

    def _apply_later(self):
        if self._idle is None:
            try:
                self._idle = self.after_idle(self._apply)
            except tk.TclError:
                self._idle = None

    # ------------------------------------------------------------------ events

    def _on_configure(self, event=None):
        if event is not None and event.widget is not self:
            return
        if self._size() != self._laid:
            self._apply()

    def _pane_configured(self, event=None):
        # a pane changed size though the splitter did not and nobody drags: the sash is put back
        if not self._dragging and self._laid == self._size() and self._idle is None:
            size = self._size()
            if size >= MIN_SIZE_PX and self._sashes() >= 1:
                try:
                    actual = [int(self.sashpos(i)) for i in range(self._sashes())]
                except (tk.TclError, ValueError):
                    return
                if actual != self._targets(size):
                    self._apply_later()

    def _press(self, event=None):
        self._dragging = True

    def _release(self, event=None):
        if not self._dragging:
            return
        self._dragging = False
        self.remember()

    def remember(self):
        """Take the sashes' places now as the user's choice (what the end of a drag does)."""
        size = self._size()
        n = self._sashes()
        if size < MIN_SIZE_PX or n < 1:
            return
        try:
            actual = [int(self.sashpos(i)) for i in range(n)]
        except (tk.TclError, ValueError):
            return
        if actual == self._targets(size):
            return                          # a click that moved nothing
        self._fractions = [pos / float(size) for pos in actual]
        self._user_moved = True
        self._laid = size
        self._store()

    def destroy(self):
        """Cancel the pending idle call, then destroy."""
        if self._idle is not None:
            try:
                self.after_cancel(self._idle)
            except (tk.TclError, ValueError):
                pass
            self._idle = None
        super(Splitter, self).destroy()

    def test_state(self):
        """{"orient", "fractions" (chosen), "sash_px" (where the sashes are), "size", "user_moved",
        "panes"}."""
        n = self._sashes()
        try:
            sash = [int(self.sashpos(i)) for i in range(n)]
        except (tk.TclError, ValueError):
            sash = []
        return {"orient": self._orient, "fractions": self.fractions(), "sash_px": sash,
                "size": self._size(), "user_moved": self._user_moved, "panes": len(self.panes())}
