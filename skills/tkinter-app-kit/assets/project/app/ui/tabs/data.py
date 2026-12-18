# tkkit-example: file
"""Data: the rows of the group the context bar names, and where a folder is chosen.

One FilterTablePanel fills the tab. Its states are the session's: empty until a folder is chosen,
busy (the words in the card's title line, the old rows still shown) while a folder is read, the
rows when it is, the error where the rows would be. Files that were not read and what reading met
are said in the card's notice, which has its room from the start.

The table's columns follow the loaded features: they are set when the feature list changes and
each has a fixed width in characters, so no load ever fits a column.
"""
from app.data.store import ALL
from app.data.table import TARGET
from app.ui import words
from app.ui.tabs.common import SessionTab, pad
from tkkit.blocks.panels import FilterTablePanel
from tkkit.widgets.virtualtable import Column

HEIGHT_ROWS = 12
WIDTH_CHARS = {"group": 16, "key": 14, "category": 10}
NUMBER_CHARS = 12               # the longest text of a number: six digits, a sign and an exponent
FILTER_CHARS = 28
COUNT_CHARS = 26


def table_columns(features):
    """The table's columns for a feature list: three texts, then the target and the features as
    numbers, each of a fixed width."""
    columns = [Column(name, words.column_title(name), WIDTH_CHARS[name], cut="middle" if name == "key" else "end")
               for name in ("group", "key", "category")]
    for name in [TARGET] + list(features):
        columns.append(Column(name, words.column_title(name), NUMBER_CHARS, anchor="e"))
    return columns


class DataTab(SessionTab):
    name, title = "data", "Data"

    def build(self):
        frame = self.frame
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self._features = ()
        self._shown = None                      # (store, scope) the table holds
        self.panel = FilterTablePanel(frame, table_columns(()), title=words.rows_title(ALL),
                                      jobs=self.shell.jobs, height_rows=HEIGHT_ROWS, variant="sortable",
                                      empty_text=words.EMPTY_DATA, filter_chars=FILTER_CHARS,
                                      count_chars=COUNT_CHARS, timers=self.timers)
        self.panel.grid(row=0, column=0, sticky="nsew", padx=pad(), pady=pad())
        self.choose_button = self.panel.card.add_action(words.CHOOSE_FOLDER, self.session.choose)

    # ------------------------------------------------------------------ drawing

    def redraw(self):
        session, panel = self.session, self.panel
        store, scope = session.store, self.scope
        panel.card.set_title(words.rows_title(scope))
        if (store, scope) != self._shown:
            self._shown = (store, scope)
            rows = store.rows(scope)
            if tuple(rows.features) != self._features:
                self._features = tuple(rows.features)
                panel.set_table(table_columns(rows.features), rows)     # other columns with their rows
            else:
                panel.set_rows(rows)
            text, lines, kind = words.notice(store, scope)
            if text:
                panel.notice(text, kind, actions=[("Details", lambda: self.shell.show_notes("Reading", lines))])
            else:
                panel.clear_notice()
        if session.state == "loading":
            panel.set_state("busy", session.progress[1] or words.READING)
        elif session.state == "error":
            panel.set_state("error", session.error_text)
        elif len(store.rows(scope)):
            panel.set_state("loaded")
        else:
            panel.set_state("empty")

    def show_progress(self, fraction, text):
        self.panel.set_state("busy", text or words.READING)

    def probe_widgets(self):
        out = {"frame": self.frame}
        out.update(self.panel.probe_widgets())
        return out

    # ------------------------------------------------------------------ actions for tests and walks

    def act_choose(self, folder):
        """What the Choose folder button does when the user picks `folder` in the dialog."""
        self.dialogs.answer_next("ask_directory", folder)
        self.choose_button.invoke()

    def act_filter(self, text=""):
        """Type a filter (applied at once, without the wait of typing)."""
        self.panel.set_filter(text)

    def test_state(self):
        state = SessionTab.test_state(self)
        panel = self.panel.test_state()
        state.update({"panel": panel["state"], "rows": panel["total"], "shown": panel["shown"],
                      "count": panel["count_text"], "notice": panel["notice"], "busy": panel["busy"],
                      "message": panel["empty_text"] if panel["empty_shown"] else "",
                      "filter": panel["table_filter"], "columns": len(self.panel.table.columns),
                      "title": self.panel.card.title})
        return state
