"""Step 5 of the Image features tab, "Recipe and batch" (W11-ui-recipe, D-58; wireframe docs/wireframes/recipe/round-1).

Left: the recipes of the care area (name, date, the csv it came from, a short digest, used by n models / n tables) with
"Keep as recipe..." (from the csv of the other steps), Rename and Delete (off while a model or a stored table uses it, the
reason in its tooltip); what the recipe holds and what it does not; "Run a recipe on csv" (recipe, Choose csv..., the two
switches, Run, Cancel). Right: the progress line, the result per csv (state, sites done / skipped, score and chance, lines
found of asked, worst site, seconds) with "Open on Place page" and "Run refused csv again", and the skipped sites of the csv
chosen in it with their reasons (a double click opens the csv, or the site, on the Place step).

A run is a chain of jobs, one csv after another: the plan (thread: which csv run, which already hold the recipe's features,
which are refused and why), then per csv `recipe_jobs.prepare_job` (thread: the recipe put on the csv, its images read),
`semlab.ml.apply_to_csv` (the process pool, never the Tk thread) and `recipe_jobs.store_job` (thread: what it found, kept in
the order builder-ml gives). Cancel stops the csv running (its process job is cancelled; a csv being stored is stored whole)
and marks the rest cancelled. Nothing changes size when a run starts or a row arrives: the tables keep their places.

test_state()["recipe"] keys: recipes [(name, carearea, digest, from, used_models, used_tables)], selected, detail (the lines),
    care_area, csv (the csv of the other steps), chosen (names), left_out, recipe_choice, skip_holding, same_area, running,
    progress (the words), fraction, results [(csv, state, "done / skipped", score, chance, found, asked, worst, seconds,
    reason)], selected_result, skipped [(site, reason)], notice, buttons {name: (enabled, why)}.
test_action names (act_<name>): reload, select_recipe(name), keep(name), rename(new), delete, choose(csv=[names or ids]),
    open_chooser, set_recipe(name), set_skip_holding(on), set_same_area(on), run(replace=None), cancel, rerun_refused,
    select_result(csv), open_result(csv=None), open_site(site=None).
"""
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import recipe_jobs as rj
from semlab.ui import theme
from semlab.ui.widgets.card import Card, card_gap
from semlab.ui.widgets.cutlabel import CutLabel
from semlab.ui.widgets.tooltip import Tooltip
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable

LEFT_WIDTH = 330            # the left column (theme px)
STATE_COLOR = {"refused": "#c92a2a", "cancelled": "#b9770e", "running": "#1c7ed6"}


def _num(v: Any, fmt: str = "%.2f") -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return fmt % f if f == f else ""


