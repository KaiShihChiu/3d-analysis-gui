"""The application window: `build_app(root, data=None)` returns the AppShell, ready to walk.

    shell = build_app(root, data="sample_data")
    shell.run()

The window is the kit's AppShell with three tabs (app/ui/tabs/) and one field in the context bar:
the group every tab shows. What is loaded lives in one `Session`, the only place that changes it:
a load is a thread job keyed `data.load`, so a newer request supersedes an older one and a slow
answer never overwrites a newer one. The tabs hear of a change on the shell's bus (topic `data`)
and through the context; a hidden tab only marks itself stale and draws when it is shown.
"""
import threading

from app import APP_TITLE
from app.data.store import ALL, Store
from app.errors import UserError
from app.ui import words
from app.ui.jobs import hostile, loading
from app.ui.tabs import tab_specs
from tkkit.blocks.shell import AppShell
from tkkit.widgets.contextbar import Field

LOAD_KEY = "data.load"
GROUP_CHARS = 28
EMPTY, LOADING, LOADED, ERROR = "empty", "loading", "loaded", "error"


class Session(object):
    """What is loaded and how it changes.

    `store` is the data the tabs read; it is replaced whole when a load ends and never changed in
    place. `state` is "empty", "loading", "loaded" or "error"; `progress` the last (fraction, text)
    of a running load; `error_text` what a failed load said. Every change publishes `data` on the
    shell's bus; a running load publishes `data_progress`.
    """

    def __init__(self):
        self.shell = None
        self.store = Store()
        self.state = EMPTY
        self.progress = (None, "")
        self.error_text = ""
        self.loads = 0                  # loads answered, done or failed
        self._hold = None

    def attach(self, shell):
        """The shell this session works for (made after the session: the tabs take the session)."""
        self.shell = shell
        shell.context_bar.set_options("group", words.group_options([]))
        shell.set_context("group", ALL)

    @property
    def scope(self):
        """The group the context bar names (ALL: every group)."""
        if self.shell is None:
            return ALL
        return self.shell.context.get("group") or ALL

    # ------------------------------------------------------------------ loading

    def choose(self):
        """Ask for a folder (through the shell's dialog service) and load it; nothing on cancel."""
        folder = self.shell.dialogs.ask_directory(words.CHOOSE_TITLE)
        if folder:
            self.load(folder)
        return folder

    def load(self, folder, hold=False):
        """Read `folder` in a thread job. `hold`: the job waits for `release()` before it reads
        (how a test keeps the loading state on the screen)."""
        self._submit(loading.load_folder, folder, hold, words.job_load(folder))

    def load_hostile(self, rows=120000, hold=False):
        """Load the worst case made in memory (app/ui/jobs/hostile.py) instead of a folder."""
        self._submit(hostile.make_hostile, rows, hold, words.job_hostile(rows))

    def _submit(self, fn, what, hold, name):
        self.release()
        self._hold = threading.Event() if hold else None
        self.state = LOADING
        self.progress = (None, words.SCANNING)
        self.error_text = ""
        self.shell.jobs.submit(fn, what, self._hold, name=name, key=LOAD_KEY, on_done=self._loaded,
                               on_error=self._failed, on_progress=self._progressed)
        self._publish()

    def release(self):
        """Let a held load go on."""
        if self._hold is not None:
            self._hold.set()

    def clear(self):
        """Back to nothing loaded; a running load is cancelled."""
        self.release()
        self.shell.jobs.cancel_key(LOAD_KEY)
        self._take(Store(), EMPTY, "")

    def _progressed(self, fraction, text):
        self.progress = (fraction, text)
        self.shell.bus.publish("data_progress", fraction=fraction, text=text)

    def _loaded(self, store):
        self.loads += 1
        self._take(store, LOADED, "")
        self.shell.set_status(words.loaded(store), "warn" if store.refused else "info",
                              details=words.refused(store)[1] or None, title="Files not read")

    def _failed(self, exc, text):
        self.loads += 1
        if isinstance(exc, UserError):
            said = words.user_error(exc)
        else:
            said = words.failure(exc)
            self.shell.error_log.add(words.job_where(LOAD_KEY), exc, text)
        self._take(Store(), ERROR, said)
        self.shell.set_status(said, "error")

    def _take(self, store, state, error_text):
        self.store, self.state, self.error_text = store, state, error_text
        self.progress = (None, "")
        shell = self.shell
        shell.context_bar.set_options("group", words.group_options(store.groups()))
        shell.context_bar.set_hint(words.hint(store))
        changed = ()
        if self.scope != ALL and self.scope not in store.tables:
            changed = shell.set_context("group", ALL)      # every tab hears it: no second message
        if not changed:
            self._publish()

    def _publish(self):
        self.shell.bus.publish("data", state=self.state)

    def test_state(self):
        """What a test may read of the session: constant cost."""
        return {"state": self.state, "groups": len(self.store), "rows": self.store.n_rows(),
                "refused": len(self.store.refused), "loads": self.loads, "error": self.error_text,
                "progress": self.progress[1], "scope": self.scope, "held": self._hold is not None
                and not self._hold.is_set()}


def build_app(root, data=None, jobs=None):
    """Build the application into `root` and return its AppShell. `data`: a folder to load at
    once (the entry point's `--data`). `jobs`: a JobManager to use instead of the shell's own (a
    test suite shares one process pool between its windows); the shell then leaves it running.

    The session is `shell.session`; a tab is `shell.tab("data" | "explore" | "fit")`.
    """
    session = Session()
    shell = AppShell(root, APP_TITLE, tabs=tab_specs(session),
                     context_fields=[Field("group", "Group", width_chars=GROUP_CHARS)],
                     menu=[("File", [(words.CHOOSE_FOLDER, session.choose)])],
                     jobs=jobs, hint=words.HINT_EMPTY)
    shell.session = session
    session.attach(shell)
    if data:
        session.load(data)
    return shell
