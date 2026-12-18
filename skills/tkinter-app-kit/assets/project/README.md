# Example

A desktop application in Python 3.8 and tkinter, built on the kit in `tkkit/`: a folder of csv
tables is loaded, shown, explored in two charts, and a target is fitted on chosen features with a
held-out score. It is also the pattern for the next tab: every tab is made of the kit's panels,
every long job runs off the Tk thread, and every state of every tab is walked and tested.

Standard library and tkinter; numpy for the charts' arithmetic and the fit, Pillow for dense
charts. Nothing else is imported.

## Run it

    python tools/synth/make_dataset.py --out sample_data --preset real --seed 1
    python -m app --data sample_data

`--data FOLDER` loads a folder at the start (it can also be chosen in the Data tab);
`--stall-report` prints how late the Tk thread ever was when the window closes.

## Check it

    python checks/check.py              tests, source scans, the walk, the report: exit 0 or 1
    python checks/check.py --quick      the same with the slow cases left out

No window is ever visible while it runs. It writes `report/index.html`: every test, every timing
verdict, and a capture of every tab in every state at each window size and scale. One part alone:
`python checks/data.py`, `compute.py`, `charts.py`, `interface.py`, `test.py`.

## The walk

    python tools/walk/walk.py           every step of tools/walk/steps.py at every size and dpi
    python tools/walk/walk.py --quick   the first size and dpi only

`tools/walk/steps.py` is the written list of every tab and state. A new tab or state is added
there first; the layout and chart tests in `tests/ui/` go through the same list.

## The wireframe review loop

    python -m tools.wireframe.render docs/wireframes/<set>      all rounds -> one index.html (open it)
    python -m tools.wireframe.serve  docs/wireframes/<set>      127.0.0.1 only; Submit saves feedback.json
    python -m tools.wireframe.next   docs/wireframes/<set>      round N+1 and its changes.md
    python -m tools.wireframe.to_spec <approved wireframe.json> skeleton for docs/spec/ui.md
    python -m tools.wireframe.density <wireframe.json>          controls, depth, main object share

A browser page and plain scripts, not tkinter. Method and schema: the skill's references/wireframe.md.

## The galleries

    python -m tkkit.gallery             every widget and panel of the kit, in every state
    python -m tkkit.plot.gallery        every chart and variant

## The dataset tool

    python tools/synth/make_dataset.py --out sample_data --preset small|real|large --seed 1
    python tools/synth/verify.py sample_data

It writes simulated tables with their truth (`truth.json`) beside them, and a folder of awkward
files that break loaders. The tests generate their own data into a temporary folder; they never
read or write `sample_data/`.

## Where things are

    app/data/       reading: the folder scan, one table, what is loaded      (no tkinter)
    app/core/       computing: the summary, the fit                          (no tkinter)
    app/ui/         the window: app.py, words.py (every sentence), jobs/, tabs/
    tkkit/          the kit: theme, widgets, panels, charts, jobs, testing
    tests/          data/, core/, ui/, e2e/ for the application; kit/ for the kit
    tools/          synth/ (the dataset tool), walk/ (the walk)
    checks/         check.py and one command per part
    docs/           requirements.md and spec/: the templates the project's documents start from
