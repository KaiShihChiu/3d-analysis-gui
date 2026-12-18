# Captures

The screens a person looks at, kept per stage: `stage-5/` (the tabs), `stage-7/` (the charts),
`stage-9/` (the walk). Copy the walk's captures here from `report/` when a stage is done, with the
window size and the state in each file's name (`tab-fit_loaded_1280x775.png`).

The files are evidence only after a person looked at them and their hashes differ from their
neighbours' (`references/walkthrough-report.md`). Gates `captures-stage-N` in `docs/stages.json`
check that the folder is not empty; `python checks/stage.py --confirm N "<words>"` records that a
person looked.
