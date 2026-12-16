"""The "column -> role" list of the Registry details (ui.md section 3, decision D-44).

Every line has its role in a drop-down of its own: a click on the role (or F2) opens a read-only combobox
in place, over the role cell; the letter keys F, M and I give Feature, Metadata and Ignore to the selected
lines at once. A role only one column may hold (a key role) moves: the column that held it becomes
Metadata and its line says so until Apply. Changed lines are marked; the owner stores them (Apply roles)
or drops them (`revert`). A filter box and the count per role stand above the list; the list is a
VirtualTable, so 400 columns scroll as 20 do.

For a collection (`members=True`) a line is one column name over the members: its "Members" cell says
how many have it ("18 of 20") and its role is the members' one, or MIXED where they differ (the line's
`tip` says which).

`page_state()` keys: lines [{"column", "role", "was", "changed", "note", "members"}], changed (count),
counts (the count line), missing (required roles no line holds), selected (column names), picker (the
column whose drop-down is open, or None).
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.widgets.tooltip import Tooltip
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable

ROLE_NAMES = ["X position", "Y position", "Die X", "Die Y", "Lot", "Wafer", "Site", "Radius", "Relative id",
              "Care area", "Feature", "Metadata", "Ignore"]
KEY_NAMES = ROLE_NAMES[:10]
REQUIRED_NAMES = ROLE_NAMES[:4]
FEATURE, METADATA, IGNORE = "Feature", "Metadata", "Ignore"
MIXED = "mixed"
LETTERS = {"f": FEATURE, "m": METADATA, "i": IGNORE}
CHANGED_FG = "#b54708"      # theme warn: a line changed and not applied yet
# E-337: a line whose role is the scan's proposal in a csv not read whole yet (its first load may change it)
SCANNED = "as scanned"
SCANNED_FG = "#6b7280"


def _note_fg(v: Any) -> Optional[str]:
    if not v:
        return None
    return SCANNED_FG if str(v) == SCANNED else CHANGED_FG


class _RoleText(str):
    """A role cell's text that knows whether the line was changed (its colour)."""
    changed = False


def _cell(text: str, changed: bool) -> str:
    c = _RoleText(text)
    c.changed = changed
    return c


def count_words(roles: Sequence[str], members: bool = False) -> str:
    """"42 features, 5 metadata, 2 ignored, 10 key columns" (and ", 3 mixed" on a collection)."""
    n = {FEATURE: 0, METADATA: 0, IGNORE: 0, MIXED: 0}
    keys = 0
    for r in roles:
        if r in n:
            n[r] += 1
        else:
            keys += 1
    parts = ["%d feature%s" % (n[FEATURE], "" if n[FEATURE] == 1 else "s"), "%d metadata" % n[METADATA],
             "%d ignored" % n[IGNORE], "%d key column%s" % (keys, "" if keys == 1 else "s")]
    if members or n[MIXED]:
        parts.append("%d mixed" % n[MIXED])
    return ", ".join(parts)


