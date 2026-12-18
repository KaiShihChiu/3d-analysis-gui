# tkkit-example: file
"""What the tabs share: the session, the scope, and the named actions of a test or a walk.

A tab never reads a file and never computes: it asks the session for what is loaded, hands work to
`self.submit(...)`, and draws in `redraw()`, which the shell calls only while the tab is shown.
"""
from app.data.store import ALL
from tkkit import theme
from tkkit.blocks.tab import TabBase


def pad():
    """The room between a tab's edge and its panels, and between two panels."""
    return theme.S("m")


class SessionTab(TabBase):
    """A tab of this application: a TabBase that knows the session.

    It hears the session's changes (bus topic `data`) and the context's: both only mark it stale,
    so it draws once, when shown. The actions below are the session's, the same from every tab:

        load(folder, hold=False)   read a folder (the real path of the Data tab's button)
        release()                  let a held load go on
        clear()                    nothing loaded
        hostile(rows=120000)       the worst case made in memory
        group(name)                pick a group in the context bar
    """

    def __init__(self, shell, session):
        TabBase.__init__(self, shell)
        self.session = session
        self.subscribe("data", self._data_changed)
        self.subscribe("data_progress", self._data_progress)

    @property
    def scope(self):
        """The group the context bar names (ALL: every group)."""
        return self.shell.context.get("group") or ALL

    def _data_changed(self, state):
        self.mark_stale()

    def _data_progress(self, fraction, text):
        if self.visible and self.built:
            self.show_progress(fraction, text)

    def show_progress(self, fraction, text):
        """A running load says how far it is (only called while the tab is shown)."""

    # ------------------------------------------------------------------ actions for tests and walks

    def act_load(self, folder, hold=False):
        self.session.load(folder, hold=hold)

    def act_release(self):
        self.session.release()

    def act_clear(self):
        self.session.clear()

    def act_hostile(self, rows=120000, hold=False):
        self.session.load_hostile(rows, hold=hold)

    def act_group(self, name=ALL):
        self.shell.set_context("group", name)

    def test_state(self):
        state = TabBase.test_state(self)
        state["data"] = self.session.state
        state["scope"] = self.scope
        return state
