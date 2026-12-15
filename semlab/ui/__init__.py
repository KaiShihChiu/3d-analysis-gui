"""The application. `semlab.ui.app.main(argv)` is what `python -m semlab` runs.

Nothing here imports semlab.data, semlab.ml, semlab.plot, pandas, scipy or sklearn at module level:
the window must be on screen before those are loaded (they are imported by tab modules, which are
imported when a tab is first built, and by the preload job that runs after the first paint).
"""