class RoleList(ttk.Frame):
    def __init__(self, master: Any, members: bool = False, jobs: Any = None, post: bool = True,
                 on_change: Optional[Callable[[], None]] = None, bar: Any = None, counts_bar: Any = None,
                 **kw: Any) -> None:
        """`bar` / `counts_bar`: frames of the owner's where the filter box / the count per role go (a short
        window keeps the list's height for lines); by default they stand above the list."""
        super(RoleList, self).__init__(master, **kw)
        self.members = members
        self.post = post                    # open the combobox's list at once (never under test: D-18)
        self.on_change = on_change
        self.lines = []                     # type: List[Dict[str, Any]]
        self.picker = None                  # type: Any
        self.picker_rows = []               # type: List[int]
        self.picker_row = None              # type: Optional[int]   the line the drop-down sits on
        self._picker_check = None           # type: Any
        self._filter_after = None           # type: Any
        P = theme.px
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        top = bar if bar is not None else ttk.Frame(self)
        if bar is None:
            top.grid(row=0, column=0, sticky="ew", pady=(0, P(4)))
        top.columnconfigure(0, weight=1)
        self.filter_var = tk.StringVar()
        self.filter_entry = ttk.Entry(top, textvariable=self.filter_var)
        self.filter_entry.grid(row=0, column=0, sticky="ew")
        self.shown_label = ttk.Label(top, text="", style="Muted.TLabel")
        self.shown_label.grid(row=0, column=1, sticky="e", padx=(P(6), 0))
        self.counts = ttk.Label(counts_bar if counts_bar is not None else top, text="", style="Muted.TLabel")
        if counts_bar is not None:
            self.counts.pack(side="left")
        else:
            self.counts.grid(row=1, column=0, columnspan=2, sticky="w", pady=(P(2), 0))
        self.filter_var.trace_add("write", lambda *a: self._filter_typed())
        cols = [Column("column", "Column", width=P(200))]
        if members:
            cols.append(Column("members", "Members", width=P(80), anchor="e"))
        cols += [Column("role", "Role", width=P(120),
                        color=lambda v: CHANGED_FG if getattr(v, "changed", False) else None,
                        tip="click a role (or F2) to pick another; F, M, I: Feature, Metadata, Ignore"),
                 Column("note", "", width=P(260), color=_note_fg)]
        self.role_j = 2 if members else 1
        self.table = VirtualTable(self, cols, jobs=jobs, selectmode="extended", empty_text="No columns",
                                  job_name="Roles", show_filter=False)
        self.table.grid(row=1, column=0, sticky="nsew")
        self.table.hsb.grid_remove()        # one more line of the list; a cut note is whole in its tooltip
        self.table.on_cell_click = self._cell_clicked
        self.table.on_activate = lambda row: self.open_picker(row)
        b = self.table.body
        b.bind("<F2>", lambda e=None: self._key_picker(), add="+")
        for letter in "fmiFMI":
            b.bind("<Key-%s>" % letter, lambda e=None, k=letter.lower(): self._key_role(k), add="+")
        for seq in ("<MouseWheel>", "<Configure>"):
            b.bind(seq, lambda e=None: self.close_picker(), add="+")
        self.tip = Tooltip(b, self._tip)

    # ------------------------------------------------------------------ lines

    def set_lines(self, lines: Sequence[Dict[str, Any]]) -> None:
        """New lines: {"column", "role", "members" (collection: "18 of 20"), "tip" (optional)}. Nothing changed."""
        self.close_picker()
        self.lines = [{"column": str(d["column"]), "was": str(d["role"]), "role": str(d["role"]), "note": "",
                       "members": d.get("members", ""), "tip": d.get("tip", ""),
                       "proposed": bool(d.get("proposed"))} for d in lines]
        self._fill(reset=True)

    def _source(self) -> ColumnSource:
        cols = [[d["column"] for d in self.lines]]
        if self.members:
            cols.append([d["members"] for d in self.lines])
        cols.append([_cell(d["role"], d["role"] != d["was"]) for d in self.lines])
        cols.append([d["note"] or (SCANNED if d.get("proposed") else "") for d in self.lines])
        return ColumnSource(cols)

    def _fill(self, reset: bool = False) -> None:
        if reset:
            self.table.set_rows(self._source())
        else:
            # the rows change in place: the view, the order and the selection stay
            src = self.table.rows
            new = self._source()
            for j in range(len(new._cols)):
                src._cols[j][:] = new._cols[j]
            self.table.refresh()
        self.counts.configure(text=self.count_text())
        self._say_shown()
        if self.on_change is not None:
            self.on_change()

    def _say_shown(self) -> None:
        n, v = len(self.lines), self.table.view_len()
        self.shown_label.configure(text="%d column%s" % (n, "" if n == 1 else "s") if v == n else "%d of %d" % (v, n))

    def _filter_typed(self) -> None:
        if getattr(self, "_destroyed", False):
            return          # the variable outlives the list: a write after destroy schedules nothing
        if self._filter_after is not None:
            self.after_cancel(self._filter_after)
        self._filter_after = self.after(120, self._filter_apply)

    def _filter_apply(self) -> None:
        self._filter_after = None
        # W7 check D: a filter timer that fired after its list was replaced raised "invalid command name"
        if getattr(self, "_destroyed", False) or not self.table.winfo_exists():
            return
        self.set_filter(self.filter_var.get())

    def set_filter(self, text: str) -> None:
        """The filter box: the lines whose column, role or note hold `text`."""
        self.close_picker()
        if self.filter_var.get() != text:
            self.filter_var.set(text)
            if self._filter_after is not None:
                self.after_cancel(self._filter_after)
                self._filter_after = None
        self.table.set_filter(text)
        self._say_shown()

    def count_text(self) -> str:
        text = count_words([d["role"] for d in self.lines], self.members)
        n = len(self.changes())
        return text + ("   (%d changed, not applied)" % n if n else "")

    def roles(self) -> List[Tuple[str, str]]:
        return [(d["column"], d["role"]) for d in self.lines]

    def changes(self) -> List[Tuple[str, str, str]]:
        """[(column, role before, role now)] of the lines changed and not applied."""
        return [(d["column"], d["was"], d["role"]) for d in self.lines if d["role"] != d["was"]]

    def missing(self) -> List[str]:
        """The required roles no line holds now (none on a collection with a mixed line)."""
        held = set(d["role"] for d in self.lines)
        if self.members and MIXED in held:
            return []
        return [r for r in REQUIRED_NAMES if r not in held]

    def revert(self) -> None:
        self.close_picker()
        for d in self.lines:
            d["role"] = d["was"]
            d["note"] = ""
        self._fill()

    def pick(self, rows: Sequence[int], role: str) -> List[str]:
        """Give the lines `rows` (data rows) the role; returns the columns changed. A key role goes to the
        first of them only; the line that held it becomes Metadata and says so."""
        if role not in ROLE_NAMES:
            raise KeyError(role)
        rows = [int(r) for r in rows if 0 <= int(r) < len(self.lines)]
        if not rows:
            return []
        if role in KEY_NAMES:
            rows = rows[:1]
            col = self.lines[rows[0]]["column"]
            for k, d in enumerate(self.lines):
                if k != rows[0] and d["role"] == role:
                    d["role"] = METADATA
                    d["note"] = "was %s; %s moved to %s" % (d["was"], role, col)
        out = []
        for r in rows:
            d = self.lines[r]
            d["role"] = role
            d["note"] = "was %s" % d["was"] if role != d["was"] else ""
            out.append(d["column"])
        for d in self.lines:                # a line set back to what it was says nothing more
            if d["role"] == d["was"]:
                d["note"] = ""
        self._fill()
        self.table.see(rows[0])             # the line picked stays in view (scrolls only; R-150)
        return out

    def pick_columns(self, columns: Sequence[str], role: str) -> List[str]:
        idx = dict((d["column"], k) for k, d in enumerate(self.lines))
        missing = [c for c in columns if c not in idx]
        if missing:
            raise KeyError(", ".join(missing))
        return self.pick([idx[c] for c in columns], role)

    def selected_rows(self) -> List[int]:
        sel = self.table.selection()
        if not sel:
            cur = self.table.current()
            sel = [cur] if cur is not None else []
        return sel

    # ------------------------------------------------------------------ the drop-down in place

    def _cell_clicked(self, row: int, j: int, e: Any) -> bool:
        self.close_picker()
        if j != self.role_j:
            return False
        if not self.table.is_selected(row):
            self.table.select([row], see=False)
        self.table.body.focus_set()
        self.open_picker(row)
        return True

    def _key_picker(self) -> str:
        cur = self.table.current()
        if cur is not None:
            self.open_picker(cur)
        return "break"

    def _key_role(self, letter: str) -> str:
        self.pick(self.selected_rows(), LETTERS[letter])
        return "break"

    def open_picker(self, row: Optional[int] = None) -> bool:
        """The role drop-down over the role cell of `row` (the cursor line by default); its pick goes to
        every selected line when `row` is one of them."""
        self.close_picker()
        if row is None:
            row = self.table.current()
        if row is None:
            return False
        sel = self.table.selection()
        rows = sel if row in sel else [row]
        self.table.see(row)                 # wholly in view first: the drop-down sits on the line
        self.table.repaint()
        box = self.table.cell_box(row, self.role_j)
        if box is None:
            return False
        x, y, w, h = box
        var = tk.StringVar(value=self.lines[row]["role"] if self.lines[row]["role"] in ROLE_NAMES else "")
        cb = ttk.Combobox(self.table.body, textvariable=var, values=ROLE_NAMES, state="readonly")
        cb.place(x=x, y=y, width=max(w, theme.px(130)), height=h)
        self.picker, self.picker_rows, self.picker_var, self.picker_row = cb, list(rows), var, row
        cb.bind("<<ComboboxSelected>>", lambda e=None: self._picked(), add="+")
        cb.bind("<Escape>", lambda e=None: self.close_picker(), add="+")
        cb.bind("<FocusOut>", lambda e=None: self._focus_left(), add="+")
        cb.focus_set()
        if self.post:
            try:
                cb.tk.call("ttk::combobox::Post", cb)
            except tk.TclError:
                pass
        return True

    def _picked(self) -> None:
        role, rows = self.picker_var.get(), list(self.picker_rows)
        self.close_picker()
        if role:
            self.pick(rows, role)
        try:
            self.table.body.focus_set()
        except tk.TclError:
            pass

    def _focus_left(self) -> None:
        # the posted list takes the focus too (a child of the combobox); close only when it went elsewhere
        if self._picker_check is None:
            self._picker_check = self.after(120, self._check_focus)

    def _check_focus(self) -> None:
        self._picker_check = None
        cb = self.picker
        if cb is None:
            return
        try:
            now = str(self.tk.call("focus"))
        except tk.TclError:
            now = ""
        if not now.startswith(str(cb)):
            self.close_picker()

    def pick_in_picker(self, role: str) -> None:
        """Tests: choose `role` in the open drop-down."""
        self.picker_var.set(role)
        self._picked()

    def close_picker(self) -> None:
        if self._picker_check is not None:
            try:
                self.after_cancel(self._picker_check)
            except (tk.TclError, ValueError):
                pass
            self._picker_check = None
        cb, self.picker = self.picker, None
        self.picker_rows = []
        if cb is not None:
            try:
                cb.destroy()
            except tk.TclError:
                pass

    # ------------------------------------------------------------------ words

    def _tip(self, e: Any) -> Optional[str]:
        hit = self.table.cell_at(e.x, e.y)
        if hit is None:
            return None
        d = self.lines[hit[0]] if hit[0] < len(self.lines) else None
        if d is None:
            return None
        if hit[1] == self.role_j:
            return d["tip"] or None
        if d["note"] and hit[1] == self.role_j + 1:
            return d["note"]
        return None

    def page_state(self) -> Dict[str, Any]:
        rows = self.table.selection()
        return {"lines": [{"column": d["column"], "role": d["role"], "was": d["was"], "changed": d["role"] != d["was"],
                           "note": d["note"], "members": d["members"], "tip": d["tip"],
                           "proposed": bool(d.get("proposed"))} for d in self.lines],
                "changed": len(self.changes()), "counts": self.count_text(), "missing": self.missing(),
                "selected": [self.lines[r]["column"] for r in rows if r < len(self.lines)],
                "picker": self.lines[self.picker_row]["column"] if self.picker is not None else None, "shown": self.table.view_len(),
                "seen": self.table._full_rows() if self.table.winfo_ismapped() else 0}   # whole lines on screen

    def destroy(self) -> None:
        self._destroyed = True
        self.close_picker()
        if self._filter_after is not None:
            try:
                self.after_cancel(self._filter_after)
            except (tk.TclError, ValueError):
                pass
            self._filter_after = None
        super(RoleList, self).destroy()
