"""The shared context of all tabs and the event bus they talk through (ui.md principle 5).

Everything here runs on the Tk thread: `publish` calls subscribers synchronously, so a subscriber does
only cheap work (mark itself stale, schedule a refresh, submit a job).

Topics in use:
    "context"    AppState changed; payload: changed (frozenset of field names), state
    "workspace"  another workspace was opened; payload: path
    "command"    a menu command a tab may handle; payload: name ('add_folder', 'add_files', ...), args
    "status"     a line for the status bar; payload: text, kind ('info' | 'ok' | 'error')
"""
import sys
import traceback
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Set

CONTEXT_FIELDS = ("sem_dataset", "wafer", "carearea", "tem_dataset", "die", "feature", "where")
SEPARATOR = "--separator--"     # the value of a context bar line that cannot be picked

# A change of the key on the left makes the ones on the right meaningless unless given with it.
# D-48: `where`, the data scope's Rows condition ({column: [values]} or None for every row), belongs to the SEM
# data: it takes the one kept for the new SEM data (AppState.follow, set by semlab.ui.scope).
DEPENDENTS = {
    "sem_dataset": ("wafer", "carearea", "die", "feature", "where"),
    "wafer": ("die",),
}


class EventBus(object):
    def __init__(self, on_error: Optional[Callable[[str, BaseException, str], None]] = None) -> None:
        self._subs = {}       # type: Dict[str, List[Callable[..., None]]]
        self.on_error = on_error

    def subscribe(self, topic: str, fn: Callable[..., None]) -> Callable[[], None]:
        """`fn(**payload)` for every publish of `topic` ('*' gets every topic, as fn(topic, **payload)).
        Returns the function that unsubscribes."""
        self._subs.setdefault(topic, []).append(fn)

        def unsubscribe() -> None:
            subs = self._subs.get(topic, [])
            if fn in subs:
                subs.remove(fn)
        return unsubscribe

    def publish(self, topic: str, **payload: Any) -> int:
        """Call the subscribers of `topic`; returns how many there were. A subscriber that raises is
        reported and the others still run."""
        n = 0
        for fn in list(self._subs.get(topic, ())):
            n += 1
            self._safe(topic, fn, (), payload)
        for fn in list(self._subs.get("*", ())):
            self._safe(topic, fn, (topic,), payload)
        return n

    def _safe(self, topic: str, fn: Callable[..., None], args: tuple, payload: Dict[str, Any]) -> None:
        try:
            fn(*args, **payload)
        except Exception as exc:  # noqa: BLE001
            text = traceback.format_exc()
            if self.on_error is not None:
                try:
                    self.on_error(topic, exc, text)
                    return
                except Exception:  # noqa: BLE001
                    pass
            sys.stderr.write("semlab.ui event %r: %s" % (topic, text))


class AppState(object):
    """The one context: SEM dataset, wafer, care area, TEM dataset, current die, current feature.

    Values are plain builtins chosen by the tabs: an id for a dataset (a negative one for a SEM
    collection, semlab.ui.project.collection_key), `(lot, wafer)` or None for "All wafers", one care
    area string (D-27: always one; None only before the choices are known), `(xindex, yindex)` for a
    die, a feature name.
    """

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self._values = dict((f, None) for f in CONTEXT_FIELDS)   # type: Dict[str, Any]
        # a dependent field reset by a change takes `follow[field](values)` instead of None (D-48: the Rows
        # condition kept for the new SEM data)
        self.follow = {}     # type: Dict[str, Callable[[Dict[str, Any]], Any]]

    def __getattr__(self, name: str) -> Any:
        values = self.__dict__.get("_values")
        if values is not None and name in values:
            return values[name]
        raise AttributeError(name)

    def get(self, name: str) -> Any:
        return self._values[name]

    def as_dict(self) -> Dict[str, Any]:
        return dict(self._values)

    def set(self, **changes: Any) -> FrozenSet[str]:
        """Change some fields and publish one "context" event naming every field that changed
        (dependent fields that were reset included). Returns that set."""
        unknown = set(changes) - set(CONTEXT_FIELDS)
        if unknown:
            raise KeyError("unknown context field(s): %s" % ", ".join(sorted(unknown)))
        changed = set()   # type: Set[str]
        for name, value in changes.items():
            if self._values[name] != value:
                self._values[name] = value
                changed.add(name)
        for name in list(changed):
            for dep in DEPENDENTS.get(name, ()):
                if dep in changes:
                    continue
                new = None
                fn = self.follow.get(dep)
                if fn is not None:
                    try:
                        new = fn(dict(self._values))
                    except Exception:  # noqa: BLE001 - a follower that fails leaves the field reset
                        new = None
                if self._values[dep] != new:
                    self._values[dep] = new
                    changed.add(dep)
        frozen = frozenset(changed)
        if frozen:
            self.bus.publish("context", changed=frozen, state=self)
        return frozen


class StaleTracker(object):
    """Keeps a view from drawing while hidden (ui.md principle 4).

    `refresh(changed)` is called at once when the view is visible, or once when it is next shown with
    every change it missed. It never cancels or restarts anything: the view's jobs keep running.
    """

    def __init__(self, refresh: Callable[[FrozenSet[str]], None]) -> None:
        self._refresh = refresh
        self.visible = False
        self.stale = False
        self._missed = set()       # type: Set[str]
        self.refresh_count = 0

    def changed(self, names: Iterable[str]) -> None:
        names = set(names)
        if self.visible:
            self._run(frozenset(names))
        else:
            self.stale = True
            self._missed |= names

    def invalidate(self) -> None:
        self.changed(("*",))

    def show(self) -> None:
        self.visible = True
        if self.stale:
            missed = frozenset(self._missed)
            self.stale = False
            self._missed = set()
            self._run(missed)

    def hide(self) -> None:
        self.visible = False

    def _run(self, names: FrozenSet[str]) -> None:
        self.refresh_count += 1
        self._refresh(names)
