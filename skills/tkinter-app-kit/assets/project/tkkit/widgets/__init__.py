"""A widget that sizes itself from its content moves its neighbours when the content changes. Every
module here reserves its room when it is made and keeps it: empty, loading, loaded and in error.

    from tkkit.widgets import Card, Slot, FixedLabel, VirtualTable

Each module is one class in its own file, takes `parent` first and keyword options, names its
variants in its docstring and in `VARIANTS`, and has `test_state() -> dict` (what a test may read)
so that no test digs into private attributes.

    Card           a section: title line with the busy words, body, a fixed notice slot
    Slot           a fixed-size place where a text or a child appears and disappears
    FixedLabel     a text that follows data, cut with an ellipsis, whole in its tooltip
    Tooltip        ellipsize(), wrap_lines()
    Segmented      mutually exclusive buttons whose rows are measured against the parent
    VirtualTable   a table of any length that draws only the rows on screen; Column, ColumnSource
    SearchList     a filter box over a list of fixed height
    StatusBar      message slot, note slot, job indicator: three parts that never move
    Toast          a short note shown in the status bar's note slot; set_lifetimes() for tests
    JobIndicator   the fixed-width count and bar of the running jobs; JobPopover, show_details
    ContextBar     a row of labelled choices and fields of fixed widths; Field
    Splitter       a sash that stays where the user put it
    FormRow        label, control and a fixed message slot
    ProgressSlot   a progress bar whose room exists from the start
    EmptyState     the message of a panel without data, over the panel, same size
    ScrollFrame    a scrolled column whose scrollbar room is always reserved and that refits itself
    StepBar        numbered steps with connectors: current, done, available, disabled with its reason
    StepPane       one step's controls at a time in a fixed room, a clickable summary per finished step
    ImageView      a 2-D array or image fitted, zoom and pan, overlays registered in image coordinates
    BatchTable     a BatchResult: summary line, one row per item, the sub-items the chosen one skipped
    words          count(), labelled(), join_more(), numeric_order(); OnceNotes (tkkit.widgets.words)

`test_state()` is cheap by contract: fields of constant size or bounded by what is on screen, never
by the number of rows or items (a test polls it on the Tk thread while jobs run). A walk over rows
is a method of its own, called once.

Names are loaded on first use: importing the package imports no widget module.
"""

_NAMES = {
    "Card": "card", "card_gap": "card", "grid_card": "card",
    "Slot": "slot",
    "FixedLabel": "fixedlabel",
    "Tooltip": "tooltip", "ellipsize": "tooltip", "wrap_lines": "tooltip", "ELLIPSIS": "tooltip",
    "Segmented": "segmented",
    "VirtualTable": "virtualtable", "Column": "virtualtable", "ColumnSource": "virtualtable",
    "SearchList": "searchlist",
    "StatusBar": "statusbar",
    "Toast": "toast", "set_lifetimes": "toast",
    "JobIndicator": "jobindicator", "JobPopover": "jobindicator", "show_details": "jobindicator",
    "ContextBar": "contextbar", "Field": "contextbar",
    "Splitter": "splitter",
    "FormRow": "formrow",
    "ProgressSlot": "progressslot",
    "EmptyState": "emptystate",
    "ScrollFrame": "scrollframe",
    "OnceNotes": "words",
    "StepBar": "stepbar", "StepPane": "stepbar",
    "ImageView": "imageview", "Prepared": "imageview", "prepare": "imageview",
    "BatchTable": "batchtable", "summary_text": "batchtable", "seconds_text": "batchtable",
}

__all__ = sorted(_NAMES)


def __getattr__(name):
    module = _NAMES.get(name)
    if module is None:
        raise AttributeError("module 'tkkit.widgets' has no attribute %r" % name)
    import importlib
    value = getattr(importlib.import_module("tkkit.widgets." + module), name)
    globals()[name] = value
    return value
