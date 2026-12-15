"""The line under the context bar that says what of the TEM dataset at hand found no SEM wafer (W5-ui-wafer-by;
contracts 1.8, "TEM finds its wafers through `Workspace.tem_for`"; ui.md 2, D-41, D-42, D-46).

`tem_for` leaves out every TEM die it cannot place and lists it in `attrs["unmatched"]` with why. That is said
once, here, in the owner's words, never as "0 dies with TEM": a lot and wafer that several csv hold gets what to
do ("assign it to a csv, or set the collection to Lot + Wafer id"), with the two actions as buttons beside the
text. The line is gridded only while it has something to say (the 1280x775 window is short).

    unmatched_words(tem_name, unmatched, n_matched, collection) -> {"text", "several", "n_dies"} or None
    TemLine(master, on_assign, on_wafer_by).show(words) / .clear()
"""
import re
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme

_SEVERAL = re.compile(r"^(?:lot (?P<lot>.*?) )?wafer (?P<wafer>.*?) is in (?P<n>\d+) csv: (?P<names>.*)$")
_NOT_HERE = "no csv has this wafer"
# a TEM die of a csv this SEM data does not hold (TEM of every csv, one csv or a collection at hand): normal
_OTHER_CSV = re.compile(r"^TEM names the csv '(?P<ds>.*)'(?: and no member has that name|, not .*)$")


def _plain(why: str) -> bool:
    """The die's wafer is simply not in this SEM data (said only when nothing matched)."""
    return (why == _NOT_HERE or why.startswith(_NOT_HERE + " (")) or bool(_OTHER_CSV.match(why))


def unmatched_words(tem_name: str, unmatched: Sequence[Sequence[Any]], n_matched: int,
                    collection: bool) -> Optional[Dict[str, Any]]:
    """What the line says of `tem_for`'s unmatched list (dataset, lot, wafer, x, y, why), or None when nothing
    needs saying. A TEM wafer that is simply not in this SEM data is said only when no die matched at all (a TEM
    dataset of every csv is normal on one csv)."""
    if not unmatched:
        return None
    by_why = {}            # type: Dict[str, List[Sequence[Any]]]
    for u in unmatched:
        by_why.setdefault(str(u[5]), []).append(u)
    several = []
    for why, rows in by_why.items():
        m = _SEVERAL.match(why)
        if m:
            several.append((m.group("lot") or "", m.group("wafer"), int(m.group("n")), m.group("names"), len(rows)))
    other = [(why, rows) for why, rows in by_why.items() if not _SEVERAL.match(why)]
    plain = [w for w, _ in other if _plain(w)]
    if not several and len(plain) == len(other) and n_matched > 0:
        return None
    named = sorted(set(m.group("ds") for m in (_OTHER_CSV.match(w) for w in plain) if m))
    n_dies = len(set((str(u[0]), str(u[1]), str(u[2]), int(u[3]), int(u[4])) for u in unmatched))
    parts = []
    if several:
        lot, wafer, n, names, _k = several[0]
        what = ("lot %s, wafer %s" % (lot, wafer)) if lot else "wafer %s" % wafer
        text = "TEM %s names %s, which is in %d csv (%s): assign it to a csv%s" % (
            tem_name, what, n, names, ", or set the collection to Lot + Wafer id" if collection else "")
        if len(several) > 1:
            text += " (and %d more wafer%s held by several csv)" % (len(several) - 1, "s" if len(several) > 2 else "")
        parts.append(text)
    elif named and len(plain) == len(other):
        parts.append("TEM %s: no die is in this SEM data; it names the csv %s" % (
            tem_name, ", ".join(named[:4]) + (" and %d more" % (len(named) - 4) if len(named) > 4 else "")))
    else:
        nonplain = [(w, r) for w, r in other if not _plain(w)] or other
        why, rows = max(nonplain, key=lambda t: len(t[1]))
        k = len(set((str(u[0]), str(u[1]), str(u[2]), int(u[3]), int(u[4])) for u in rows))
        parts.append("TEM %s: %d die%s found no wafer of this SEM data (%s)%s" % (
            tem_name, k, "" if k == 1 else "s", why,
            "; assign it to a csv" if n_matched == 0 else ""))
    if n_matched == 0:
        parts[0] += ". No die has TEM here yet."
    return {"text": parts[0], "several": bool(several), "n_dies": n_dies}


class TemLine(ttk.Frame):
    """One line (it wraps to two when narrow), its text and up to two buttons; gridded by the App."""

    def __init__(self, master: Any, on_assign: Callable[[], Any], on_wafer_by: Callable[[], Any]) -> None:
        super(TemLine, self).__init__(master, style="Bar.TFrame", padding=(theme.px(8), 0, theme.px(8), theme.px(4)))
        self.columnconfigure(0, weight=1)
        self.text = ""
        self.label = ttk.Label(self, text="", style="Bar.TLabel", foreground=theme.COLORS["warn"], justify="left")
        self.label.grid(row=0, column=0, sticky="w")
        self.assign_btn = ttk.Button(self, text="Assign to csv...", style="Small.TButton", width=-4,
                                     command=on_assign)
        self.assign_btn.grid(row=0, column=1, padx=(theme.px(8), 0))
        self.wafer_by_btn = ttk.Button(self, text="Lot + Wafer id...", style="Small.TButton", width=-4,
                                       command=on_wafer_by)
        self.wafer_by_btn.grid(row=0, column=2, padx=(theme.px(4), 0))
        self.bind("<Configure>", self._wrap, add="+")

    def _wrap(self, e: Any = None) -> None:
        w = self.winfo_width() - self.assign_btn.winfo_reqwidth() - self.wafer_by_btn.winfo_reqwidth() - theme.px(40)
        if w > 100:
            self.label.configure(wraplength=w)

    def show(self, words: Optional[Dict[str, Any]], collection: bool) -> None:
        if not words:
            self.clear()
            return
        self.text = words["text"]
        self.label.configure(text=self.text)
        if words.get("several") and collection:
            self.wafer_by_btn.grid()
        else:
            self.wafer_by_btn.grid_remove()
        if not self.winfo_manager():
            self.grid()

    def clear(self) -> None:
        self.text = ""
        self.label.configure(text="")
        if self.winfo_manager():
            self.grid_remove()

    def page_state(self) -> Dict[str, Any]:
        return {"text": self.text, "shown": bool(self.winfo_manager()),
                "wafer_by_button": bool(self.wafer_by_btn.winfo_manager())}
