"""The tabs, in the order of the strip.

    data      the rows of the group the context bar names, and where a folder is chosen
    explore   two features against each other, and the distribution of one
    fit       the target fitted on chosen features, with a held-out score
    batch     a simulated batch of items and what happened to each one

Each is a TabBase built from the kit's panels; `tab_specs(session)` is what the shell takes. A tab
module is imported when the list is asked for, not when this package is.
"""


def tab_specs(session):
    """The shell's tab list: (name, title, factory(shell)) in order."""
    from app.ui.tabs.batch import BatchTab
    from app.ui.tabs.data import DataTab
    from app.ui.tabs.explore import ExploreTab
    from app.ui.tabs.fit import FitTab
    return [(tab.name, tab.title, lambda shell, tab=tab: tab(shell, session))
            for tab in (DataTab, ExploreTab, FitTab, BatchTab)]
