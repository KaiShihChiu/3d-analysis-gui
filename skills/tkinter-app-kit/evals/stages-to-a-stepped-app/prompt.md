---
tags: [tkinter-app-kit]
max_turns: 160
timeout_seconds: 7200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Short requirement from me, the lab owner: I measure silicon wafers. For each wafer I load a folder of images, then do the same four things in the same order: choose the images to use, place the measurement sites on them, run the measurement on all sites, and check the results against my reference file. Today I do it in four separate scripts and forget which step I am on. I want one desktop tool, Python 3.8, tkinter only (numpy and Pillow are installed, no matplotlib), where I can see which step I am on and only that step's controls. A wafer has about 600 sites, an image is 2048 x 1536 at 16 bit, and I process about 24 wafers a week. My screen is 2048x1152 at 125 % and I keep working on this machine while you test, so no window may pop up in front of me and do not run anything that needs the foreground.

Please take it the way the skill says: go through its stages with their gates, make a first wireframe round and the UI spec from it (I am not here to approve the wireframe, so say plainly what you could not get from me), and then build the first stepped tab from the scaffold in a new folder called wafermeas. Tell me which gates passed, which you could not run and why, and what you did not do.