class RecipePage(object):
    def __init__(self, tab: Any, parent: Any) -> None:
        self.tab = tab
        self.app = tab.app
        self.frame = parent
        self.recipes = []           # type: List[Dict[str, Any]]
        self.selected = None        # type: Optional[str]
        self.detail = []            # type: List[str]
        self.csv_info = {}          # type: Dict[int, Dict[str, Any]]
        self.chosen = []            # type: List[int]
        self.left_out = []          # type: List[str]
        self.results = []           # type: List[Dict[str, Any]]
        self.running = False
        self.cancelled = False
        self.queue = []             # type: List[Dict[str, Any]]
        self.cur = None             # type: Optional[Dict[str, Any]]
        self.handle = None          # type: Any
        self.storing = False
        self.t0 = 0.0
        self.total = 0
        self.fraction = 0.0
        self.progress_words = "No run yet."
        self.notice_words = ""
        self.sel_result = None      # type: Optional[int]
        self.dialog = None          # type: Any
        self.shown = False
        self._why = {}              # type: Dict[str, str]
        self._open_pending = None   # type: Optional[tuple]
        self._build()

    # ===================================================================================== layout
    def _build(self) -> None:
        P = theme.px
        f = self.frame
        f.columnconfigure(0, weight=0, minsize=P(LEFT_WIDTH))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        gap = card_gap()
        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, gap))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=3)
        left.rowconfigure(1, weight=2)
        # --- the recipes
        c = self.list_card = Card(left, title="Recipes")
        c.grid(row=0, column=0, sticky="nsew")
        self.keep_btn = c.add_action("Keep as recipe...", self.act_keep)
        self.rename_btn = c.add_action("Rename", self.act_rename)
        self.delete_btn = c.add_action("Delete", self.act_delete)
        for b in (self.keep_btn, self.rename_btn, self.delete_btn):
            b.configure(width=-4)
        b = c.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(0, weight=1)
        cols = [Column("name", "Name", width=P(120)), Column("at", "Made", width=P(90)),
                Column("from", "From csv", width=P(96)), Column("digest", "Digest", width=P(80)),
                Column("used", "Used", width=P(52), anchor="e", tip="Models / stored tables that use the recipe")]
        self.table = VirtualTable(b, cols, jobs=self.app.jobs, selectmode="browse", job_name="Recipes",
                                  empty_text="No recipe yet. Keep as recipe... is offered once this csv has placement, "
                                             "refine and features.", on_select=self._recipe_picked)
        self.table.grid(row=0, column=0, sticky="nsew")
        self.table.fit_headers()        # (W15 H: the columns then grow with the rows, `_recipes_done`; the bar under scrolls)
        self.notice = CutLabel(b, text="", lines=2, style="Muted.TLabel")
        self.notice.grid(row=1, column=0, sticky="ew", pady=(P(3), 0))
        self.keep_tip = Tooltip(self.keep_btn, lambda e=None: self._why.get("keep") or None)
        self.rename_tip = Tooltip(self.rename_btn, lambda e=None: self._why.get("rename") or None)
        self.delete_tip = Tooltip(self.delete_btn, lambda e=None: self._why.get("delete") or None)
        # --- what it holds
        d = self.detail_card = Card(left, title="What the recipe holds")
        d.grid(row=1, column=0, sticky="nsew", pady=(gap, 0))
        d.body.columnconfigure(0, weight=1)
        d.body.rowconfigure(0, weight=1)
        self.detail_text = tk.Text(d.body, height=6, width=10, wrap="word", state="disabled", relief="flat",
                                   borderwidth=0, font="TkDefaultFont", takefocus=0, cursor="arrow")
        self.detail_text.grid(row=0, column=0, sticky="nsew")
        # --- the batch form
        s = self.setup_card = Card(left, title="Run a recipe on csv")
        s.grid(row=2, column=0, sticky="ew", pady=(gap, 0))
        sb = s.body
        sb.columnconfigure(1, weight=1)
        ttk.Label(sb, text="Recipe").grid(row=0, column=0, sticky="w", padx=(0, P(4)))
        self.recipe_var = tk.StringVar(value="")
        self.recipe_cb = ttk.Combobox(sb, textvariable=self.recipe_var, state="readonly", width=12)
        self.recipe_cb.grid(row=0, column=1, columnspan=2, sticky="ew")
        self.recipe_cb.bind("<<ComboboxSelected>>", lambda e=None: self.act_set_recipe(self.recipe_var.get()))
        self.choose_btn = ttk.Button(sb, text="Choose csv...", width=-4, command=lambda: self.act_open_chooser())
        self.choose_btn.grid(row=1, column=0, sticky="w", pady=(P(3), 0))
        self.chosen_label = CutLabel(sb, text="No csv chosen.", style="Muted.TLabel", chars=2)
        self.chosen_label.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(P(6), 0), pady=(P(3), 0))
        self.same_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(sb, text="Same care area only", variable=self.same_var,
                        command=lambda: self.act_set_same_area(self.same_var.get())).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(P(2), 0))
        self.skip_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(sb, text="Skip csv that already hold these features", variable=self.skip_var,
                        command=lambda: self.act_set_skip_holding(self.skip_var.get())).grid(
            row=3, column=0, columnspan=3, sticky="w")
        self.run_btn = ttk.Button(sb, text="Run", style="Accent.TButton", width=-4, command=lambda: self.act_run())
        self.run_btn.grid(row=4, column=0, sticky="w", pady=(P(4), 0))
        self.cancel_btn = ttk.Button(sb, text="Cancel", width=-4, command=lambda: self.act_cancel())
        self.cancel_btn.grid(row=4, column=1, sticky="w", padx=(P(4), 0), pady=(P(4), 0))
        self.run_tip = Tooltip(self.run_btn, lambda e=None: self._why.get("run") or None)
        # --- the right column: progress, results, skipped sites
        right = ttk.Frame(f)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=2)
        right.rowconfigure(2, weight=1)
        pc = self.progress_card = Card(right, title="Progress")
        pc.grid(row=0, column=0, sticky="ew")
        pc.body.columnconfigure(0, weight=1)
        self.progress_label = CutLabel(pc.body, text=self.progress_words, chars=2)
        self.progress_label.grid(row=0, column=0, sticky="ew")
        self.bar = ttk.Progressbar(pc.body, mode="determinate", maximum=1.0, length=P(120))
        self.bar.grid(row=0, column=1, sticky="e", padx=(P(8), 0))
        rc = self.result_card = Card(right, title="Result per csv")
        rc.grid(row=1, column=0, sticky="nsew", pady=(gap, 0))
        self.open_btn = rc.add_action("Open on Place page", self.act_open_result)
        self.rerun_btn = rc.add_action("Run refused csv again", self.act_rerun_refused)
        for b2 in (self.open_btn, self.rerun_btn):
            b2.configure(width=-4)
        rb = rc.body
        rb.columnconfigure(0, weight=1)
        rb.rowconfigure(0, weight=1)
        rcols = [Column("csv", "csv", width=P(110)),
                 Column("state", "State", width=P(112), color=lambda v: STATE_COLOR.get(str(v))),
                 Column("sites", "Sites done / skipped", width=P(120), anchor="e"),
                 Column("score", "Score / chance", width=P(100), anchor="e"),
                 Column("lines", "csv rows / image lines", width=P(160), anchor="e",
                        tip="The rows the csv has at each site (its lines, not its values) against the lines the images show, summed "
                            "over the sites counted; a skipped site counts too"),
                 Column("worst", "Worst site", width=P(70), anchor="e"), Column("secs", "Seconds", width=P(60), anchor="e")]
        self.res_table = VirtualTable(rb, rcols, jobs=self.app.jobs, selectmode="browse", job_name="Result per csv",
                                      empty_text="No result yet. Run puts the recipe on each csv: placement, direction, "
                                                 "proof, refine, per-site gate, features.",
                                      on_select=self._result_picked, on_activate=lambda r: self.act_open_result())
        self.res_table.grid(row=0, column=0, sticky="nsew")
        self.res_table.fit_headers()
        self.res_table.keep_filled("csv")
        self.reason_label = CutLabel(rb, text="", lines=2, style="Muted.TLabel")
        self.reason_label.grid(row=1, column=0, sticky="ew", pady=(P(3), 0))
        kc = self.skip_card = Card(right, title="Skipped sites of the chosen csv")
        kc.grid(row=2, column=0, sticky="nsew", pady=(gap, 0))
        kb = kc.body
        kb.columnconfigure(0, weight=1)
        kb.rowconfigure(0, weight=1)
        kcols = [Column("site", "Site", width=P(50), anchor="e"), Column("why", "Reason", width=P(500))]
        self.skip_table = VirtualTable(kb, kcols, jobs=self.app.jobs, selectmode="browse", job_name="Skipped sites",
                                       empty_text="Choose a csv row to see its skipped sites.",
                                       on_activate=lambda r: self.act_open_site())
        self.skip_table.grid(row=0, column=0, sticky="nsew")
        self.skip_table.fit_headers()
        self.skip_table.keep_filled("why")
        self._enable()

    # ===================================================================================== entry
    def on_show(self) -> None:
        self.shown = True
        self.act_reload()

    def on_hide(self) -> None:
        self.shown = False

    def relabel(self) -> None:
        self._show_chosen()
        self._fill_results()

    def context_changed(self) -> None:
        if self.shown:
            self.act_reload()

    def care_area(self) -> Optional[str]:
        place = getattr(self.tab, "place", None)
        ca = getattr(place, "ca", None) if place is not None else None
        return ca or (self.app.state.carearea or None)

    def current_csv(self) -> Optional[int]:
        return self.tab.linked_csv()

    # ===================================================================================== the recipes
    def act_reload(self) -> None:
        if self.app.ws is None:
            return
        ca = self.care_area()
        self.list_card.set_title("Recipes (care area %s)" % ca if ca else "Recipes")
        self.tab.submit(rj.recipe_rows, self.app.ws, ca, name="Reading the recipes", view="recipe_list",
                        on_done=self._recipes_done, on_error=lambda e, t: self._said("The recipe store cannot be read: %s" % e))

    def _recipes_done(self, rows: List[Dict[str, Any]]) -> None:
        self.recipes = rows
        names = [r["name"] for r in rows]
        want, self._wanted = getattr(self, "_wanted", None), None
        if want is not None and want[0] in names:
            self.selected = want[0]
            self._take_chosen(want[1])
        self.table.set_rows(ColumnSource([
            [r["name"] for r in rows], [r["at"][:10] for r in rows], [r["from"] for r in rows],
            [r["digest"][:8] for r in rows], ["%d / %d" % (r["n_uses"], r["n_tables"]) for r in rows]]))
        self.table.fit_columns(sample=1000, grow_only=True)     # W15 H: as wide as the longest name; the bar scrolls
        self.recipe_cb.configure(values=names)
        if self.selected not in names:
            self.selected = names[0] if names else None
        if self.recipe_var.get() not in names:
            self.recipe_var.set(self.selected or "")
        if self.selected is not None:
            self.table.select([names.index(self.selected)], see=False)
        self._ask_detail()
        self._enable()

    def _recipe_picked(self) -> None:
        sel = self.table.selection()
        if not sel or sel[0] >= len(self.recipes):
            return
        name = self.recipes[sel[0]]["name"]
        if name == self.selected:
            return
        self.selected = name
        self.recipe_var.set(name)
        self._ask_detail()
        self._enable()

    def act_select_recipe(self, name: str) -> bool:
        names = [r["name"] for r in self.recipes]
        if name not in names:
            return False
        self.selected = name
        self.recipe_var.set(name)
        self.table.select([names.index(name)], see=False)
        self._ask_detail()
        self._enable()
        return True

    def act_prepare(self, recipe: str, dids: Sequence[int]) -> bool:
        """The prediction's refusal ("Apply recipe <name> to these csv"): this step, the recipe selected and the refused csv
        chosen, ready to Run."""
        if not recipe or not dids:
            return False
        self._wanted = (str(recipe), [int(d) for d in dids])
        self.tab.act_step("recipe")
        if self.shown:
            self.act_reload()
        return True

    def _take_chosen(self, ids: Sequence[int]) -> None:
        r = self._row(self.selected)
        ca = r["carearea"] if r is not None else self.care_area()

        def got(c: Dict[str, Any]) -> None:
            self.csv_info = dict((d["id"], d) for d in c["csv"])
            self.set_chosen([int(i) for i in ids])
        self.tab.submit(rj.csv_choices_job, self.app.ws, ca, name="Reading the csv", view="recipe_csv", on_done=got)

    def act_set_recipe(self, name: str) -> bool:
        return self.act_select_recipe(name)

    def _ask_detail(self) -> None:
        if self.selected is None:
            self._set_detail(["Choose a recipe to see what it holds."])
            return
        self.tab.submit(rj.detail_job, self.app.ws, self.selected, name="Reading the recipe", view="recipe_detail",
                        on_done=lambda d: self._set_detail(d["lines"]),
                        on_error=lambda e, t: self._set_detail(["The recipe cannot be read: %s" % e]))

    def _set_detail(self, lines: List[str]) -> None:
        self.detail = list(lines)
        t = self.detail_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", "\n".join(lines))
        t.configure(state="disabled")

    def _said(self, text: str, kind: str = "warn") -> None:
        self.notice_words = text
        self.notice.configure(text=text)
        self.tab.status(text, kind)

    # ----------------------------------------------------------------------------- keep, rename, delete
    def act_keep(self, name: Optional[str] = None) -> bool:
        """Keep the settings of the csv of the other steps as a recipe: refused, in the store's words, when the csv does
        not hold everything yet."""
        did, ca = self.current_csv(), self.care_area()
        if did is None:
            self._said("Pick a folder linked to a csv on another step first: the recipe is kept from that csv.")
            return False
        self.tab.submit(rj.keep_check_job, self.app.ws, int(did), ca, name="Checking the csv", view="recipe_keep_check",
                        on_done=lambda c: self._keep_checked(c, int(did), ca, name),
                        on_error=lambda e, t: self._said("Not kept: %s" % e))
        return True

    def _keep_checked(self, check: Dict[str, Any], did: int, ca: Optional[str], name: Optional[str]) -> None:
        if not check["ok"]:
            self._said("Not kept: %s" % check["why"])
            return
        from semlab.ui.project import csv_label
        if name is None:
            name = self.app.ask_string("Keep as recipe", "Name of the recipe made from csv %s" % csv_label(did),
                                       initial="", answer=None)
        if not name:
            return
        self.tab.submit(rj.keep_job, self.app.ws, str(name), did, ca, name="Keeping the recipe", view="recipe_keep",
                        on_done=lambda r: (self._said("Recipe %s kept (digest %s)." % (r["name"], r["digest"]), "ok"),
                                           self._select_after(r["name"])),
                        on_error=lambda e, t: self._said("Not kept: %s" % e))

    def _select_after(self, name: str) -> None:
        self.selected = name
        self.act_reload()

    def act_rename(self, new: Optional[str] = None) -> bool:
        if self.selected is None:
            return False
        if new is None:
            new = self.app.ask_string("Rename the recipe", "New name for %s" % self.selected, initial=self.selected)
        if not new or new == self.selected:
            return False
        old = self.selected
        self.tab.submit(rj.rename_job, self.app.ws, old, str(new), name="Renaming the recipe", view="recipe_rename",
                        on_done=lambda n: (self._said("Recipe %s is now %s." % (old, n), "ok"), self._select_after(n)),
                        on_error=lambda e, t: self._said("Not renamed: %s" % e))
        return True

    def act_delete(self) -> bool:
        why = self._delete_why()
        if self.selected is None or why:
            if why:
                self._said(why)
            return False
        name = self.selected
        self.selected = None
        self.tab.submit(rj.delete_job, self.app.ws, name, name="Deleting the recipe", view="recipe_delete",
                        on_done=lambda ok: (self._said("Recipe %s deleted." % name, "ok"), self.act_reload()),
                        on_error=lambda e, t: self._said("Not deleted: %s" % e))
        return True

    def _row(self, name: Optional[str]) -> Optional[Dict[str, Any]]:
        return next((r for r in self.recipes if r["name"] == name), None)

    def _delete_why(self) -> str:
        r = self._row(self.selected)
        if r is None:
            return "Choose a recipe first."
        if r["n_uses"] or r["n_tables"]:
            return "Delete is off: %d model%s and %d stored table%s use the recipe's digest." % (
                r["n_uses"], "" if r["n_uses"] == 1 else "s", r["n_tables"], "" if r["n_tables"] == 1 else "s")
        return ""

    # ===================================================================================== which csv
    def act_open_chooser(self) -> bool:
        if self.app.ws is None:
            return False
        r = self._row(self.selected)
        ca = r["carearea"] if r is not None else self.care_area()
        self.tab.submit(rj.csv_choices_job, self.app.ws, ca, name="Reading the csv", view="recipe_csv",
                        on_done=lambda c: self._open_dialog(c, ca),
                        on_error=lambda e, t: self._said("The csv cannot be listed: %s" % e))
        return True

    def _open_dialog(self, c: Dict[str, Any], ca: Optional[str]) -> None:
        from semlab.ui.widgets.recipecsv import ChooseCsvDialog
        self.csv_info = dict((d["id"], d) for d in c["csv"])
        if self.dialog is not None:
            self.dialog.close()
        self.dialog = ChooseCsvDialog(self.app, c["csv"], c["collections"], self.chosen, ca or "", self._chosen_ok)
        self.app.choose_csv_dialog = self.dialog

    def _chosen_ok(self, ids: List[int]) -> None:
        self.dialog = None
        self.set_chosen(ids)

    def act_choose(self, csv: Sequence[Any]) -> bool:
        """Tests: the csv a run takes, by id or by name; the csv list is read first."""
        r = self._row(self.selected)
        ca = r["carearea"] if r is not None else self.care_area()

        def got(c: Dict[str, Any]) -> None:
            self.csv_info = dict((d["id"], d) for d in c["csv"])
            ids = []
            for x in csv:
                hit = [d["id"] for d in c["csv"] if d["id"] == x or d["name"] == x]
                if hit:
                    ids.append(int(hit[0]))
            self.set_chosen(ids)
        self.tab.submit(rj.csv_choices_job, self.app.ws, ca, name="Reading the csv", view="recipe_csv", on_done=got)
        return True

    def set_chosen(self, ids: Sequence[int]) -> None:
        self.chosen = [int(i) for i in ids]
        self._show_chosen()
        self._enable()

    def act_set_same_area(self, on: bool) -> None:
        self.same_var.set(bool(on))
        self._show_chosen()
        self._enable()

    def act_set_skip_holding(self, on: bool) -> None:
        self.skip_var.set(bool(on))

    def _kept_ids(self) -> List[int]:
        """The chosen csv a run takes: the care area of the recipe when 'Same care area only' is ticked."""
        r = self._row(self.selected)
        ca = r["carearea"] if r is not None else None
        out = []
        for i in self.chosen:
            d = self.csv_info.get(i)
            if self.same_var.get() and ca and d is not None and ca not in d["careareas"]:
                continue
            out.append(i)
        return out

    def _name_of(self, did: int) -> str:
        from semlab.ui.project import csv_label
        return csv_label(int(did))

    def _show_chosen(self) -> None:
        keep = self._kept_ids()
        out = [i for i in self.chosen if i not in keep]
        self.left_out = [self._name_of(i) for i in out]
        if not self.chosen:
            text = "No csv chosen."
        else:
            names = [self._name_of(i) for i in keep]
            text = "%d csv: %s" % (len(keep), ", ".join(names[:3]) + (" ..." if len(names) > 3 else ""))
            if out:
                text += "; left out (another care area): %s" % ", ".join(self.left_out[:3])
        self.chosen_label.configure(text=text)

    # ===================================================================================== the run
    def run_why(self) -> str:
        if self.running:
            return "A run is going."
        if self.selected is None:
            return "Choose a recipe first."
        if not self._kept_ids():
            return "Choose at least one csv of the recipe's care area."
        return ""

    def act_run(self, replace: Optional[bool] = None, only: Optional[Sequence[int]] = None) -> bool:
        why = self.run_why()
        if why:
            self._said(why)
            return False
        dids = [int(i) for i in (only if only is not None else self._kept_ids())]
        self.running, self.cancelled, self.storing = True, False, False
        self.results, self.queue, self.cur = [] if only is None else [r for r in self.results if r["did"] not in dids], [], None
        self.t0 = time.perf_counter()
        self.total = len(dids)
        self.fraction = 0.0
        self._progress("Planning: which csv take the recipe %s ..." % self.selected, 0.0)
        self._fill_results()
        self._enable()
        name = self.selected
        self.tab.submit(rj.plan_job, self.app.ws, name, dids, bool(self.skip_var.get()), name="Planning the batch",
                        view="recipe_plan", on_done=lambda p: self._planned(p, name, replace),
                        on_error=lambda e, t: self._stopped("The run could not be planned: %s" % e))
        return True

    def _planned(self, plan: Dict[str, Any], name: str, replace: Optional[bool]) -> None:
        runs = [r for r in plan["rows"] if r["kind"] == "run"]
        if plan["replace"] and runs:
            text = ("Care area %s keeps another ROI set than the recipe %s. Running the recipe replaces it, and the image "
                    "features of %d other csv%s go stale%s. Run anyway?" % (
                        plan["carearea"] or "(none)", name, len(plan["stale"]), "" if len(plan["stale"]) == 1 else "s",
                        " (%s)" % ", ".join(plan["stale"][:4]) + (" ..." if len(plan["stale"]) > 4 else "")
                        if plan["stale"] else ""))
            if not self.app.confirm("Replace the ROI set?", text, answer=replace):
                self._stopped("Not run: the care area's ROI set was not replaced.")
                return
        self.queue = list(plan["rows"])
        self._next(name)

    def _stopped(self, text: str) -> None:
        self.running = False
        self.cur = None
        self._progress(text, 0.0)
        self._said(text)
        self._enable()

    def _add(self, row: Dict[str, Any]) -> None:
        row = dict(row)
        row["name"] = self._name_of(row["did"])
        self.results = [r for r in self.results if not (r["did"] == row["did"] and r["state"] == "running")]
        self.results.append(row)
        self._fill_results()

    def _next(self, name: str) -> None:
        if not self.running:
            return
        if self.cancelled:
            for item in self.queue:
                self._add({"did": item["did"], "state": "cancelled", "reason": rj.CANCELLED_WORDS, "done": 0,
                           "skipped": 0, "score": None, "chance": None, "found": None, "asked": None, "worst": None,
                           "seconds": 0.0, "skipped_sites": {}})
            self.queue = []
        if not self.queue:
            self._finish()
            return
        item = self.queue.pop(0)
        done_n = self.total - len(self.queue) - 1
        self.cur = item
        label = self._name_of(item["did"])
        self._progress("csv %d of %d: %s" % (done_n + 1, self.total, label), done_n / float(max(1, self.total)))
        if item["kind"] == "refused":
            self._add({"did": item["did"], "state": "refused", "stage": item.get("stage", "input"), "reason": item["words"],
                       "done": 0, "skipped": 0, "score": None, "chance": None, "found": None, "asked": None,
                       "worst": None, "seconds": 0.0, "skipped_sites": {}})
            self._next(name)
            return
        if item["kind"] == "holds":
            self.handle = self.tab.submit(rj.holds_row, self.app.ws, name, item["did"], name="Reading the kept features",
                                          view="recipe_holds", on_done=lambda r: (self._add(r), self._next(name)),
                                          on_error=lambda e, t: self._failed(item, name, e))
            return
        self._add({"did": item["did"], "state": "running", "reason": "Running ...", "done": 0, "skipped": 0, "score": None,
                   "chance": None, "found": None, "asked": None, "worst": None, "seconds": 0.0, "skipped_sites": {}})
        crop = int(self.app.settings.get("images.place.crop", self.tab.extract_crop()) or 0)
        self.handle = self.tab.submit(
            rj.prepare_job, self.app.ws, name, item["did"], crop, True, name="Putting the recipe on a csv",
            view="recipe_prepare", on_done=lambda p: self._prepared(item, name, p),
            on_error=lambda e, t: self._failed(item, name, e), on_cancel=lambda: self._was_cancelled(item, name),
            on_progress=lambda f, m: self._progress("csv %d of %d: %s, reading %s" % (
                done_n + 1, self.total, label, m), (done_n + 0.2 * (f or 0.0)) / float(max(1, self.total))))

    def _failed(self, item: Dict[str, Any], name: str, exc: Any) -> None:
        self._add({"did": item["did"], "state": "refused", "stage": "error", "reason": str(exc), "done": 0, "skipped": 0,
                   "score": None, "chance": None, "found": None, "asked": None, "worst": None, "seconds": 0.0,
                   "skipped_sites": {}})
        self._next(name)

    def _was_cancelled(self, item: Dict[str, Any], name: str) -> None:
        self._add({"did": item["did"], "state": "cancelled", "reason": rj.CANCELLED_WORDS, "done": 0, "skipped": 0,
                   "score": None, "chance": None, "found": None, "asked": None, "worst": None, "seconds": 0.0,
                   "skipped_sites": {}})
        self.cancelled = True
        self._next(name)

    def _prepared(self, item: Dict[str, Any], name: str, prep: Dict[str, Any]) -> None:
        if "refused" in prep:
            self._add({"did": item["did"], "state": "refused", "stage": prep.get("stage", "input"), "reason": prep["refused"],
                       "done": 0, "skipped": 0, "score": None, "chance": None, "found": None, "asked": None,
                       "worst": None, "seconds": 0.0, "skipped_sites": {}})
            self._next(name)
            return
        if self.cancelled:
            self._was_cancelled(item, name)
            return
        from semlab.ml import apply_to_csv
        self._progress("csv %d of %d: %s, placing, proving, refining" % (
            self.total - len(self.queue), self.total, self._name_of(item["did"])), None)
        self.handle = self.tab.submit_process(
            apply_to_csv, prep["job"], name="Applying the recipe to a csv", view="recipe_apply",
            on_done=lambda res: self._applied(item, name, prep, res), on_error=lambda e, t: self._failed(item, name, e),
            on_cancel=lambda: self._was_cancelled(item, name))

    def _applied(self, item: Dict[str, Any], name: str, prep: Dict[str, Any], res: Any) -> None:
        self.storing = True
        ca = prep["job"].carearea
        self.handle = self.tab.submit(rj.store_job, self.app.ws, name, item["did"], ca, prep, res,
                                      name="Keeping what the recipe found", view="recipe_store",
                                      on_done=lambda row: self._stored(item, name, row),
                                      on_error=lambda e, t: self._failed(item, name, e))

    def _stored(self, item: Dict[str, Any], name: str, row: Dict[str, Any]) -> None:
        self.storing = False
        self._add(row)
        # the csv holds other features now: no prepared table of it (nor of a collection that holds it) is served again
        # (a Predict that refused the csv for its missing features reads it anew)
        self.app.tables.drop(int(item["did"]))
        self.app.bus.publish("placement")
        self._next(name)

    def _finish(self) -> None:
        self.running = False
        self.cur = None
        secs = time.perf_counter() - self.t0
        self._progress(rj.summary_words(self.results, secs), 1.0)
        self.tab.status("Recipe batch: %s" % self.progress_words, "ok")
        if any(r.get("state") == "done" for r in self.results):
            self.app.bus.publish("datasets", kind="roles")      # the Model tab reads its training table again
        self.act_reload()
        self._enable()
        self.tab.posfeat.context_changed()

    def act_cancel(self) -> bool:
        if not self.running:
            return False
        self.cancelled = True
        h = self.handle
        if h is not None and not self.storing:
            h.cancel()
        return True

    def act_rerun_refused(self) -> bool:
        ids = [r["did"] for r in self.results if r["state"] == "refused"]
        if not ids or self.running:
            return False
        return self.act_run(only=ids)

    # ===================================================================================== the tables
    def _progress(self, text: str, fraction: Optional[float]) -> None:
        self.progress_words = text
        self.progress_label.configure(text=text)
        if fraction is not None:
            self.fraction = float(fraction)
            self.bar.configure(value=self.fraction)

    def _result_cells(self, r: Dict[str, Any]) -> List[str]:
        sites = "%d / %d" % (r["done"], r["skipped"]) if r["state"] in ("done", "already holds") else ""
        score = ("%s / %s" % (_num(r["score"]), _num(r["chance"]))) if r["score"] is not None else ""
        lines = "%d / %d" % (r["asked"], r["found"]) if r.get("found") is not None and r.get("asked") else ""
        return [r["name"], r["state"], sites, score, lines, "" if r.get("worst") is None else str(r["worst"]),
                "" if not r.get("seconds") else "%.1f" % r["seconds"]]

    def _fill_results(self) -> None:
        cells = [self._result_cells(r) for r in self.results]
        self.res_table.set_rows(ColumnSource([[c[k] for c in cells] for k in range(7)]))
        if self.sel_result is not None and self.sel_result < len(self.results):
            self.res_table.select([self.sel_result], see=False)
        self._fill_skipped()
        self._enable()

    def _result_picked(self) -> None:
        sel = self.res_table.selection()
        self.sel_result = sel[0] if sel else None
        self._fill_skipped()
        self._enable()

    def _fill_skipped(self) -> None:
        r = self.results[self.sel_result] if self.sel_result is not None and self.sel_result < len(self.results) else None
        rows = rj.skipped_rows(r) if r is not None else []
        self.skip_table.set_rows(ColumnSource([[s for s, _w in rows], [w for _s, w in rows]]))
        self.reason_label.configure(text="" if r is None else "%s: %s" % (r["name"], r.get("reason", "")))

    def act_select_result(self, csv: Any) -> bool:
        for k, r in enumerate(self.results):
            if csv in (r["did"], r["name"]):
                self.sel_result = k
                self.res_table.select([k], see=False)
                self._fill_skipped()
                self._enable()
                return True
        return False

    # ===================================================================================== open on Place
    def act_open_result(self, csv: Any = None) -> bool:
        if csv is not None:
            self.act_select_result(csv)
        if self.sel_result is None or self.sel_result >= len(self.results):
            return False
        return self._open(self.results[self.sel_result]["did"], None)

    def act_open_site(self, site: Optional[int] = None) -> bool:
        if self.sel_result is None or self.sel_result >= len(self.results):
            return False
        r = self.results[self.sel_result]
        if site is None:
            sel = self.skip_table.selection()
            rows = rj.skipped_rows(r)
            if not sel or sel[0] >= len(rows):
                return self._open(r["did"], None)
            site = rows[sel[0]][0]
        return self._open(r["did"], int(site))

    def _open(self, did: int, site: Optional[int]) -> bool:
        """The folder linked to the csv is the selection, the Place step is shown, and the site (when told) is opened once the
        Place page has read the csv."""
        ov = self.tab.overview
        folder = None
        if ov is not None:
            folder = next((x["folder"] for x in ov["folders"] if x.get("dataset_id") == did), None)
        if folder is None:
            self._said("No image folder is linked to csv %s: link one in Folders (the step Place) first." % self._name_of(did))
            return False
        self.tab.act_select_folders([folder])
        self.tab.act_step("place")
        self._open_pending = (int(did), site, 0)
        if site is not None:
            self._try_site()
        return True

    def _try_site(self) -> None:
        p = self._open_pending
        if p is None:
            return
        did, site, tries = p
        place = self.tab.place
        if place.did == did and place.book is not None and place.channel is not None:
            self._open_pending = None
            place.act_set_site(site)
            return
        if tries > 40:
            self._open_pending = None
            return
        self._open_pending = (did, site, tries + 1)
        self.tab.debounce("open_site", 150, self._try_site)

    # ===================================================================================== buttons
    def _enable(self) -> None:
        busy = self.running
        why = {}
        r = self._row(self.selected)
        keep_why = "" if self.current_csv() is not None else "Pick a folder linked to a csv on another step first."
        why["keep"] = keep_why or "Keep the settings of the csv of the other steps as a recipe: it must hold placement, refine, proof and features."
        why["rename"] = "" if r is not None else "Choose a recipe first."
        why["delete"] = self._delete_why()
        why["run"] = self.run_why()
        self._why = why
        st = lambda on: ["!disabled"] if on else ["disabled"]  # noqa: E731
        try:
            self.keep_btn.state(st(not busy and not keep_why))
            self.rename_btn.state(st(not busy and r is not None))
            self.delete_btn.state(st(not busy and not why["delete"]))
            self.choose_btn.state(st(not busy))
            self.run_btn.state(st(not why["run"]))
            self.cancel_btn.state(st(busy))
            self.open_btn.state(st(self.sel_result is not None and not busy))
            self.rerun_btn.state(st(not busy and any(x["state"] == "refused" for x in self.results)))
        except tk.TclError:
            pass

    # ===================================================================================== test hook
    def cut_cells(self) -> List[Tuple[str, str, int]]:
        """(table, column, row) of the cells that show a cut text: the recipe list's date, csv and digest, the result table's
        csv, state and counts (every one of them is to be read whole)."""
        out = []
        for tname, tbl, keys in (("recipes", self.table, ("at", "from", "digest", "used")),
                                 ("results", self.res_table, ("csv", "state", "sites", "score", "lines", "worst", "secs"))):
            for row in range(len(tbl.rows)):
                for key in keys:
                    if "…" in tbl.cell_text(row, key):
                        out.append((tname, key, row))
        return out

    def page_state(self) -> Dict[str, Any]:
        def on(b: Any) -> bool:
            return not b.instate(["disabled"])
        btn = {"keep": self.keep_btn, "rename": self.rename_btn, "delete": self.delete_btn, "run": self.run_btn,
               "cancel": self.cancel_btn, "open": self.open_btn, "rerun": self.rerun_btn, "choose": self.choose_btn}
        return {
            "recipes": [(r["name"], r["carearea"], r["digest"], r["from"], r["n_uses"], r["n_tables"]) for r in self.recipes],
            "selected": self.selected, "detail": list(self.detail), "care_area": self.care_area(),
            "csv": self.current_csv(), "chosen": [self._name_of(i) for i in self.chosen],
            "kept": [self._name_of(i) for i in self._kept_ids()], "left_out": list(self.left_out),
            "recipe_choice": self.recipe_var.get(), "skip_holding": bool(self.skip_var.get()),
            "same_area": bool(self.same_var.get()), "running": self.running, "progress": self.progress_words,
            "fraction": self.fraction,
            "results": [(r["name"], r["state"], "%d / %d" % (r["done"], r["skipped"]), r["score"], r["chance"], r.get("found"),
                         r.get("asked"), r.get("worst"), r.get("seconds"), r.get("reason", ""), r.get("stage", ""))
                        for r in self.results],
            "selected_result": None if self.sel_result is None or self.sel_result >= len(self.results) else
            self.results[self.sel_result]["name"],
            "skipped": [] if self.sel_result is None or self.sel_result >= len(self.results) else
            rj.skipped_rows(self.results[self.sel_result]),
            "notice": self.notice.whole_text, "buttons": dict((k, (on(b), self._why.get(k, ""))) for k, b in btn.items()),
            "dialog": None if self.dialog is None else self.dialog.page_state(),
            "cut_cells": self.cut_cells(),
        }
