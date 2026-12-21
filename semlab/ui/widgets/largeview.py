"""The Large view of the Place page (W15 E, the owner's "the projections are small icons now").

`LargeView(app, page)`: a separate resizable window with the site's image, the y projection beside it and the x
projection under it, each projection `THICK` px thick (at 100 %) with a value axis and its ticks. The image's zoom and pan
move the projections with it (the same hook the page's own projections use). The window draws what the page already holds
(its picture, marks, boxes, profiles, ticks, picks): nothing is computed again. The page tells it when something
changed (`placeview` watchers: `sync` runs once after the burst, on the Tk thread, cheap). Closing it changes nothing
on the page. One at a time: the page keeps `page.large`.

The Toplevel is placed by `app.place_window` (cloaked under test, D-18); this module never lifts, focuses or grabs.
"""
import math
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from semlab.ui import theme

THICK = 240             # the projections' thickness (px at 100 %): at least 240 px
SIZE = (1600, 950)      # the window's first size (px at 100 %), the main window's when smaller


def nice_ticks(lo: float, hi: float, n: int = 5) -> List[float]:
    """About `n` round values between `lo` and `hi` (steps of 1, 2 or 5 times a power of ten)."""
    if not (hi > lo):
        return [lo]
    raw = (hi - lo) / float(max(1, n))
    mag = 10.0 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step) * step
    out = []
    v = first
    while v <= hi + 1e-9 * step:
        out.append(round(v, 10))
        v += step
    return out


def _fmt(v: float, step: float) -> str:
    """A tick's number: whole when the step is, else with the decimals the step needs."""
    if step >= 1:
        return "%d" % int(round(v))
    return "%.*f" % (max(0, 1 - int(math.floor(math.log10(step)))), v)


def large_profile_class() -> Any:
    """A ProfileView with a value axis (ticks and numbers on the values' own scale); made once."""
    from semlab.ui.widgets.placeview import ProfileView

    class LargeProfile(ProfileView):
        def draw(self) -> None:
            ProfileView.draw(self)
            self.axis_ticks_drawn = 0
            try:
                if self._vals is None or self._map() is None:
                    return
                import numpy as np
                w, h = self.winfo_width(), self.winfo_height()
                a, b, lo, hi, _plot = self._map()
                v = np.asarray(self._vals, dtype=np.float64)
                u = self._start + np.arange(len(v), dtype=np.float64)
                keep = (u >= lo - 1) & (u <= hi + 1) & np.isfinite(v)
                if not keep.any() or w < 40 or h < 40:
                    return
                vv = v[keep]
                vmin, vmax = float(vv.min()), float(vv.max())
                rng = (vmax - vmin) or 1.0
                span = (w if self.axis == "y" else h) - 18
                ticks = nice_ticks(vmin, vmax, 5)
                step = (ticks[1] - ticks[0]) if len(ticks) > 1 else 1.0
                font = ("TkDefaultFont", 8)
                for t in ticks:
                    f = (t - vmin) / rng
                    if self.axis == "y":
                        x = 14 + f * span
                        self.create_line(x, h - 12, x, h - 6, fill="#6b7785")
                        self.create_text(x, h - 1, text=_fmt(t, step), anchor="s", fill="#6b7785", font=font)
                    else:
                        y = h - 4 - f * span
                        self.create_line(0, y, 6, y, fill="#6b7785")
                        self.create_text(10, y, text=_fmt(t, step), anchor="w", fill="#6b7785", font=font)
                    self.axis_ticks_drawn += 1
            except tk.TclError:
                return

    return LargeProfile


