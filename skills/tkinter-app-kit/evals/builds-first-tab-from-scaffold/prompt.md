---
tags: [tkinter-app-kit]
max_turns: 120
timeout_seconds: 5400
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I need a small desktop tool to browse measurement results. Each run gives me a folder of about 12 csv files, one per batch, 5,000 rows each, with an id column, a category and around 20 numeric columns (-999 means "not measured"). I want to pick a folder, see the rows of one batch in a table I can filter, and see a scatter of any two columns coloured by category.

Limits: Python 3.8, tkinter only for the GUI, numpy and Pillow are installed, nothing else, no matplotlib. My screen is 2048x1152 at 125 % and I keep working on this machine while you test, so no window may pop up in front of me. Put it in a new folder called batchview here and build the first version: the folder picker, the table tab and the scatter tab. Tell me what you checked and what the numbers were.
