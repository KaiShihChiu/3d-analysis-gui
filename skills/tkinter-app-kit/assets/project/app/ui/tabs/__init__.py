"""The tabs, in the order of the strip.

`tab_specs(session)` is what the shell takes: (name, title, factory(shell)) for each tab. A tab
module is imported when the list is asked for, not when this package is. Register your own tab in
`tab_specs` ABOVE the marked blocks.
"""
# tkkit-example: begin
# The template's EXAMPLE tabs, registered below:
#     data      the rows of the group the context bar names, and where a folder is chosen
#     explore   two features against each other, and the distribution of one
#     fit       the target fitted on chosen features, with a held-out score
#     batch     a simulated batch of items and what happened to each one
# `python tools/scaffold/strip_example.py --apply` takes the marked blocks, the example modules, their
# jobs, tests and walk steps away together (stage 5 holds the exit gate: references/stages.md,
# "Replacing the example"). Do not edit between the markers.
# tkkit-example: end


def tab_specs(session):
    """The shell's tab list: (name, title, factory(shell)) in order."""
    specs = []
    # your own tabs: specs.append((MyTab.name, MyTab.title, lambda shell: MyTab(shell)))
    # tkkit-example: begin tab data
    from app.ui.tabs.data import DataTab
    specs.append((DataTab.name, DataTab.title, lambda shell: DataTab(shell, session)))
    # tkkit-example: end
    # tkkit-example: begin tab explore
    from app.ui.tabs.explore import ExploreTab
    specs.append((ExploreTab.name, ExploreTab.title, lambda shell: ExploreTab(shell, session)))
    # tkkit-example: end
    # tkkit-example: begin tab fit
    from app.ui.tabs.fit import FitTab
    specs.append((FitTab.name, FitTab.title, lambda shell: FitTab(shell, session)))
    # tkkit-example: end
    # tkkit-example: begin tab batch
    from app.ui.tabs.batch import BatchTab
    specs.append((BatchTab.name, BatchTab.title, lambda shell: BatchTab(shell, session)))
    # tkkit-example: end
    # tkkit-example: begin
    # tkkit-example: instead if no own tab
    #| from app.ui.tabs.main import MainTab
    #| specs.append((MainTab.name, MainTab.title, lambda shell: MainTab(shell)))
    # tkkit-example: end
    return specs
