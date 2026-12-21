"""The found lines and gaps of the Lines kind, and the user's say on them (W15-ui-free-counts; the owner: "it seems to be
forced that cols and rows equal the csv's exactly, so the user must draw the ROI again and again").

The ROIs may hold more lines or gaps than the csv has rows or columns: `propose_lines` lays the csv's rigid comb on the best
run of what was found and says per site and axis which found peaks are USED, which the user LEFT OUT and which were found
but are NOT USED (no row of the csv is there). This mixin of `placing.PlacePage` draws them on the image and on both
projections in three looks (used: a solid green line; left out by you: a dashed red-pink one; found but not used: a thin
orange one; rows or columns the grid placed, not read from the image: a dashed blue one, W15 round 6). Nothing is drawn
over the image unless the Lines control is on. A click on one leaves it out or takes it back (`placing_jobs.say_toggled`),
the arrows shift the comb by whole lines and gaps (relative to each site's own proposal), and the start and count entries
say where the comb starts and how many lines it has (the same on every site). Each change re-lays the comb at once with
`relay_lines` (a thread job, no search); a change of direction searches again. The say is kept with the csv's ROIs (the four
stored keys; start and count only in the page until builder-data stores them) and a recipe carries it.
"""
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Tuple

from semlab.ui import placing_jobs as pj
from semlab.ui import theme
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.placeview import GRID_STATUS
from semlab.ui.widgets.tooltip import Tooltip

CLICK_PX = 6.0          # a click this near (screen px) a found line or gap picks it


