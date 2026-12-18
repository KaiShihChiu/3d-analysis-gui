"""TabBase: what every tab of the notebook is.

Lifecycle, driven by the App:
    __init__(app, frame)   cheap; nothing drawn
    build()                once, the first time the tab is shown (or in an idle slot before that);
                           calls `build_content()`, then subscribes to the context
    show() / hide()        the notebook switched; `refresh(changed)` runs on show when the tab missed
                           context changes while hidden (ui.md principle 4)
    destroy()              at exit: unsubscribes

Rules a tab keeps (architecture.md section 2): no file, sqlite, pandas, numpy or sklearn work in any
method here; submit it with `self.submit(...)` / `self.submit_process(...)` / `self.submit_map(...)`,
whose key is prefixed with the tab's name so only the latest request of a view is answered. Hiding a
tab never cancels its jobs; their callbacks still arrive and update the tab's data, and drawing that
is not needed while hidden waits for `refresh`.
"""
import time
from typing import Any, Callable, Dict, FrozenSet, List, Optional

from semlab.ui.state import StaleTracker

# A chart draw that starts less than this after another one ended is in the same Tk pass: it waits for the next
# pass (`TabBase.draw_turn`). Two draws back to back (Features' late map, then the die diagram's job result) held
# the Tk thread 117 ms with three jobs running, while each alone took 58 ms (W6-ui-after-scope, test_tabs real jobs).
DRAW_GAP_S = 0.004


