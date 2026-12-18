"""A scrolled column whose scroll bar shows and hides can loop for ever: the bar shows, the column
gets narrower and wraps taller; the bar goes, it gets wider and shorter (about 7,000 Tk callbacks a
minute, and every test behind it hangs). A ScrollFrame's width never depends on its bar.

    column = ScrollFrame(parent, height=400)
    column.grid(row=0, column=0, sticky="nsew")
    Card(column.inner, "Options").pack(fill="x")        # fill `inner` with pack or with grid
    column.watch(card)                                  # a part that opens or folds inside
    column.see(card)

Three faults of a hand-made scrolled column are closed here:

- The scroll bar's grid column is there from the start and for good (its minimum width is the token
  `SIZE["scrollbar"]`; the bar is never removed, only idle when the content fits). The inner
  frame is always as wide as the canvas, so its width, and with it the height its text wraps to,
  cannot depend on whether it needs scrolling. No loop is possible.
- The inner frame's height is never set: it follows what its content asks, so a part that opens
  inside reaches the scroll region. `refit()` runs (once per idle, however many events ask) from the
  inner frame's `<Configure>`, `<Map>` and `<Unmap>` (a canvas unmaps, and does not resize, content
  that shrank to above the scrolled view) and from the `<Configure>` of every widget given to
  `watch()`.
- A grid or pack master whose children are all removed keeps the height it last had. The inner
  frame keeps one 1 px spacer of its own that never folds, so an emptied column goes back to
  (almost) nothing. The spacer joins the manager the content uses: fill `inner` with pack or with
  grid, the same one for good.

Variants: "fits" (the content is shorter than the view: the bar is idle), "scrolls" (taller).
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.tooltip import unbind_one

ASK_W = 160           # the width asked, px at 96 dpi: small, the layout gives the width
ASK_H = 120           # the height asked when none is given, px at 96 dpi
WHEEL_ROWS = 3        # rows scrolled per wheel notch
_GROUND = {"panel": "panel", "bar": "bar"}


class ScrollFrame(ttk.Frame):
    """A column that scrolls when its content is taller than its view.

    Guarantee: the width of `inner` is the same with no content, content that fits and content of
    any height (the bar's room is always reserved), so content can never make a `<Configure>` loop;
    the scroll region follows the content after every change inside it; changing the content moves
    no neighbour of the ScrollFrame.

    Variants: "fits", "scrolls".
    """

    VARIANTS = ("fits", "scrolls")

    def __init__(self, parent, height=None, on=None, **kw):
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(ScrollFrame, self).__init__(parent, **kw)
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, minsize=theme.P(theme.SIZE["scrollbar"]))
        self.rowconfigure(0, weight=1)
        ground = theme.COLOR[_GROUND.get(self._on, "bg")]
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=ground,
                                width=theme.P(ASK_W), height=theme.P(height or ASK_H),
                                yscrollincrement=theme.row_h())
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.yview)
        self.vsb.grid(row=0, column=1, sticky="ns")          # always: its room is never given away
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.inner = ttk.Frame(self.canvas, style=theme.frame_style(self._on))
        self._window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self._spacer = ttk.Frame(self.inner, style=theme.frame_style(self._on), width=1, height=1)
        self._spacer_in = ""          # the manager the spacer was given to ("" until content comes)
        self._pending = None
        self._view_w = -1
        self._configure_count = 0
        self._refits = 0
        self._watched = []            # (widget, binding id)
        self.canvas.bind("<Configure>", self._on_view, add="+")
        self.inner.bind("<Configure>", self._on_inner, add="+")
        # content that shrinks to above the scrolled view is unmapped by the canvas, not resized:
        # no <Configure> comes then, so these two say it
        self.inner.bind("<Unmap>", self._on_inner_shown, add="+")
        self.inner.bind("<Map>", self._on_inner_shown, add="+")
        self.bind_wheel(self.canvas)
        self.bind_wheel(self.inner)

    # ------------------------------------------------------------------ following the content

    def _on_view(self, event=None):
        """The view changed size: the inner frame takes its width, whatever the content."""
        if event is not None and event.widget is not self.canvas:
            return
        width = self.canvas.winfo_width()
        if width > 1 and width != self._view_w:
            self._view_w = width
            self.canvas.itemconfigure(self._window, width=width)
        self.schedule_refit()

    def _on_inner(self, event=None):
        if event is not None and event.widget is not self.inner:
            return
        self._configure_count += 1
        self.schedule_refit()

    def _on_inner_shown(self, event=None):
        if event is None or event.widget is self.inner:
            self.schedule_refit()

    def _on_watched(self, event=None):
        self.schedule_refit()

    def schedule_refit(self):
        """Ask for one `refit()` at the next idle moment, however often it is asked."""
        if self._pending is None:
            self._pending = self.after_idle(self._refit_idle)

    def _refit_idle(self):
        self._pending = None
        self.refit()

    def _keep_spacer(self):
        """Give the 1 px spacer to the manager the caller uses, once content is there: a master
        that always has one slave shrinks when the others go."""
        if self._spacer_in:
            return
        others = [w for w in self.inner.grid_slaves() if w is not self._spacer]
        if others:
            # in the first cell, under whatever the caller put there (it was made first, so it is
            # the lowest of its siblings): it adds no row and no pixel
            self._spacer.grid(row=0, column=0, sticky="nw")
            self._spacer_in = "grid"
        elif [w for w in self.inner.pack_slaves() if w is not self._spacer]:
            self._spacer.pack(side="bottom", anchor="w")
            self._spacer_in = "pack"

    def refit(self):
        """Make the scroll region cover what the content asks now. Changes no size: the view and
        the inner frame's width stay."""
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except (tk.TclError, ValueError):
                pass
            self._pending = None
        self._keep_spacer()
        self._refits += 1
        width = max(1, self.canvas.winfo_width())
        height = max(self.inner.winfo_reqheight(), self.canvas.winfo_height(), 1)
        region = "0 0 %d %d" % (width, height)
        if str(self.canvas.cget("scrollregion")) != region:
            self.canvas.configure(scrollregion=(0, 0, width, height))

    def watch(self, widget):
        """Refit whenever `widget` (a card that opens or folds inside the column, a list that
        fills) changes size. Returns the widget."""
        fid = widget.bind("<Configure>", self._on_watched, add="+")
        self._watched.append((widget, fid))
        return widget

    # ------------------------------------------------------------------ scrolling

    def scrollable(self):
        """Whether the content is taller than the view."""
        return self.inner.winfo_reqheight() > max(1, self.canvas.winfo_height())

    def yview(self, *args):
        """The canvas's yview (what the scroll bar calls). A content that fits does not move."""
        if not args:
            return self.canvas.yview()
        if not self.scrollable():
            self.canvas.yview_moveto(0.0)
            return None
        return self.canvas.yview(*args)

    def _on_wheel(self, event=None):
        if event is None or not self.scrollable():
            return None
        num = getattr(event, "num", None)
        if num in (4, 5):
            steps = -1 if num == 4 else 1
        else:
            delta = getattr(event, "delta", 0) or 0
            steps = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
        self.canvas.yview_scroll(steps * WHEEL_ROWS, "units")
        return "break"

    def bind_wheel(self, widget):
        """Let the mouse wheel over `widget` (a child of the column) scroll the column. Returns
        the widget."""
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            widget.bind(seq, self._on_wheel, add="+")
        return widget

    def see(self, widget):
        """Scroll so that a child of the column is in view (as little as needed)."""
        self.refit()
        total = max(self.inner.winfo_reqheight(), self.canvas.winfo_height(), 1)
        view = self.canvas.winfo_height()
        if total <= view:
            return
        y = widget.winfo_rooty() - self.inner.winfo_rooty()
        top = int(round(self.canvas.yview()[0] * total))
        if y < top:
            self.canvas.yview_moveto(y / float(total))
        elif y + widget.winfo_height() > top + view:
            self.canvas.yview_moveto((y + min(widget.winfo_height(), view) - view) / float(total))

    # ------------------------------------------------------------------ the rest

    def destroy(self):
        """Cancels the pending refit and lets go of the watched widgets, then destroys the column."""
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except (tk.TclError, ValueError):
                pass
            self._pending = None
        for widget, fid in self._watched:
            unbind_one(widget, "<Configure>", fid)       # its own binding only; never raises
        self._watched = []
        super(ScrollFrame, self).destroy()

    def test_state(self):
        """{"variant" ("fits" | "scrolls"), "view_size": (w, h), "inner_size": (w, h),
        "inner_req_height", "scrollable", "bar_mapped" (always True once mapped), "bar_width",
        "region_height" (the scroll region's), "configure_count" (how many <Configure> of the inner
        frame were handled), "refits", "top" (the first visible fraction)}."""
        region = str(self.canvas.cget("scrollregion")).split()
        scrollable = self.scrollable()
        return {"variant": "scrolls" if scrollable else "fits",
                "view_size": (self.canvas.winfo_width(), self.canvas.winfo_height()),
                "inner_size": (self.inner.winfo_width(), self.inner.winfo_height()),
                "inner_req_height": self.inner.winfo_reqheight(),
                "scrollable": scrollable,
                "bar_mapped": bool(self.vsb.winfo_ismapped()),
                "bar_width": self.vsb.winfo_width(),
                "region_height": int(float(region[3])) if len(region) == 4 else 0,
                "configure_count": self._configure_count,
                "refits": self._refits,
                "top": float(self.canvas.yview()[0])}
