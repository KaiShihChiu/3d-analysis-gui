"""tools/wireframe: the wireframe review loop. Before any tkinter code, `wireframe.json` (the one
source of truth) is rendered as a gray-box HTML page; the user comments on regions, circles details
and submits; the session reads `feedback.json`, answers every comment in `changes.md` and renders
round N+1; an approved wireframe seeds `docs/spec/ui.md`. Standard library only (Python 3.8).

    python -m tools.wireframe.render  <wireframe.json> --out <round folder>
    python -m tools.wireframe.serve   <round folder>
    python -m tools.wireframe.next    <round folder>
    python -m tools.wireframe.to_spec <approved wireframe.json>
    python -m tools.wireframe.density <wireframe.json>

The schema and the loop: references/wireframe.md of the skill. Nothing of the product imports this.
"""
