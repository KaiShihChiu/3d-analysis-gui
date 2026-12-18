"""tkkit: a vendorable kit for tkinter applications that stay responsive and keep their layout.

A tkinter window built without rules stalls while it works and jumps when its data arrives. The
kit's parts each remove one way of doing that:

    tkkit.theme      sizes, fonts and colours as tokens; one scale for the display's dpi
    tkkit.runtime    jobs off the Tk thread, a stall monitor, calls into the Tk thread
    tkkit.widgets    modules that reserve their room (Card, Slot, FixedLabel, VirtualTable, ...)
    tkkit.blocks     compositions: the application shell with its tab stack, the tab base, panels
    tkkit.plot       charts on tk.Canvas with everything outside the plot area
    tkkit.testing    harness, layout probe, timing, window watcher, capture, scans, report

Importing `tkkit` imports nothing else: no tkinter, no numpy, no Pillow.
"""

__version__ = "0.1.0"