class FoundMixin(object):
    # ===================================================================================== state
    def _found_init(self) -> None:
        self.say = pj.empty_say()           # the user's say in force: leave_out_y / x (places), shift_y / x (whole lines)
        self.found_pending = None           # type: Optional[tuple]   a fit that placed not every row and column, until Use anyway
        self.found_words = ""               # the sentence of what was used, left out and not used (the site on screen's)
        self.found_items = {"image": [], "y": [], "x": []}      # type: Dict[str, List[Any]]  what is drawn now
        self.hand_text = {}                 # type: Dict[tuple, str]   what each start / count box shows now
        self.relays = 0                     # comb laid again from the peaks already read (`relay_lines`), counted for the tests
        self.last_relay_s = 0.0             # the last one's seconds, from the press to the picture

    # ===================================================================================== build
    def _build_shift(self, fr: Any) -> None:
        """The comb by hand, in the row of "Propose lines" (its room): per axis two arrows (the comb up / down by one found
        line, left / right by one found gap: instant, `relay_lines`) and the owner's own handle beside them (W15 round 6):
        `start` (the number of the found line or gap the comb's first tooth stands on) and `n` (how many of the csv's rows or
        columns keep a measured line or gap; the others are placed by the grid)."""
        P = theme.px
        self.shift_btn = {}
        self.hand_var, self.hand_sb = {}, {}
        for axis, noun, plural, way, arrows in (
                ("y", "line", "lines", "from the top", (("y-", "\u2191", "up"), ("y+", "\u2193", "down"))),
                ("x", "gap", "gaps", "from the left", (("x-", "\u2190", "left"), ("x+", "\u2192", "right")))):
            csv = "rows" if axis == "y" else "columns"
            grp = ttk.Frame(fr)
            grp.pack(side="left", padx=(P(5) if axis == "y" else P(4), 0))
            for key, text, dirn in arrows:
                b = ttk.Button(grp, text=text, width=-1, style="Small.TButton", command=lambda k=key: self.act_shift(k))
                b.pack(side="left", padx=(0 if key.endswith("-") else P(1), 0))
                Tooltip(b, lambda e=None, c=csv, d=dirn, n=noun: (
                    "%s %s: move the comb of the csv's %s one found %s %s the image, at once (no new search). An arrow is "
                    "relative to each site's own proposal; with fewer %s found than the csv has %s, start is the one that "
                    "holds on every site." % (c.capitalize(), d, c, n, d, "lines" if n == "line" else "gaps", c)))
                self.shift_btn[key] = b
            for key, label, width, tip in (
                    ("start", "start", 2,
                     "Start: the number, %s, of the found %s the first %s of the csv stands on. 1: the first found %s; 3: the "
                     "third; 0: the first found %s is the csv's 2nd %s (the ROI missed the first), -1 its 3rd. It holds on "
                     "every site, an arrow is relative to each site's own proposal: with fewer %s found than the csv has %s "
                     "set the start. Empty: the program's own." % (
                         way, noun, "row" if axis == "y" else "column", noun, noun, "row" if axis == "y" else "column",
                         plural, csv)),
                    ("count", "n", 2,
                     "n: how many of the csv's %s keep a measured %s, counted from the start; the others are placed by the "
                     "grid (the comb's own spacing), drawn dashed blue in the Lines view and said as not measured." % (csv, noun))):
                ttk.Label(grp, text=label, style="Tight.TLabel", font="TkSmallCaptionFont").pack(side="left", padx=(P(3), P(1)))
                var = tk.StringVar(value="")
                # an Entry, not a Spinbox (its arrows cost 14 px each of a row that is full at 1280 x 775): Return, a click out
                # of it, the Up / Down keys and the wheel give the number
                sb = ttk.Entry(grp, width=width, textvariable=var, state="disabled", justify="center")
                sb.pack(side="left")
                sb.bind("<Return>", lambda e=None, a=axis, k=key: self._hand_typed(a, k))
                sb.bind("<FocusOut>", lambda e=None, a=axis, k=key: self._hand_typed(a, k))
                sb.bind("<Up>", lambda e=None, a=axis, k=key: self._hand_step(a, k, 1) or "break")
                sb.bind("<Down>", lambda e=None, a=axis, k=key: self._hand_step(a, k, -1) or "break")
                sb.bind("<MouseWheel>", lambda e, a=axis, k=key: self._hand_step(a, k, 1 if e.delta > 0 else -1) or "break")
                Tooltip(sb, lambda e=None, t=tip: t)
                self.hand_var[(axis, key)], self.hand_sb[(axis, key)] = var, sb

    def _build_anyway(self, fr: Any) -> None:
        """"Use anyway" in the row of "Use for other csv...": the room is there (the sentence of what the fit used and left
        out takes the slot of the copy words, three lines, `_lines_note`)."""
        P = theme.px
        self.anyway_btn = ttk.Button(fr, text="Use anyway", width=-4, style="Small.TButton",
                                     command=lambda: self.act_use_anyway(), state="disabled")
        self.anyway_btn.pack(side="left", padx=(P(8), 0))
        Tooltip(self.anyway_btn, lambda e=None: "A row or column of the csv has no place on the image (it would lie off "
                                                "it): go on with the rows and columns that have one. Rows and columns "
                                                "without a line or gap are placed by the grid, that needs no click.")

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
            # W15 round 6: the rows and columns the comb places by the grid (no line or gap measured there), told from the
            # measured ones by their own look (`GRID_STATUS`)
            for axis, part, rng in (("y", f["lines"], xr), ("x", f["gaps"], yr)):
                for px in part["grid_px"]:
                    if px == px:
                        items["image"].append({"axis": axis, "pos": float(px), "lo": rng[0], "hi": rng[1],
                                               "status": GRID_STATUS})
                        items[axis].append((float(px), GRID_STATUS))
        self.found_items = items
        try:
            self.img.set_found(items["image"])
            self.yprof.set_found(items["y"])
            self.xprof.set_found(items["x"])
            self._found_words(f)
            self.copy_label.configure(text=self._lines_note())
        except tk.TclError:
            return
        self._hand_shown()
        self._found_enable()

    def _hand_shown(self) -> None:
        """The start and the count of both axes as the site on screen's reading stands (the user's, else the program's own)."""
        f = self._found_site()
        for axis, key in (("y", "lines"), ("x", "gaps")):
            for k in ("start", "count"):
                var = self.hand_var[(axis, k)]
                if f is None:
                    text = ""
                elif k == "start":
                    n = pj.hand_start_number(f[key], self.say, axis)
                    text = "" if n is None else str(n)
                else:
                    text = str(pj.hand_count_number(f[key]))
                var.set(text)
                self.hand_text[(axis, k)] = text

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
        for k, sb in self.hand_sb.items():
            sb.state(["!disabled"] if lines and have else ["disabled"])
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
        best, at = tol, None
        for k, px in enumerate(part["px"]):
            dist = abs(float(px) - float(u))
            if dist <= best:
                best, at = dist, k
        return at

    def _found_image_click(self, x: float, y: float) -> bool:
        """A click on the image: the found line or gap nearest it (within a few screen pixels) is left out or taken back, when
        the "Lines" control draws them (W15 round 6: with nothing drawn over the image the image takes no such click; the
        profiles do, they are where the peaks are)."""
        if self.structure != "lines" or self._found_site() is None or not self.lines_var.get():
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

    def _hand_typed(self, axis: str, key: str) -> bool:
        """The start or the count of one axis was typed (or stepped): read its box."""
        text = str(self.hand_var[(axis, key)].get()).strip()
        if text == self.hand_text.get((axis, key)):
            return False                # what the box showed: a click into it and out again is no say
        return self.act_set_start(axis, text) if key == "start" else self.act_set_count(axis, text)

    def _hand_step(self, axis: str, key: str, step: int) -> bool:
        """The Up / Down key or the wheel in a start or count box: one more or less than it shows."""
        if self.hand_sb[(axis, key)].instate(["disabled"]):
            return False
        try:
            now = int(float(str(self.hand_var[(axis, key)].get()).strip() or "0"))
        except ValueError:
            return False
        self.hand_var[(axis, key)].set(str(now + int(step)))
        self._hand_typed(axis, key)
        return False

    def act_set_start(self, axis: str, text: Any) -> bool:
        """The comb's first tooth on found line (axis 'y') or gap ('x') number `text` of the site on screen, counted from
        the top / left (0 or less: the first found one is the csv's 2nd, 3rd ... row or column); empty: the program's own.
        The comb is laid again at once (`relay_lines`)."""
        f = self._found_site()
        if f is None or axis not in ("y", "x"):
            return False
        part = f["lines" if axis == "y" else "gaps"]
        s = str(text if text is not None else "").strip()
        if not s:
            return self._say_changed(pj.say_unstarted(self.say, axis)) or self._hand_shown_back()
        try:
            n = int(float(s))
        except ValueError:
            return self._hand_shown_back()
        lo, hi = -(int(part["n_asked"]) - 1), max(1, int(part["n_found"]))
        if not lo <= n <= hi:
            self.message = "The start of the %s is a number from %d to %d (1: the comb's first tooth on the first one found)." % (
                "rows" if axis == "y" else "columns", lo, hi)
            self._say()
            return self._hand_shown_back()
        if self.message.startswith("The start of the"):
            self.message = ""
            self._say()
        return self._say_changed(pj.say_start(self.say, axis, n, part["q"])) or self._hand_shown_back()

    def act_set_count(self, axis: str, text: Any) -> bool:
        """At most `text` of the csv's rows (axis 'y') or columns ('x') keep a measured line (gap), counted from the start;
        the rest are placed by the grid; empty or all of them: no limit."""
        f = self._found_site()
        if f is None or axis not in ("y", "x"):
            return False
        part = f["lines" if axis == "y" else "gaps"]
        s = str(text if text is not None else "").strip()
        n = None
        if s:
            try:
                n = int(float(s))
            except ValueError:
                return self._hand_shown_back()
            if n < 1:
                return self._hand_shown_back()
        return self._say_changed(pj.say_counted(self.say, axis, n, int(part["n_asked"]))) or self._hand_shown_back()

    def _hand_shown_back(self) -> bool:
        """What was typed changed nothing (or was not a number): the boxes say what is in force again."""
        self._hand_shown()
        return False

    def _say_changed(self, new: Dict[str, Any]) -> bool:
        """The say in force is `new`: the part the workspace keeps goes with the ROIs (a job), and the comb is laid again at
        once from the peaks already read (`relay_lines`, a thread job: 0.05 to 0.25 s on 90 sites), no new search. Lines are
        proposed again (a job; the newest wins) only when there is no fit to lay it on."""
        new = pj.clean_say(new)
        if new == pj.clean_say(self.say):
            return False
        old = self.say
        self.say = new
        self.found_pending = None
        if self.data is not None and self.did is not None and pj.say_stored(new) != pj.say_stored(old):
            self._submit(pj.say_store_job, self.app.ws, int(self.did), self.ca, dict(new), self.roi_x, self.roi_y,
                         self.data["size"], name="Keeping the lines and gaps you left out", view="say",
                         on_done=self._say_kept, on_error=lambda e, t: self._failed("say", e))
        self._found_shown()
        return self.act_relay_lines()

    def act_relay_lines(self) -> bool:
        """Lay the comb again under the say in force on the fit on screen (`relay_lines`); a fit that is not there (or a
        search still running on the sites) is the search again, with the say."""
        fit = self.lines_fit
        if (fit is None or getattr(fit, "basis", None) is None or "fit" in self.running or "fit_build" in self.running
                or self.data is None or self.did is None):
            return self.act_propose_lines(say_change=True)
        signs = self.direction.signs() if self.direction is not None else (None, None)
        self._busy("relay", "Laying the comb again")
        self._t_fit = time.perf_counter()
        self.relays += 1
        self._submit(pj.relay_job, fit, dict(self.say), name="Laying the comb again", view="relay",
                     on_done=lambda f: self._relayed(f, signs), on_error=lambda e, t: self._failed("relay", e))
        return True

    def _relayed(self, fit: Any, signs: Any) -> None:
        self._idle("relay")
        self.last_relay_s = time.perf_counter() - self._t_fit
        self._lines_proposed(fit, None, True, signs, True)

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
            "hand": dict(("%s_%s" % (a, k), self.hand_var[(a, k)].get()) for a, k in self.hand_var),
            "hand_enabled": dict(("%s_%s" % (a, k), not sb.instate(["disabled"])) for (a, k), sb in self.hand_sb.items()),
            "grid": None if f is None else {"lines": list(f["lines"]["grid_px"]), "gaps": list(f["gaps"]["grid_px"])},
            "places": None if f is None else {"lines": int(f["lines"]["places"]), "gaps": int(f["gaps"]["places"])},
            "relays": self.relays, "last_relay_s": self.last_relay_s,
            "image_looks": sorted(set(int(d["status"]) for d in it["image"])),
            "anyway": not self.anyway_btn.instate(["disabled"]),
            "visible": bool(self.lines_var.get()), "check_enabled": not self.lines_check.instate(["disabled"]),
        }
