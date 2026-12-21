"""The found lines and gaps of the Lines kind, and the user's say on them (W15-ui-free-counts; the owner: "it seems to be
forced that cols and rows equal the csv's exactly, so the user must draw the ROI again and again").

The ROIs may hold more lines or gaps than the csv has rows or columns: `propose_lines` lays the csv's rigid comb on the best
run of what was found and says per site and axis which found peaks are USED, which the user LEFT OUT and which were found
but are NOT USED (no row of the csv is there). This mixin of `placing.PlacePage` draws them on the image and on both
projections in three looks (used: a solid green line; left out by you: a dashed red-pink one; found but not used: a thin
orange one), a click on one leaves it out or takes it back (`placing_jobs.say_toggled`: the number `AxisReading.q_px` goes
into the say), four buttons shift the comb by whole lines and gaps, and the fit is made again at once, as a job (the
newest wins, Cancel stops it). The say is kept with the csv's ROIs (`Workspace.set_say`), handed to the lines job, and a
recipe carries it. Fewer found than asked: the sentence says it, nothing is placed until "Use anyway", a row without a line
stays "not found" (never a guessed point).
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Tuple

from semlab.ui import placing_jobs as pj
from semlab.ui import theme
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.placeview import FOUND_TICK
from semlab.ui.widgets.tooltip import Tooltip

CLICK_PX = 6.0          # a click this near (screen px) a found line or gap picks it


class FoundMixin(object):
    # ===================================================================================== state
    def _found_init(self) -> None:
        self.say = pj.empty_say()           # the user's say in force: leave_out_y / x (places), shift_y / x (whole lines)
        self.found_pending = None           # type: Optional[tuple]   a fit that placed not every row and column, until Use anyway
        self.found_words = ""               # the sentence of what was used, left out and not used (the site on screen's)
        self.found_items = {"image": [], "y": [], "x": []}      # type: Dict[str, List[Any]]  what is drawn now

    # ===================================================================================== build
    def _build_shift(self, fr: Any) -> None:
        """Four small arrows in the row of "Propose lines" and the check feature (its room): the rows' comb up / down by one
        found line, the columns' left / right by one found gap."""
        P = theme.px
        self.shift_btn = {}
        for key, text, tip in (("y-", "\u2191", "Rows up: move the comb of the csv's rows one found line up the image"),
                               ("y+", "\u2193", "Rows down: move the comb of the csv's rows one found line down the image"),
                               ("x-", "\u2190", "Columns left: move the comb of the csv's columns one found gap to the left"),
                               ("x+", "\u2192", "Columns right: move the comb of the csv's columns one found gap to the right")):
            b = ttk.Button(fr, text=text, width=-1, style="Small.TButton", command=lambda k=key: self.act_shift(k))
            b.pack(side="left", padx=(P(8) if key == "y-" else P(1), 0))
            Tooltip(b, lambda e=None, t=tip: t)
            self.shift_btn[key] = b

    def _build_anyway(self, fr: Any) -> None:
        """"Use anyway" in the row of "Use for other csv...": the room is there (the sentence of what the fit used and left
        out takes the slot of the copy words, three lines, `_lines_note`)."""
        P = theme.px
        self.anyway_btn = ttk.Button(fr, text="Use anyway", width=-4, style="Small.TButton",
                                     command=lambda: self.act_use_anyway(), state="disabled")
        self.anyway_btn.pack(side="left", padx=(P(8), 0))
        Tooltip(self.anyway_btn, lambda e=None: "Fewer lines or gaps were found than the csv has rows or columns: go on "
                                                "with what was found. A row without a line stays 'not found'.")

    # ===================================================================================== what is found, where
    def _found_site(self) -> Optional[Dict[str, Any]]:
        """What the last fit found on the site on screen (None: no fit, another kind, a site not fitted)."""
        if self.structure != "lines" or self.lines_fit is None:
            return None
        return pj.found_of(self.lines_fit, self.site)

    def _found_extent(self) -> Tuple[Tuple[float, float], Tuple[float, float]]:
        """(x range a found line is drawn over, y range a found gap is drawn over): the ROI of its projection, else the
        whole image."""
        w, h = (self.data["size"] if self.data is not None else (0, 0))
        ry, rx = self.roi_y, self.roi_x
        xr = (float(ry[0]), float(ry[2])) if ry is not None else (0.0, float(w))
        yr = (float(rx[1]), float(rx[3])) if rx is not None else (0.0, float(h))
        return xr, yr

    def _found_shown(self) -> None:
        """Draw what the fit found on the site on screen: on the image (a line across its y ROI, a gap down its x ROI) and on
        both projections, by status. Cleared when there is none."""
        f = self._found_site()
        items = {"image": [], "y": [], "x": []}
        if f is not None and self.data is not None:
            xr, yr = self._found_extent()
            for k, (px, st) in enumerate(zip(f["lines"]["px"], f["lines"]["status"])):
                items["image"].append({"axis": "y", "pos": float(px), "lo": xr[0], "hi": xr[1], "status": int(st)})
                items["y"].append((float(px), int(st)))
            for k, (px, st) in enumerate(zip(f["gaps"]["px"], f["gaps"]["status"])):
                items["image"].append({"axis": "x", "pos": float(px), "lo": yr[0], "hi": yr[1], "status": int(st)})
                items["x"].append((float(px), int(st)))
        self.found_items = items
        try:
            self.img.set_found(items["image"])
            self.yprof.set_found(items["y"])
            self.xprof.set_found(items["x"])
            self._found_words(f)
            self.copy_label.configure(text=self._lines_note())
        except tk.TclError:
            return
        self._found_enable()

    def _found_words(self, f: Optional[Dict[str, Any]]) -> str:
        """What the fit made of the found lines and gaps (the site on screen's sentence; one sentence when every site says
        the same) and the runs that fit equally."""
        import re
        fit = self.lines_fit
        if fit is None or f is None:
            self.found_words = ""
            return ""
        def short(s: str) -> str:
            # a list of more than four rows ("1st, 2nd, ... 30th from the top") would not fit its two lines: leave it out
            s = re.sub(r"\s*\((?:[^()]*?(?:st|nd|rd|th)[,\s]+){4,}[^()]*\)", "", s)
            return re.sub(r"\s*\(the program's: [^()]*\)", "", s)

        bodies = []
        for w in f["sites"].values():
            b = short(re.sub(r"^site \d+: ", "", str(w)).strip())
            if b not in bodies:
                bodies.append(b)
        if len(bodies) == 1:
            text = bodies[0]
        else:
            text = "site %s: %s" % (self.site, short(re.sub(r"^site \d+: ", "", str(f["words"])).strip()))
        runs = pj.runs_words(fit)
        self.found_words = (text + (" " + runs if runs else "")).strip()
        return self.found_words

    def _found_enable(self) -> None:
        lines = self.structure == "lines" and self.data is not None
        have = self._found_site() is not None
        busy = "fit" in self.running or "fit_build" in self.running
        for k, b in self.shift_btn.items():
            b.state(["!disabled"] if lines and have else ["disabled"])
        self.anyway_btn.state(["!disabled"] if self.found_pending is not None and not busy else ["disabled"])
        self.lines_check.state(["!disabled"] if lines else ["disabled"])

    # ===================================================================================== clicks
    def _found_near(self, axis: str, u: float, other: Optional[float] = None) -> Optional[int]:
        """The index of the found line (axis 'y') or gap ('x') of the site on screen within a click's reach of the image
        coordinate `u` along its axis (and, with `other`, inside the range it is drawn over; with the full lines off, inside
        the reach of the ticks at the ends of what is on screen of that range); None when none is."""
        f = self._found_site()
        if f is None:
            return None
        part = f["lines" if axis == "y" else "gaps"]
        vm = self.img.view_map(axis)
        zoom = abs(float(vm[0])) if vm is not None and vm[0] else 1.0
        tol = CLICK_PX / max(zoom, 1e-6)
        xr, yr = self._found_extent()
        if other is not None:
            lo, hi = (xr if axis == "y" else yr)
            if not (lo - tol <= other <= hi + tol):
                return None
            if not self.lines_var.get():
                om = self.img.view_map("x" if axis == "y" else "y")
                if om is not None and om[0]:
                    lo, hi = max(lo, float(om[2])), min(hi, float(om[3]))      # what is on screen of the range
                    reach = (theme.px(FOUND_TICK[0]) + CLICK_PX) / abs(float(om[0]))
                    if not (other <= lo + reach or other >= hi - reach):
                        return None
        best, at = tol, None
        for k, px in enumerate(part["px"]):
            dist = abs(float(px) - float(u))
            if dist <= best:
                best, at = dist, k
        return at

    def _found_image_click(self, x: float, y: float) -> bool:
        """A click on the image: the found line or gap nearest it (within a few screen pixels) is left out or taken back."""
        if self.structure != "lines" or self._found_site() is None:
            return False
        ky = self._found_near("y", float(y), float(x))
        kx = self._found_near("x", float(x), float(y))
        f = self._found_site()
        if ky is None and kx is None:
            return False
        if ky is not None and kx is not None:
            dy = abs(f["lines"]["px"][ky] - float(y))
            dx = abs(f["gaps"]["px"][kx] - float(x))
            ky, kx = (ky, None) if dy <= dx else (None, kx)
        return self.act_found_click("y", ky) if ky is not None else self.act_found_click("x", kx)

    def _found_profile_click(self, axis: str, u: float) -> bool:
        """A click on a projection at image pixel `u`: the found line (y projection) or gap (x) at it."""
        if self.structure != "lines" or self._found_site() is None:
            return False
        k = self._found_near(axis, float(u))
        return False if k is None else self.act_found_click(axis, k)

    def act_found_click(self, axis: str, index: int) -> bool:
        """Leave the found line (axis 'y') or gap ('x') number `index` (from the top / left, the site on screen's) out of the
        fit, or take it back when you left it out: its number goes into the say, kept with the ROIs, and the fit is made
        again."""
        f = self._found_site()
        if f is None or axis not in ("y", "x"):
            return False
        part = f["lines" if axis == "y" else "gaps"]
        if not 0 <= int(index) < len(part["px"]):
            return False
        new = pj.say_toggled(self.say, axis, part["q"], part["status"], int(index))
        return self._say_changed(new)

    def act_shift(self, which: str) -> bool:
        """Move the comb by one found line or gap: 'y-' rows up, 'y+' rows down, 'x-' columns left, 'x+' columns right."""
        if which not in ("y-", "y+", "x-", "x+") or self._found_site() is None:
            return False
        return self._say_changed(pj.say_shifted(self.say, which[0], 1 if which[1] == "+" else -1))

    def _say_changed(self, new: Dict[str, Any]) -> bool:
        """The say in force is `new`: kept with the ROIs (a job) and the lines proposed again (a job; the newest wins)."""
        new = pj.clean_say(new)
        if new == pj.clean_say(self.say):
            return False
        self.say = new
        self.found_pending = None
        if self.data is not None and self.did is not None:
            self._submit(pj.say_store_job, self.app.ws, int(self.did), self.ca, dict(new), self.roi_x, self.roi_y,
                         self.data["size"], name="Keeping the lines and gaps you left out", view="say",
                         on_done=self._say_kept, on_error=lambda e, t: self._failed("say", e))
        self._found_shown()
        return self.act_propose_lines(say_change=True)

    def _say_kept(self, r: Dict[str, Any]) -> None:
        if r.get("rois") is not None:
            self.roi_record = r["rois"]
        self._lines_shown()

    def act_use_anyway(self) -> bool:
        """Fewer lines or gaps were found than the csv asks: go on with what was found, the rows without a line stay "not
        found" (no point is guessed)."""
        pend = self.found_pending
        if pend is None:
            return False
        self.found_pending = None
        fit, then, adopt, signs, say_change = pend
        self._lines_adopt(fit, then, adopt, signs, say_change)
        return True

    def found_state(self) -> Dict[str, Any]:
        f = self._found_site()
        it = self.found_items
        return {
            "say": pj.clean_say(self.say), "pending": self.found_pending is not None,
            "words": self.found_words, "note": self.copy_label.whole_text,
            "image": [(d["axis"], d["pos"], d["status"]) for d in it["image"]],
            "y": list(it["y"]), "x": list(it["x"]),
            "n": None if f is None else {"lines": dict((k, f["lines"][k]) for k in (
                "n_found", "n_asked", "n_used", "n_left_out", "n_not_used", "n_no_line", "shift", "runs")),
                                         "gaps": dict((k, f["gaps"][k]) for k in (
                                             "n_found", "n_asked", "n_used", "n_left_out", "n_not_used", "n_no_line",
                                             "shift", "runs"))},
            "status": None if f is None else {"lines": list(f["lines"]["status"]), "gaps": list(f["gaps"]["status"])},
            "q": None if f is None else {"lines": list(f["lines"]["q"]), "gaps": list(f["gaps"]["q"])},
            "buttons": dict((k, not b.instate(["disabled"])) for k, b in self.shift_btn.items()),
            "anyway": not self.anyway_btn.instate(["disabled"]),
            "visible": bool(self.lines_var.get()), "check_enabled": not self.lines_check.instate(["disabled"]),
        }
