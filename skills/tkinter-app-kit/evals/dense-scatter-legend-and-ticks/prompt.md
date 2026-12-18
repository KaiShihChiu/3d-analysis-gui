---
tags: [tkinter-app-kit]
max_turns: 80
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I have to show a scatter of about 50,000 points in 12 groups inside a tkinter window, with a least-squares line. No matplotlib, it is not allowed on these machines (Python 3.8, numpy and Pillow are there). Last time I drew it by hand on a Canvas the legend sat on top of the points, the tick numbers ran into each other, everything was tiny on the 125 % laptops and resizing the window was painfully slow. Write me scatter_demo.py that does it properly with made-up data, and tell me where the legend goes, what sizes the tick and legend texts are, and how long a draw takes. Don't open windows on my screen while you try it.
