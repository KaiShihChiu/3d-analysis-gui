"""Save profile... of the Place page's Refine step (W13-profile-export, D-61). A mixin of `placing.PlacePage`.

One button in the Refine pane's first row (it was there from the start: nothing moves, D-55). It asks for a folder and what to
save (`widgets/profilesave.py`), then a save runs as a chain of jobs, never on the Tk thread beyond one chart's PNG:

1. `profile_save.plan_job` (a thread job): the file names and which exist; one question is asked when some do;
2. for every site, one after the other: `profile_save.save_site_job` (a thread job: the site's image is read alone, its
   profile csv and its rows of `positions_<csv>_<care area>.csv` are written, the image with the markers when asked), then
   the two profile PNGs: each chart is rendered here on the Tk thread, one per turn (`TabBase.draw_turn`,
   `Chart.render_image`, about 20 ms), and its PNG is encoded and written by a thread job (`profile_save.save_png`);
3. the words: how many files, which folder (its name only).

The progress bar and Cancel are the Place page's own. A cancel leaves what was written so far and says so.
"""
import os
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from semlab.ui import profile_save as ps
from semlab.ui import theme
from semlab.ui.images_jobs import channel_label
from semlab.ui.widgets.tooltip import Tooltip


def folder_name(folder: str) -> str:
    """The folder's name only (a full path is never said)."""
    s = str(folder).rstrip("\\/")
    return os.path.basename(s) or s


