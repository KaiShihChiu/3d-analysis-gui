"""Image features (W11-ui-split, D-59): the main tab after Images. Place the csv's positions on the SEM images, refine and
prove the placement, make position features.

Left: the Folders card (tabs/folderpane.py, the same choice as on the Images tab: a folder picked on one tab is the
selection on the other; the csv, care area, site and channel chosen are kept across the two tabs and the steps).
Right: one card whose head holds the step bar (`steps`, widgets/stepbar.py: 1 Place, 2 Refine, 3 Proof, 4 Position features,
5 Recipe and batch; numbered, a chevron between them, a check on a finished step; a step that cannot be entered yet is
disabled, its reason in the tooltip) and three pages: **Place** (tabs/placing.py
`PlacePage`: the controls of one step at a time, Place, Refine or Proof, with one summary line above for each finished step,
a click goes back) and **Position features** (tabs/posfeat_page.py `PosFeatPage`) and **Recipe and batch** (tabs/recipe_page.py `RecipePage`, W11-ui-recipe: the Folders column is hidden there).
The Extract card (statistics, PCA)
stays on the Images tab.

Every read is a job (the pages submit them through this tab, keyed `imgfeat.<view>`). A stored placement or a proof is
published as the bus event "placement": the Images tab's viewer reads its markers again.

test_state() keys:
    folders / selected_folders / empty / csv / coverage / coverage_line   as the Images tab (FolderPane.page_state)
    page           "place" | "posfeat" | "recipe" ;  step  place | refine | proof | posfeat | recipe ;  steps  StepBar.page_state() (each step's
                   enabled state and reason) ;  place  PlacePage.page_state() ;  posfeat  PosFeatPage.page_state() ;  recipe  RecipePage.page_state()
test_action(...) names: reload() / select_folders(folders) / set_csv(choice) / set_wafer(lot, wafer) / coverage_notes() /
    image_names() / set_page(page: place | posfeat; the test hook enters a disabled step too) / step(step); the pages' through act_place(action, **kw) and act_posfeat(action, **kw) (their
    actions are in tabs/placing.py and tabs/posfeat_page.py).
"""
import time
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence

from semlab.ui import images_jobs as ij
from semlab.ui import theme
from semlab.ui.tabs.base import TabBase
from semlab.ui.tabs.folderpane import FolderPane
from semlab.ui.widgets.card import Card, card_gap
from semlab.ui.widgets.stepbar import StepBar

# The steps, left to right in the order of the work (D-59). A later step (W11-ui-recipe: "Recipe and batch") is one more
# entry here, its page in `build_content` and its state in `steps_refresh`.
FOLDERS_WIDTH = 185             # the Folders column (theme px): the image of the Place step takes the rest of the width
STEPS = [("place", "Place"), ("refine", "Refine"), ("proof", "Proof"), ("posfeat", "Position features"),
         ("recipe", "Recipe and batch")]
HINTS = {"place": "Place the csv's positions on the site's image: by the peaks of the profiles (Grid) or by the lines "
                  "between bars",
         "refine": "Refine every position to its own point on its image",
         "proof": "Score the placement against the csv's own feature and accept it",
         "posfeat": "Make image features at the positions: ROIs, statistics, correlations, TEM",
         "recipe": "Keep the settings of a csv as a recipe and run it on other csv of the care area"}
PAGE_OF = {"posfeat": "posfeat", "recipe": "recipe"}      # the steps with a page of their own; the others are the Place page


