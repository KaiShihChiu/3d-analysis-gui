# Skills kept with this project

## tkinter-app-kit

A Claude Code skill for building tkinter desktop applications step by step: a project scaffold,
reusable blocks, widgets and charts, a background-job runtime, tests that never take the
foreground, layout and density checks, simulated data, an HTML wireframe review loop and a
walk-through report. It was written from the problems met while building this project.

### Install (Windows)

From this folder, either one:

```
tkinter-app-kit\install.cmd
```

```
powershell -ExecutionPolicy Bypass -File tkinter-app-kit\install.ps1
```

Both copy the skill to `%USERPROFILE%\.claude\skills\tkinter-app-kit`. An installation that is
already there is kept beside the new one (`tkinter-app-kit.bak-...`). Start a new Claude Code
session afterwards.

| what | cmd | PowerShell |
|---|---|---|
| for one project only | `install.cmd D:\work\my-app` | `install.ps1 -Project D:\work\my-app` |
| remove | `install.cmd /uninstall` | `install.ps1 -Uninstall` |
| replace without a backup | (not offered) | `install.ps1 -NoBackup` |

Not copied: `evals/` (the skill's own test cases), caches and the two installers.

### State

The skill's two evaluation cases have not been run yet. Its wireframe page is tested in headless
Chromium only.
