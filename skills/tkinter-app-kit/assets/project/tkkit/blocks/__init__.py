"""Modules put together ad hoc make a window whose parts each behave and whose whole does not: tabs
that are mapped again on every switch, hidden tabs that draw, a close that leaks the window. The
blocks are the compositions that were measured.

    from tkkit.blocks import AppShell, TabBase, FilterTablePanel

    AppShell            the window: menu, context bar, the tab stack, status bar, the job poll loop,
                        the stall monitor switch, a close that releases everything (tkkit.blocks.shell)
    TabBase             what a tab is: build once, draw only when shown, one chart draw per Tk pass
                        (tkkit.blocks.tab)
    FilterTablePanel    filter field + VirtualTable + count line
    ChartPanel          Card + chart + options row + reserved caption
    FormRunPanel        form rows + readiness lines + Run/Cancel + ProgressSlot
    MasterDetailPanel   list + detail of fixed height
    ResultPages         Segmented + stacked pages + fixed summary lines  (tkkit.blocks.panels)
    SteppedPanel        StepBar + StepPane + a main object area whose box holds across steps
    BatchPanel          form + Run/Cancel + progress + BatchTable  (tkkit.blocks.stepped)
    Dialogs             one dialog service: sized before shown, centred, answers in test mode;
                        the shell keeps it as `shell.dialogs` (tkkit.blocks.dialogs)

Every block declares `probe_widgets()`: the named containers whose geometry must be the same when
empty, busy, loaded and in error. Names are loaded on first use.
"""

_NAMES = {
    "AppShell": "shell", "EventBus": "shell", "TabSpec": "shell", "make_app_root": "shell",
    "TabBase": "tab",
    "FilterTablePanel": "panels", "ChartPanel": "panels", "FormRunPanel": "panels",
    "MasterDetailPanel": "panels", "ResultPages": "panels", "Panel": "panels", "STATES": "panels",
    "SteppedPanel": "stepped", "BatchPanel": "stepped",
    "Dialogs": "dialogs", "Dialog": "dialogs", "dialog_geometry": "dialogs",
}

__all__ = sorted(_NAMES)


def __getattr__(name):
    module = _NAMES.get(name)
    if module is None:
        raise AttributeError("module 'tkkit.blocks' has no attribute %r" % name)
    import importlib
    value = getattr(importlib.import_module("tkkit.blocks." + module), name)
    globals()[name] = value
    return value