class Tab(TabBase):
    name = "imgfeat"
    title = "Image features"

    def __init__(self, app: Any, frame: Any) -> None:
        TabBase.__init__(self, app, frame)
        self.folders = None             # type: Optional[FolderPane]
        self.page = "place"             # the page shown: "place" (Place, Refine, Proof) | "posfeat"
        self._shown_at = None           # type: Optional[float]
        self.refreshes = 0

    @property
    def overview(self) -> Optional[Dict[str, Any]]:
        return self.folders.overview if self.folders is not None else None

    @property
    def sel_folders(self) -> List[str]:
        return self.folders.sel_folders if self.folders is not None else []

    # ================================================================================== layout
    def build_content(self) -> None:
        P = theme.px
        f = self.frame
        f.columnconfigure(0, weight=0, minsize=P(FOLDERS_WIDTH))
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        left = self.left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        self.folders = FolderPane(self, left, compact=True)
        self.folders.card.grid(row=0, column=0, sticky="nsew")
        self.main = Card(f, title="Image features")
        self.main.grid(row=0, column=1, sticky="nsew", padx=(card_gap(), 0))
        self.steps = StepBar(self.main.actions, STEPS, value="place", on_change=self.act_step, hints=HINTS)
        self.steps.pack(side="right")
        self._steps_seen = {}           # type: Dict[str, Any]
        b = self.main.body
        b.columnconfigure(0, weight=1)
        b.rowconfigure(0, weight=1)
        self.pages = {"place": ttk.Frame(b), "posfeat": ttk.Frame(b), "recipe": ttk.Frame(b)}
        for pg in self.pages.values():
            pg.grid(row=0, column=0, sticky="nsew")
        self.pages["posfeat"].grid_remove()
        self.pages["recipe"].grid_remove()
        from semlab.ui.tabs.placing import PlacePage
        self.place = PlacePage(self, self.pages["place"])
        from semlab.ui.tabs.posfeat_page import PosFeatPage
        self.posfeat = PosFeatPage(self, self.pages["posfeat"])
        from semlab.ui.tabs.recipe_page import RecipePage
        self.recipe = RecipePage(self, self.pages["recipe"])
        self.subscribe("images", lambda **kw: self.act_reload())
        self.subscribe("datasets", lambda **kw: self.act_reload())
        self.subscribe("project", lambda **kw: self.act_reload())
        self.steps_refresh()
        self.app.when_ready(self.act_reload)

    # ================================================================================== loading
    def on_show(self) -> None:
        if self._shown_at is None:
            self._shown_at = time.perf_counter()

    def relabel(self) -> None:
        """D-49: the csv named by its display name again: the folder list read again from the workspace."""
        if self.built and self.app.ws is not None:
            self.submit(ij.overview_job, self.app.ws, name="Reading the image folders", view="overview",
                        on_done=self.folders.overview_done)
            self.place.relabel()
            self.posfeat.relabel()
            self.recipe.relabel()

    def act_reload(self) -> None:
        if not self.built or self.app.ws is None:
            return
        self.submit(ij.overview_job, self.app.ws, name="Reading the image folders", view="overview",
                    on_done=self.folders.overview_done)

    def refresh(self, changed: Any) -> None:
        self.refreshes += 1
        if {"tem_dataset", "where", "*"} & set(changed):          # D-48: the Rows condition is the table's too
            self.posfeat.tem_changed()
        if "wafer" in changed or "*" in changed:
            self.folders.follow_wafer()

    # ----------------------------------------------------------------------------- the folders (FolderPane)
    def on_overview(self, ov: Dict[str, Any]) -> None:
        self._open_page()

    def on_folders(self) -> None:
        self._open_page()

    def _open_page(self) -> None:
        if self.page == "place":
            self.place.on_show()
        elif self.page == "posfeat":
            self.posfeat.on_show()
        elif self.page == "recipe":
            self.recipe.context_changed()

    def linked_csv(self) -> Optional[int]:
        return self.folders.linked_csv()

    def _first_folder(self) -> Optional[Dict[str, Any]]:
        return self.folders._first_folder()

    def extract_crop(self) -> int:
        """The data bar's height the Extract card of the Images tab last had (the default of the Place page)."""
        try:
            return max(0, int(float((self.app.settings.get("images.extract", {}) or {}).get("crop", 0))))
        except (TypeError, ValueError):
            return 0

    def act_select_folders(self, folders: Sequence[str]) -> None:
        self.folders.act_select_folders(folders)

    def act_set_csv(self, choice: Any) -> bool:
        return self.folders.act_set_csv(choice)

    def act_coverage_notes(self) -> Any:
        return self.folders.act_coverage_notes()

    def act_set_wafer(self, lot: Optional[str] = None, wafer: Optional[str] = None) -> bool:
        return self.folders.act_set_wafer(lot, wafer)

    def act_image_names(self, answer: Any = None) -> Any:
        return self.folders.act_image_names(answer)

    # ----------------------------------------------------------------------------- what the pages tell the tab
    def placement_changed(self) -> None:
        """The Place page stored a placement or refined points: the Images tab's markers are read again, the Position
        features page reads what it offers again when shown."""
        self.app.bus.publish("placement")
        if self.page != "posfeat":
            self.posfeat.context_changed()

    def proof_changed(self, did: Any, ca: Any, status: Any) -> None:
        self.app.bus.publish("placement")
        self.posfeat.context_changed()

    def act_posfeat(self, action: str, **kw: Any) -> Any:
        """A named action of the Position features page (its `act_<action>`)."""
        fn = getattr(self.posfeat, "act_" + action, None)
        if fn is None:
            raise KeyError("the Position features page has no action %r" % action)
        return fn(**kw)

    def act_place(self, action: str, **kw: Any) -> Any:
        """A named action of the Place page (its `act_<action>`)."""
        fn = getattr(self.place, "act_" + action, None)
        if fn is None:
            raise KeyError("the Place page has no action %r" % action)
        return fn(**kw)

    # ================================================================================== the steps
    @property
    def step(self) -> str:
        """The step shown: place | refine | proof | posfeat."""
        if self.page in PAGE_OF or getattr(self, "place", None) is None:
            return self.page
        return self.place.step()

    def act_step(self, step: str) -> bool:
        """A step of the step bar (a click, or a summary line's click): its page and its controls."""
        if step not in [k for k, _l in STEPS]:
            return False
        if not self.steps.is_enabled(step):       # a step not yet open goes nowhere (its tip says why)
            return False
        if step in PAGE_OF:
            self.act_set_page(PAGE_OF[step])
        else:
            # W15 B: Place, Refine and Proof are one page: a step among them shows another control pane and reads
            # nothing again (the csv's book, the site, the ROIs and the profiles stay as they are); the page's
            # `on_show` is for coming back from another page
            if self.page != "place":
                self.act_set_page("place")
            self.place.act_side("sites" if step == "place" else step)
        return True

    def steps_refresh(self) -> None:
        """The step bar from the state: a step that cannot be entered yet is disabled with its reason (Refine and Proof
        need a stored placement, the Position features an accepted proof); the one shown is the pressed one."""
        if getattr(self, "place", None) is None or not self.built:
            return
        for k, (ok, why) in self.place.step_states().items():
            if self._steps_seen.get(k) != (ok, why):
                self._steps_seen[k] = (ok, why)
                self.steps.set_step(k, ok, why)
        sums = self.place.summaries()
        for k in ("place", "refine", "proof"):
            self.steps.set_done(k, bool(sums[k]))
        self.steps.set_done("posfeat", self.posfeat.features_kept())
        if self.steps.value != self.step:
            self.steps.set(self.step)

    def act_set_page(self, page: str) -> None:
        if page not in self.pages:
            return
        was = self.page
        self.page = page
        for k, pg in self.pages.items():
            if k == page:
                pg.grid()
            else:
                pg.grid_remove()
        if page == "place":
            self.place.on_show()
        elif was == "place":
            self.place.on_hide()
        if page == "posfeat":
            self.posfeat.on_show()
        elif was == "posfeat":
            self.posfeat.on_hide()
        if page == "recipe":
            self.recipe.on_show()
        elif was == "recipe":
            self.recipe.on_hide()
        self._folders_shown(page != "recipe")
        self.steps_refresh()

    def _folders_shown(self, on: bool) -> None:
        """The Recipe and batch step has no Folders column (its csv are chosen in it): the room goes to its tables."""
        if on == getattr(self, "_folders_on", True):
            return
        self._folders_on = on
        if on:
            self.left.grid()
            self.frame.columnconfigure(0, minsize=theme.px(FOLDERS_WIDTH))
        else:
            self.left.grid_remove()
            self.frame.columnconfigure(0, minsize=0)
            self.main.grid_configure(padx=0)
        if on:
            self.main.grid_configure(padx=(card_gap(), 0))

    # ================================================================================== test hook
    def test_state(self) -> Dict[str, Any]:
        st = TabBase.test_state(self)
        st.update(self.folders.page_state())
        st.update({"page": self.page, "step": self.step, "steps": self.steps.page_state(),
                   "place": self.place.page_state(), "posfeat": self.posfeat.page_state(),
                   "recipe": self.recipe.page_state()})
        return st
