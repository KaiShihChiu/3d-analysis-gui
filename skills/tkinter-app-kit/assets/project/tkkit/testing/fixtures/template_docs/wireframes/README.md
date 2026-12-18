# Wireframes

One folder per screen set, one folder per round:

```
docs/wireframes/<set>/
  index.html                  the one file the owner opens: every round, its feedback and answers
  round-1/wireframe.json  feedback.json  feedback.md
  round-2/wireframe.json  changes.md  feedback.json ...
```

Make them with `python -m tools.wireframe.render docs/wireframes/<set>` (method:
`references/wireframe.md` of the skill). Round N+1 answers every comment of round N in its
`changes.md`. The approved round is merged into `docs/spec/ui.md` (`tools/wireframe/to_spec.py`).