class LargeView(object):
    def __init__(self, app: Any, page: Any) -> None:
        from semlab.ui.widgets.names import window_size
        from semlab.ui.widgets.placeview import marked_image_class
        self.app = app
        self.page = page
        self.alive_ = True
        self.syncs = 0
        P = theme.px
        size = window_size(app, SIZE[0], SIZE[1])           # before the Toplevel exists (D-18)
        self.top = top = tk.Toplevel(app.root)
        top.title("Large view")
        top.configure(background=theme.COLORS["bg"])
        app.place_window(top, size)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)
        self.img = marked_image_class()(top, width=P(400), height=P(300))
        self.img.grid(row=0, column=0, sticky="nsew", padx=(P(4), 0), pady=(P(4), 0))
        self.img.set_empty_message("Open a site on the Place page")
        LP = large_profile_class()
        self.yprof = LP(top, "y", self.img, thickness=P(THICK))
        self.yprof.grid(row=0, column=1, sticky="ns", padx=(P(2), P(4)), pady=(P(4), 0))
        self.xprof = LP(top, "x", self.img, thickness=P(THICK))
        self.xprof.grid(row=1, column=0, sticky="ew", padx=(P(4), 0), pady=(P(2), P(4)))
        self.note = ttk.Label(top, text="", style="Muted.TLabel", anchor="center", wraplength=P(THICK) - 8)
        self.note.grid(row=1, column=1, sticky="nsew")
        self._shown_image = None        # type: Any
        self._shown_key = None          # type: Any
        for w in (page.img, page.yprof, page.xprof):
            w.watch(self._changed)
        self.sync()

    # ------------------------------------------------------------------------------------ following the page
    def _changed(self) -> None:
        """The page changed something it shows: one sync after the burst (the latest wins)."""
        if self.alive_:
            self.page.tab.debounce("place_large", 1, self.sync)

    def sync(self) -> None:
        if not self.alive_:
            return
        pg = self.page
        try:
            d = pg.data
            if d is None:
                self.img.clear()
                self.yprof.clear_profile()
                self.xprof.clear_profile()
                self.note.configure(text="")
                return
            key = (d["site"], d["carearea"], d["channel"], d["crop"])
            disp = d["display"]
            if disp is not self._shown_image:
                keep = self.img._view if key == self._shown_key else None
                self.img.set_image(disp)
                if keep is not None:
                    self.img._view = keep
                    self.img.redraw()
                self._shown_image, self._shown_key = disp, key
            self.img.set_title(getattr(pg.img, "_title_text", "") or "Site")
            self.img.set_layers(pg.img.layers())
            self.img.set_roi_box(getattr(pg.img, "_roi_box", None))
            self.img.set_boxes(pg.img.boxes())
            self.img.set_found(pg.img.found())
            self.yprof.copy_from(pg.yprof)
            self.xprof.copy_from(pg.xprof)
            self.note.configure(text="")
            self.syncs += 1
            self.top.title("Large view - site %s" % d["site"])
        except tk.TclError:
            self.alive_ = False

    # ------------------------------------------------------------------------------------ window
    def alive(self) -> bool:
        if not self.alive_:
            return False
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        if not self.alive_:
            return
        self.alive_ = False
        for w in (self.page.img, self.page.yprof, self.page.xprof):
            w.unwatch(self._changed)
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        if getattr(self.page, "large", None) is self:
            self.page.large = None

    def page_state(self) -> Dict[str, Any]:
        def prof(v: Any) -> Dict[str, Any]:
            s = v.page_state()
            s["thickness"] = int(v.winfo_width() if v.axis == "y" else v.winfo_height())
            s["axis_ticks"] = int(getattr(v, "axis_ticks_drawn", 0))
            return s
        return {"alive": self.alive(), "syncs": self.syncs, "title": self.top.title(),
                "image": {"size": (int(self.img.winfo_width()), int(self.img.winfo_height())),
                          "layers": [(L.get("name"), len(L["px"])) for L in self.img.layers()],
                          "boxes": len(self.img.boxes()), "has_image": self.img._img is not None},
                "yprof": prof(self.yprof), "xprof": prof(self.xprof),
                "window": (int(self.top.winfo_width()), int(self.top.winfo_height()))}