class SaveMixin(object):
    def _save_init(self) -> None:
        self._save = None               # type: Optional[Dict[str, Any]]    the save running
        self.save_words = ""            # what the last save said
        self.save_dialog = None         # type: Any
        self.save_folder = ""           # the folder of the last save (the dialog starts there)
        self.save_files = []            # type: List[str]    the files the last save wrote

    def _build_save_button(self, r: Any) -> None:
        P = theme.px
        self.save_btn = ttk.Button(r, text="Save profile...", width=-4, command=lambda: self.act_save_profile())
        self.save_btn.pack(side="left", padx=(P(3), 0))
        self.save_btn.state(["disabled"])
        Tooltip(self.save_btn, lambda e=None: (
            "Save the profiles of the site (or of every site) with the point in use and the lines not found: wide PNG "
            "files, the profile numbers as csv and one positions file. Lines between bars, after a refinement."))

    # ===================================================================================== the action
    def _save_ready(self) -> bool:
        return (self.structure == "lines" and self.lines_set is not None and self.did is not None and
                self.ca is not None and self.data is not None)

    def act_save_profile(self, folder: Optional[str] = None, scope: Optional[str] = None, image: Optional[bool] = None,
                         overwrite: Optional[bool] = None) -> bool:
        """"Save profile...": the dialog (no `folder`), or the save itself: `scope` 'site' (the site on screen) or 'all'
        (every site of the lines set), `image` the image with the markers too, `overwrite` the answer to the question about
        files that exist (tests; the default is to ask)."""
        if not self._save_ready():
            self.message = "Save profile: refine the lines first (Lines between bars, Refine)."
            self._say()
            return False
        if self._save is not None or "save_profile" in self.running:
            return False
        sites = sorted(int(s) for s in self.lines_set["sites"])
        if folder is None:
            if self.save_dialog is not None and self.save_dialog.alive():
                return True
            from semlab.ui.widgets.profilesave import ProfileSaveDialog
            self.save_dialog = ProfileSaveDialog(
                self.app, self.csv_name, self.ca or "", self.site, len(sites),
                lambda f, s, i: self.act_save_profile(folder=f, scope=s, image=i), folder=self.save_folder)
            return True
        scope = scope if scope in ("site", "all") else "site"
        if scope == "site":
            if self.site is None or int(self.site) not in sites:
                self.message = "Save profile: site %s has no refined lines." % self.site
                self._say()
                return False
            sites = [int(self.site)]
        self.save_folder = folder
        m0 = self.lines_set
        spec = {
            "did": int(self.did), "csv": self.csv_name, "ca": self.ca or "", "channel": self.channel,
            "channel_label": channel_label(self.channel),
            "crop": int(self.crop or 0), "roi_x": self.roi_x, "roi_y": self.roi_y, "pol_x": self.pol_x, "pol_y": self.pol_y,
            "x_pitch": self.adv["x_pitch"], "smooth_px": self.adv["smooth_px"], "pixel_nm": self.pixel_typed,
            "point": self.point, "chosen": self._point_is_chosen(), "folder": folder, "with_image": bool(image),
            "sites": dict((s, m0["sites"][s]) for s in sites), "args": dict(m0.get("args") or {}),
            "stored": self.stored, "offsets": dict(self.offsets), "level2": self._save_level2(sites)}
        self._save = {"spec": spec, "sites": sites, "i": 0, "charts": [], "written": [], "pngs": 0, "lines": 0,
                      "lost": 0, "overwrite": overwrite, "chart": None, "host": None, "cancelled": False}
        self.save_words = ""
        self._busy("save_profile", "Saving the profiles of %d site%s" % (len(sites), "" if len(sites) == 1 else "s"))
        self._submit(ps.plan_job, folder, self.csv_name, self.ca or "", sites, bool(image), name="Planning the files",
                     view="save_plan", on_done=self._save_planned, on_error=lambda e, t: self._save_failed(e))
        return True

    def _save_level2(self, sites: List[int]) -> Dict[int, Any]:
        """The level-2 pixels of this session's refinement ({site: n x 2}); empty after a reopen. A site with none here takes
        its level-2 points from the store (`ws.refined_points(...).sites[site].level2_px`, NaN stays blank) in the site's
        save job (`profile_save.stored_level2`): the read is a job's, never the Tk thread's (W14-ui-follow-ups B)."""
        import numpy as np
        rr = self.refined_raw
        if rr is None:
            return {}
        return dict((int(r.site), np.asarray(r.level2_px, dtype=np.float64)) for r in rr.sites if int(r.site) in sites)

    def _save_planned(self, plan: Dict[str, Any]) -> None:
        st = self._save
        if st is None:
            return
        st["spec"]["names"] = plan["names"]
        if plan["existing"]:
            n = len(plan["existing"])
            ok = self.app.confirm("Save profile", "%d of the files are in the folder %s already. Replace them?" % (
                n, folder_name(plan["folder"])), answer=st["overwrite"])
            if not ok:
                self._save_end("Not saved: %d file%s already in the folder %s." % (
                    n, "" if n == 1 else "s", folder_name(plan["folder"])), "info")
                return
        self._save_next()

    def _save_next(self) -> None:
        st = self._save
        if st is None:
            return
        if st["i"] >= len(st["sites"]):
            self._save_done()
            return
        site = st["sites"][st["i"]]
        self._submit(ps.save_site_job, self.app.ws, st["spec"], site, st["i"] == 0,
                     name="Saving the profiles of site %d" % site, view="save_profile",
                     on_done=lambda r, s=st: self._save_site_done(s, r), on_error=lambda e, t: self._save_failed(e))

    def _save_site_done(self, st: Dict[str, Any], r: Dict[str, Any]) -> None:
        if st is not self._save:
            return
        st["written"].extend(r["written"])
        st["lines"] += int(r["n_lines"])
        st["lost"] += int(r["n_lost"])
        st["charts"] = list(r["charts"])
        self.tab.debounce("place_save_next", 1, lambda: self._save_draw(st))

    def _save_draw(self, st: Dict[str, Any]) -> None:
        """The site's PNGs, one chart per Tk turn; then the next site."""
        if st is not self._save:
            return
        if not st["charts"]:
            st["i"] += 1
            self._progress(st["i"] / float(max(1, len(st["sites"]))))
            self._save_next()
            return
        c = st["charts"].pop(0)
        self.tab.draw_turn("place_save_png", lambda: self._save_png(st, c))

    def _save_png(self, st: Dict[str, Any], c: Dict[str, Any]) -> None:
        if st is not self._save:
            return
        try:
            if st["chart"] is None:
                from semlab.plot import LineChart
                st["host"] = tk.Frame(self.app.root)        # never managed, never mapped: the chart is drawn into a file
                st["chart"] = LineChart(st["host"], width=ps.PNG_SIZE[0], height=ps.PNG_SIZE[1])
            img = ps.render_profile(st["chart"], c, st["spec"]["point"])        # the render only, on this thread
        except Exception as e:  # noqa: BLE001 - said in the words, nothing else is written
            self._save_failed(e)
            return
        # the PNG encoder (about 200 ms) and the write run in a job; the next chart waits for it, so one image is alive
        self._submit(ps.save_png, img, c["path"], name="Writing %s" % c["name"], view="save_profile",
                     on_done=lambda _p, s=st, n=c["name"]: self._save_png_done(s, n),
                     on_error=lambda e, t: self._save_failed(e))

    def _save_png_done(self, st: Dict[str, Any], name: str) -> None:
        if st is not self._save:
            return
        st["written"].append(name)
        st["pngs"] += 1
        # the next chart (or site) in a Tk pass of its own: Tk paints and runs its timers in between
        self.tab.debounce("place_save_next", 1, lambda: self._save_draw(st))

    # ===================================================================================== the end
    def _save_done(self) -> None:
        st = self._save
        if st is None:
            return
        n = len(st["written"])
        k = len(st["sites"])
        words = "Saved %d files for %d site%s (%d lines, %d not found) in the folder %s." % (
            n, k, "" if k == 1 else "s", st["lines"], st["lost"], folder_name(st["spec"]["folder"]))
        self.save_files = list(st["written"])
        self._save_end(words, "ok")

    def _save_failed(self, exc: Any) -> None:
        st = self._save
        if st is None:
            return
        self.save_files = list(st["written"])
        self._save_end("Not saved: %s" % exc, "error")

    def _save_end(self, words: str, kind: str) -> None:
        st = self._save
        self._save = None
        if st is not None:
            self._save_release(st)
        self._idle("save_profile")
        self.save_words = words
        self.message = words
        self._say()
        self.tab.status(words, kind)

    def _save_release(self, st: Dict[str, Any]) -> None:
        host = st.get("host")
        st["chart"] = None
        st["host"] = None
        if host is not None:
            try:
                host.destroy()
            except tk.TclError:
                pass

    def _save_cancel(self) -> None:
        """Cancel (the page's button): what is written stays, and the words say how far it got."""
        st = self._save
        for v in ("save_plan", "save_profile"):
            self.app.jobs.cancel_key(self.tab.key("place_" + v))
        if st is None:
            return
        self._save = None
        self._save_release(st)
        self.save_files = list(st["written"])
        self.save_words = "Cancelled: %d of %d sites saved (%d files); they stay in the folder %s." % (
            st["i"], len(st["sites"]), len(st["written"]), folder_name(st["spec"]["folder"]))

    def _save_enable(self, lines: bool) -> None:
        busy = self._save is not None or "save_profile" in self.running
        self.save_btn.state(["!disabled"] if (lines and self._save_ready() and not busy) else ["disabled"])

    def save_state(self) -> Dict[str, Any]:
        d = self.save_dialog
        return {"enabled": not self.save_btn.instate(["disabled"]), "running": self._save is not None,
                "words": self.save_words, "files": list(self.save_files), "folder": folder_name(self.save_folder),
                "dialog": d.page_state() if d is not None and d.alive() else None}
