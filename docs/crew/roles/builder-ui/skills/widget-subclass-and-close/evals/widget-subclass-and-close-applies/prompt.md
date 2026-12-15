---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Add a small widget `ChoiceStrip(ttk.Frame)` to semlab/ui/widgets/ for the Alignment scope ("This die / All dies with TEM"): it takes a list of options, keeps the selected state, grows with the 125 % display, calls an `on_change` callback when the user picks an option, and shows a ttk.Progressbar in indeterminate mode while a search runs. Use it in semlab/ui/tabs/alignment.py, where a new `act_set_scope(scope)` sets the strip (tests drive it) and the strip's `on_change` calls `act_set_scope`. Give the strip a test hook that returns its state, make sure the App still closes cleanly while a search is running, and add tests in tests/ui.