class TabBase(object):
    name = "tab"
    title = "Tab"

    def __init__(self, app: Any, frame: Any) -> None:
        self.app = app
        self.frame = frame
        self.built = False
        self.tracker = StaleTracker(self._refresh)
        self._unsubs = []      # type: List[Callable[[], None]]
        self.build_ms = 0.0

    # -- driven by the App
    def build(self) -> None:
        if self.built:
            return
        self.built = True
        self.build_content()
        self.subscribe("context", lambda changed, state: self.tracker.changed(changed))
        self.subscribe("labels", lambda **kw: self._labels_changed())

    def show(self) -> None:
        self.tracker.show()
        self.on_show()
        if self.__dict__.pop("_relabel_wanted", False):
            self.relabel()

    def _labels_changed(self) -> None:
        """D-49: a csv's display name changed. The visible tab names its csv and wafers again now, a hidden one when
        it is shown; nothing is read again (`relabel`)."""
        if self.visible:
            self.relabel()
        else:
            self._relabel_wanted = True

    def hide(self) -> None:
        self.tracker.hide()
        self.on_hide()

    def destroy(self) -> None:
        self.cancel_timers()
        for unsub in self._unsubs:
            unsub()
        self._unsubs = []

    @property
    def visible(self) -> bool:
        return self.tracker.visible

    # -- for subclasses
    def build_content(self) -> None:
        """Create the widgets into `self.frame`."""

    def refresh(self, changed: FrozenSet[str]) -> None:
        """Bring the visible tab up to date after the context changed (`changed` names the fields;
        '*' means everything). Cheap: submit jobs, keep the old drawing until they answer."""

    def on_show(self) -> None:
        pass

    def on_hide(self) -> None:
        pass

    def relabel(self) -> None:
        """Name the csv and wafers shown again through `project.wafer_label` / `csv_label` (D-49), from what the
        tab holds: no table is read again and nothing moves (D-55). A tab that names none does nothing."""

    def _refresh(self, changed: FrozenSet[str]) -> None:
        if self.built:
            self.refresh(changed)

    def subscribe(self, topic: str, fn: Callable[..., None]) -> None:
        self._unsubs.append(self.app.bus.subscribe(topic, fn))

    def key(self, view: str) -> str:
        return "%s.%s" % (self.name, view)

    def submit(self, fn: Callable[..., Any], *args: Any, name: str, view: Optional[str] = None,
               **kwargs: Any) -> Any:
        """A thread job keyed `<tab>.<view>` when `view` is given."""
        return self.app.jobs.submit(fn, *args, name=name, key=self.key(view) if view else None, **kwargs)

    def submit_process(self, fn: Callable[..., Any], *args: Any, name: str, view: Optional[str] = None,
                       **kwargs: Any) -> Any:
        return self.app.jobs.submit_process(fn, *args, name=name, key=self.key(view) if view else None,
                                            **kwargs)

    def submit_map(self, fn: Callable[[Any], Any], items: Any, name: str, view: Optional[str] = None,
                   **kwargs: Any) -> Any:
        return self.app.jobs.submit_map(fn, items, name=name, key=self.key(view) if view else None, **kwargs)

    def status(self, text: str, kind: str = "info") -> None:
        self.app.set_status(text, kind)

    # -- timers that the test hook waits for

    def debounce(self, name: str, ms: int, fn: Callable[[], None]) -> None:
        """Call `fn` once, `ms` after the last call with this name (a rerun after typing, a slider).
        `app.wait_idle` waits for it."""
        full = self.key(name)
        afters = self.__dict__.setdefault("_afters", {})
        old = afters.pop(full, None)
        if old is not None:
            try:
                self.frame.after_cancel(old)
            except Exception:  # noqa: BLE001
                pass

        def fire() -> None:
            afters.pop(full, None)
            self.app.release(full)
            fn()
        aid = self.frame.after(ms, fire)
        afters[full] = aid
        self.app.hold(full, aid)

    def draw_turn(self, name: str, fn: Callable[[], None]) -> bool:
        """Run a chart draw `fn` now, or, when a draw of any tab ended just now (DRAW_GAP_S: the same Tk pass), in
        the next pass (`debounce(name, 1)`: the latest wins), so Tk paints and runs its timers between two draws.
        True when it ran now."""
        app = self.app
        if time.perf_counter() - float(getattr(app, "drawn_at", -1.0)) < DRAW_GAP_S:
            self.debounce(name, 1, lambda: self.draw_turn(name, fn))
            return False
        try:
            fn()
        finally:
            app.drawn_at = time.perf_counter()
        return True

    def cancel_timers(self) -> None:
        afters = self.__dict__.get("_afters", {})
        for full, aid in list(afters.items()):
            try:
                self.frame.after_cancel(aid)
            except Exception:  # noqa: BLE001
                pass
            self.app.release(full)
        afters.clear()

    # -- D-48: the data scope's Rows condition keeps no row of the tab's SEM data

    def rows_none(self, exc: Any) -> bool:
        """When `exc` is project.NoRowKept: the tab's empty state says it, with "Change rows..." and "Every row"
        (`scope.NoRowsNote` over the middle of the tab), and True; any other error: False (the tab says it)."""
        from semlab.ui.project import NoRowKept
        if not isinstance(exc, NoRowKept):
            return False
        from semlab.ui.scope import NoRowsNote, no_rows_words, rows
        note = self.__dict__.get("_no_rows")
        if note is None:
            note = self._no_rows = NoRowsNote(self.frame, self.app)
        note.show(no_rows_words(exc, rows(self.app)), self.no_rows_host())
        return True

    def no_rows_host(self) -> Any:
        """The widget the "no row" note sits in the middle of: one card's body, so it covers no other card's words
        (W6-ui-after-scope). The tab's frame unless the tab names a card."""
        return None

    def rows_some(self) -> None:
        """The tab's table was read: its "no row" state goes."""
        note = self.__dict__.get("_no_rows")
        if note is not None:
            note.hide()

    def no_rows_text(self) -> str:
        """The words of the tab's "no row" state ("" when it is not shown)."""
        note = self.__dict__.get("_no_rows")
        return note.shown_text() if note is not None else ""

    # -- the test hook (contracts.md section 4)

    def test_state(self) -> Dict[str, Any]:
        """Plain data of what the tab shows now (keys listed in the tab module's docstring)."""
        return {"built": self.built, "visible": self.visible, "no_rows": self.no_rows_text()}

    def test_action(self, action: str, **kw: Any) -> Any:
        """A named user action: calls the method `act_<action>`."""
        fn = getattr(self, "act_" + action, None)
        if fn is None:
            raise KeyError("%s has no action %r (it has: %s)" % (
                self.name, action, ", ".join(sorted(a[4:] for a in dir(self) if a.startswith("act_")))))
        return fn(**kw)
